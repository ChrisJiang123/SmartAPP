"""Load each implementation when the registered handler first runs.

Static imports keep signature checks and frozen application discovery intact.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from sa_spec.models import (
    BandQuery,
    BufferGuideQuery,
    BufferQuery,
    ChangeQuery,
    CustomQuery,
    File,
    GeographicQuery,
    GpkgQuery,
    HelmertQuery,
    NdviQuery,
    PairInspection,
    ProjectionQuery,
    Query,
    Reply,
    Strict,
    StripAdvice,
    SurveyQuery,
    UnpackQuery,
    UtmQuery,
    VectorCheckQuery,
    WebQuery,
    ZonalQuery,
)

if TYPE_CHECKING:
    from sa_tools.project import ProjectRef

type Step = Callable[[int], None]


def audit(query: Strict, project: ProjectRef, step: Step) -> Reply:
    from sa_tools.audit import audit as run

    return run(query, project, step)


def buffer(query: BufferQuery, files: list[File], step: Step) -> Reply:
    from sa_data.parcels import buffer as run

    return run(query, files, step)


def buffer_projection(query: BufferGuideQuery, files: list[File], step: Step) -> Reply:
    from sa_data.parcels import buffer_projection as run

    return run(query, files, step)


def catalog(query: GpkgQuery, files: list[File], step: Step) -> Reply:
    from sa_data.geopackage import catalog as run

    return run(query, files, step)


def change(query: ZonalQuery | ChangeQuery, files: list[File], step: Step) -> Reply:
    from sa_data.change import change as run

    return run(query, files, step)


def clear(query: Strict, project: ProjectRef, step: Step) -> Reply:
    from sa_tools.records import clear as run

    return run(query, project, step)


def custom(query: CustomQuery, files: list[File], step: Step) -> Reply:
    from sa_data.projection import custom as run

    return run(query, files, step)


def expire(query: Strict, project: ProjectRef, step: Step) -> Reply:
    from sa_tools.records import expire as run

    return run(query, project, step)


def inspect(query: VectorCheckQuery, files: list[File], step: Step) -> Reply:
    from sa_data.inspect import inspect as run

    return run(query, files, step)


def inspect_bands(query: BandQuery, files: list[File], step: Step) -> Reply:
    from sa_data.inspect import inspect_bands as run

    return run(query, files, step)


def inspect_pair(query: PairInspection, files: list[File], step: Step) -> Reply:
    from sa_data.change import inspect_pair as run

    return run(query, files, step)


def ndvi(query: NdviQuery, files: list[File], step: Step) -> Reply:
    from sa_data.ndvi import ndvi as run

    return run(query, files, step)


def nearby(query: Query, files: list[File], step: Step) -> Reply:
    from sa_data.parcels import nearby as run

    return run(query, files, step)


def parcel_check(query: VectorCheckQuery, files: list[File], step: Step) -> Reply:
    from sa_data.inspect import parcel_check as run

    return run(query, files, step)


def project(
    query: GeographicQuery | UtmQuery | WebQuery | ProjectionQuery, files: list[File], step: Step
) -> Reply:
    from sa_data.projection import project as run

    return run(query, files, step)


def recommend(query: Strict, files: list[File], step: Step) -> Reply:
    from sa_data.projection import recommend as run

    return run(query, files, step)


def review(query: Strict, project: ProjectRef, step: Step) -> Reply:
    from sa_tools.records import review as run

    return run(query, project, step)


def suggest(query: StripAdvice, files: list[File], step: Step) -> Reply:
    from sa_data.projection import suggest as run

    return run(query, files, step)


def suggest_utm(query: Strict, files: list[File], step: Step) -> Reply:
    from sa_data.projection import suggest_utm as run

    return run(query, files, step)


def summarize(query: Strict, files: list[File], step: Step) -> Reply:
    from sa_data.summary import summarize as run

    return run(query, files, step)


def survey(query: HelmertQuery | SurveyQuery, files: list[File], step: Step) -> Reply:
    from sa_data.survey import survey as run

    return run(query, files, step)


def unpack(query: UnpackQuery, files: list[File], step: Step) -> Reply:
    from sa_data.archive import unpack as run

    return run(query, files, step)
