from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from sa_spec import zh
from sa_spec.zh import SITE

type Json = dict[str, Any]
MAX_FILES = 10


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


type HeightDatum = Literal["1985 国家高程基准", "椭球高", "同一项目独立高程"]


class ArchiveRef(Strict):
    name: str = Field(min_length=1, max_length=255)
    member: str = Field(min_length=1, max_length=255)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class File(Strict):
    archive: ArchiveRef | None = None
    site_key: str | None = Field(default=None, min_length=1, max_length=80)
    site_east: str | None = Field(default=None, min_length=1, max_length=80)
    site_north: str | None = Field(default=None, min_length=1, max_length=80)
    gpkg_layer: str | None = Field(default=None, min_length=1, max_length=256)
    gpkg_id: str | None = Field(default=None, min_length=1, max_length=256)
    name: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)
    codec: Literal["utf-8", "gbk", "gb18030"] | None = None
    source_epsg: int | None = Field(default=None, gt=0, le=99999)
    xy_order: Literal["EN", "NE"] | None = None
    height_datum: HeightDatum | None = None


def bind_files(files: list[File]) -> list[File]:
    """Each job owns its ordered metadata. Immutable content strings stay shared."""
    return [file.model_copy(deep=True) for file in files]


class UnpackQuery(Strict):
    summary_only: bool = False


class BandQuery(Strict):
    named_pair: bool = False
    red_band: int | None = Field(default=None, gt=0)
    nir_band: int | None = Field(default=None, gt=0)


class VectorCheckQuery(Strict):
    source: int | None = Field(default=None, gt=0, le=99999)
    epsg: int | None = Field(default=None, gt=0, le=99999)

    @model_validator(mode="after")
    def explicit_source(self) -> "VectorCheckQuery":
        if self.epsg is not None and self.source is None:
            raise ValueError
        return self


class GpkgQuery(Strict):
    source: int | None = Field(default=None, gt=0, le=99999)


class VersionQuery(Strict):
    version: int | None = Field(default=None, gt=0, le=2**63 - 1)


