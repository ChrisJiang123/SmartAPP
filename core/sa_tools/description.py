"""Describe the actual schema and expected work without executing the command."""

from sa_spec import zh
from sa_spec.models import Json

UNITS = {
    "radius": "m",
    "false_east": "m",
    "false_north": "m",
    "meridian": "degree",
    "central": "degree",
    "gaussian_height": "m",
    "gaussian_latitude": "degree",
    "scale_factor": "1",
    "width": "degree",
    "threshold": "source",
    "band": "band-index",
    "red_band": "band-index",
    "nir_band": "band-index",
}

OUTPUTS = {
    "survey.archive": ("zip",),
    "rs.ndvi_archive": ("zip",),
    "gis.buffer_archive": ("zip",),
    "rs.ndvi": ("map", "table", "geotiff"),
    "rs.zonal": ("map", "table", "zip"),
    "rs.change": ("map", "table", "zip"),
    "data.unpack": ("files",),
    "data.gpkg_catalog": ("catalog", "report"),
}

WORK = {
    "rs.change": "pixels per band + output bytes",
    "rs.zonal": "pixels per band + parcel vertices + candidate intersections + output bytes",
    "rs.bands": "band count + pixels sampled",
    "rs.ndvi": "pixels per band + output bytes",
    "rs.check_pair": "TIFF headers + band count + optional parcel vertices and index candidates",
    "rs.ndvi_archive": "history + pixels per band + output bytes",
    "survey.archive": "history + survey points + output bytes",
    "gis.buffer_archive": "history + parcel intersections + output bytes",
    "data.unpack": "archive entries + expanded bytes",
    "data.gpkg_catalog": "input bytes + layer and field count",
    "data.summary": "input bytes + geometry, field and raster metadata",
    "data.check": "input bytes + features, points or raster samples",
}


def workload(command: str, project: bool) -> str:
    if command in WORK:
        return WORK[command]
    if project:
        return "history + project bytes"
    if command.startswith(("crs.", "survey.")):
        return "input points + output rows"
    return "features + vertices + spatial index candidates"


def parameters(command: str, schema: Json) -> Json:
    defaults: Json = {}
    for field, spec in schema["properties"].items():
        spec["description"] = zh.PARAMETER_ROLES.get((command, field), zh.PARAMETER_LABELS[field])
        if field in UNITS:
            spec["x-unit"] = UNITS[field]
        if "default" in spec:
            spec["x-default-source"] = zh.DEFAULT_REASONS[field]
            defaults[field] = spec["default"]
    return defaults