class ParcelLookup(VersionQuery):
    identifier_source: bool = False
    change_only: bool = False
    zone_metric: (
        Literal[
            "change_percent",
            "valid_percent",
            "change_count",
            "valid_count",
            "increase_count",
            "decrease_count",
            "stable_count",
            "assigned_count",
            "invalid_count",
            "before_only_invalid_count",
            "after_only_invalid_count",
            "both_invalid_count",
        ]
        | None
    ) = None
    area_unit: Literal["平方米", "亩", "公顷", "平方公里"] | None = None
    measurement: Literal["distance", "area", "covered", "remaining", "coverage_percent"] | None = None
    site_label: str | None = Field(default=None, pattern=rf"^(?:{SITE})$")
    parcel_id: str = Field(min_length=1, max_length=80)

    @model_validator(mode="after")
    def select_one(self) -> "ParcelLookup":
        if (
            sum(
                (
                    self.identifier_source,
                    self.change_only,
                    self.measurement is not None,
                    self.zone_metric is not None,
                )
            )
            > 1
        ):
            raise ValueError
        if self.area_unit is not None and self.measurement not in ("area", "covered", "remaining"):
            raise ValueError
        if self.site_label is not None and self.measurement != "distance":
            raise ValueError
        return self

    @field_validator("parcel_id")
    @classmethod
    def literal_id(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError
        return value


class PointLookup(VersionQuery):
    point_id: str | None = Field(default=None, min_length=1, max_length=80)
    peak: Literal["horizontal", "height", "spatial"] | None = None
    residual: Literal["deltaE", "deltaN", "deltaH", "horizontal", "spatial"] | None = None
    axis: Literal["east", "north", "longitude", "latitude"] | None = None

    @model_validator(mode="after")
    def select_one(self) -> "PointLookup":
        if self.residual is not None and (self.point_id is None or self.axis is not None):
            raise ValueError
        if self.axis is not None and self.point_id is None:
            raise ValueError
        if self.peak is not None and self.point_id is not None:
            raise ValueError
        return self

    @field_validator("point_id")
    @classmethod
    def literal_id(cls, value: str | None) -> str | None:
        if value is not None and (not value.isprintable() or value != value.strip()):
            raise ValueError
        return value


class LineageQuery(Strict):
    version: int | None = Field(default=None, gt=0, le=2**63 - 1)
    branches: bool = False

    @model_validator(mode="after")
    def target(self) -> "LineageQuery":
        if self.branches and self.version is not None:
            raise ValueError
        return self


class Titled(Strict):
    title: str = Field(min_length=1, max_length=64)

    @field_validator("title")
    @classmethod
    def printable(cls, s: str) -> str:
        if not s.strip() or not s.isprintable():
            raise ValueError
        return s.strip()


class HelmertQuery(Titled):
    title: str = Field(default="三维公共点拟合", min_length=1, max_length=64)
    epsg: int = Field(gt=0, le=99999, description="源点投影坐标系")
    target_epsg: int = Field(gt=0, le=99999, description="参考点投影坐标系")
    datum: Literal["椭球高"]
    variant: Literal["translation_scale", "position_vector", "coordinate_frame"]


class SurveyQuery(Titled):
    title: str = Field(default="平面四参数", min_length=1, max_length=64)
    epsg: int | None = Field(default=None, gt=0, le=99999)
    datum: HeightDatum | None = None


class PairInspection(Strict):
    model_config = ConfigDict(
        json_schema_extra={
            "oneOf": [
                {
                    "required": ["band"],
                    "properties": {"band": {"type": "integer"}, "grid_only": {"const": False}},
                },
                {
                    "required": ["grid_only"],
                    "properties": {"grid_only": {"const": True}, "band": {"type": "null"}},
                },
            ]
        }
    )
    band: int | None = Field(default=None, gt=0)
    grid_only: bool = False
    source: int | None = Field(default=None, gt=0, le=99999)

    @model_validator(mode="after")
    def mode(self) -> "PairInspection":
        if self.grid_only != (self.band is None):
            raise ValueError
        return self


# Domain limits are those of archived plan_templates.PAIR_THRESHOLD.
PAIR_MIN = 0.000001
PAIR_MAX = 1e10


def checked_threshold(value: Decimal) -> float:
    # Check the typed decimal first. A float can round an out-of-range value onto either limit.
    if not value.is_finite() or not Decimal(str(PAIR_MIN)) <= value <= Decimal(str(PAIR_MAX)):
        raise DetailedIssue("params", zh.PAIR_LIMIT)
    # The comparison and saved query use the shortest decimal form of the
    # float. Rounding a threshold down onto a sample can include an extra pixel.
    limit = float(value)
    if Decimal(str(limit)) != value:
        raise DetailedIssue("params", zh.PAIR_PRECISION)
    return limit


class ChangeQuery(Titled):
    title: str = Field(default="两期影像变化", min_length=1, max_length=64)
    band: int = Field(gt=0)
    threshold: float = Field(ge=PAIR_MIN, le=PAIR_MAX, description="原值单位")

    @field_validator("threshold", mode="before")
    @classmethod
    def source_precision(cls, value: object) -> object:
        # Do not coerce strings or booleans. Strict schema validation still applies.
        return checked_threshold(value) if isinstance(value, Decimal) else value


class ZonalQuery(ChangeQuery):
    source: int | None = Field(
        default=None,
        gt=0,
        le=99999,
        description="地块源 EPSG，可由同名 PRJ 或 GeoPackage 图层空间参考记录提供",
    )


class NdviQuery(Titled):
    reviewed_bands: bool = False
    named_pair: bool = False
    title: str = Field(default="NDVI", min_length=1, max_length=64)
    red_band: int | None = Field(default=None, gt=0)
    nir_band: int | None = Field(default=None, gt=0)


def checked_radius(value: Decimal) -> float:
    # The selected set can change if the radius rounds up to a parcel edge.
    radius = float(value)
    if Decimal(str(radius)) != value:
        raise DetailedIssue("params", zh.RADIUS_PRECISION)
    return radius


def _command_radius(value: object) -> object:
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError
        return checked_radius(value)
    # JSON integers reach validation without passing through parse_float.
    # Leave booleans and numeric strings for strict type validation.
    if type(value) is int:
        return checked_radius(Decimal(value))
    return value


class Query(Titled):
    site_label: str | None = Field(default=None, pattern=rf"^(?:{SITE})$")
    radius: float = Field(gt=0, description="m")
    unit: Literal["m"]
    side: Literal["all", "east", "west"]
    exact_radius = field_validator("radius", mode="before")(_command_radius)


# Archived vector template, buffer-union-intersection/2. These are input bounds.
BUFFER_MIN = 0.01
BUFFER_MAX = 50000.0


class BufferGuideQuery(Strict):
    source: Literal[4490, 4326]
    radius: float = Field(ge=BUFFER_MIN, le=BUFFER_MAX, description="m")
    exact_radius = field_validator("radius", mode="before")(_command_radius)


class BufferQuery(Query):
    radius: float = Field(ge=BUFFER_MIN, le=BUFFER_MAX, description="m")
    shared_crs: bool = False
    export_uncovered: bool = False
    export_coverage: bool | None = None
    sites_format: Literal["csv"] | None = None
    source: int | None = Field(default=None, gt=0, le=99999)
    epsg: int | None = Field(default=None, gt=0, le=99999)
    site_label: str | None = Field(default=None, min_length=1, max_length=64)
    area_unit: Literal["亩", "平方米", "公顷", "平方公里"] | None = None

    @model_validator(mode="after")
    def paired(self) -> "BufferQuery":
        if self.export_uncovered and self.export_coverage:
            raise ValueError
        if self.shared_crs and self.source is None:
            raise ValueError
        if (self.source is None) != (self.epsg is None):
            raise ValueError
        return self


def is_utm(code: int) -> bool:
    return 32601 <= code <= 32660 or 32701 <= code <= 32760


class UtmQuery(Titled):
    title: str = Field(default="WGS 84 点表", min_length=1, max_length=64)
    target: int

    @field_validator("target")
    @classmethod
    def supported(cls, code: int) -> int:
        if code != 4326 and not is_utm(code):
            raise ValueError
        return code


class WebQuery(Titled):
    title: str = Field(default="Web 影像点表", min_length=1, max_length=64)
    target: Literal[3857, 4326]


class GeographicQuery(Titled):
    target: Literal[4490] = 4490


class CustomQuery(Titled):
    title: str = Field(default=zh.CUSTOM_TITLE, min_length=1, max_length=64)
    central: float = Field(ge=-180, le=180)
    false_east: float
    false_north: float
    scale_factor: float | None = Field(default=None, gt=0)
    gaussian_height: float | None = None
    gaussian_latitude: float | None = Field(default=None, ge=-90, le=90)

    @model_validator(mode="after")
    def surface_basis(self) -> "CustomQuery":
        if (self.gaussian_height is None) != (self.gaussian_latitude is None) or (
            self.gaussian_height is not None and self.scale_factor is not None
        ):
            raise ValueError("surface")
        return self


class StripAdvice(Strict):
    width: Literal[3, 6] = 3


class ProjectionQuery(Titled):
    width: Literal[3, 6] | None = None
    meridian: int = Field(ge=75, le=135, multiple_of=3)
    prefix: bool

    @model_validator(mode="after")
    def strip(self) -> "ProjectionQuery":
        if self.width == 6 and self.meridian % 6 != 3:
            raise ValueError
        return self


class Reply(Strict):
    result: Json = Field(default_factory=dict)
    outcome: Literal["changed", "unchanged", "projectUnchanged"] = "projectUnchanged"
    notices: list[str] = Field(default_factory=list)
    losses: list[str] = Field(default_factory=list)
    error: str | None = None
    choice: Json | None = None


class Issue(ValueError):
    pass


class DetailedIssue(Issue):
    def __init__(self, code: str, notice: str):
        super().__init__(code)
        self.notice = notice


class CoordinateIssue(DetailedIssue):
    pass
