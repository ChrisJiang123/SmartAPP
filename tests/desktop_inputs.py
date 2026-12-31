"""Build the desktop's generated inputs once, before launching its first window."""

import base64
import json
import os
import sys

import numpy as np
import test_archive
import test_bands
import test_buffer_guide
import test_change
import test_coefficient_recovery
import test_encoding_context
import test_geopackage
import test_gis
import test_gpkg_extents
import test_gpkg_layer_retry
import test_gpkg_parcels
import test_grid_metadata
import test_grid_percentage
import test_helmert
import test_integer_difference
import test_integer_raster
import test_ndvi
import test_pair_coefficients
import test_pair_grid
import test_parcel_geometry
import test_parcel_ids
import test_raster_edges
import test_raster_nodata
import test_raster_replacement
import test_revision_classes
import test_revision_exceptions
import test_revision_history
import test_scale_threshold
import test_shp
import test_site_columns
import test_six_degree
import test_strip_grid
import test_survey
import test_survey_distribution
import test_zonal
import test_zonal_gpkg
import test_zonal_shp
from sa_spec.models import File, Json
from sa_tools.registry import sample_files


def records(batch: list[File]) -> list[Json]:
    return [f.model_dump() for f in batch]


def inputs() -> Json:
    tiny = test_survey_distribution.synthetic(
        checks=[(10, 20), (30, 60), (100.0000001, 40)], offsets={2: (0, 0, 1e-7)}
    )
    # The two plain text tables previously used Python's native stdout newlines.
    sparse = np.full((36, 2048), 10, dtype="uint8")
    first = test_change.single(sparse)
    sparse[0, 0] = 30
    last = test_change.single(sparse, name="后期.tif")
    survey = test_survey.survey_points(legacy=True, check_shift=0.03)
    points = test_helmert.points(check_shift=0.2)
    return {
        "files": records(sample_files()),
        "longShape": records(test_encoding_context.long_group("A" * 188) + [test_gis.files()[1]]),
        "unicodeShape": records(test_shp.point("gb18030", "测区𠀀地块", "GB18030")),
        "shapeFiles": records(test_shp.point() + [test_gis.files()[1]]),
        "transferPoints": records(test_six_degree.points(4547)),
        "scenes": records(
            [
                test_bands.image(["B02", "B08", "B04", "B03"]),
                test_bands.image([None] * 4, tile=True, missing=True),
            ]
        ),
        "raster": test_ndvi.desktop_scene().model_dump(),
        "rareInvalid": test_grid_percentage.rare_red_invalid().model_dump(),
        "fineGrid": test_strip_grid.scaled(0.0001, 0.0001).model_dump(),
        "unlabelled": test_ndvi.scene(labels=("", "")).model_dump(),
        "misaligned": records(test_pair_grid.misaligned()),
        "pair": records(test_change.demo()),
        "thresholdPair": records(test_change.pair()),
        "tangent": records(test_gis.files()),
        "sparsePair": records([first, last]),
        "rectangular": records(
            [
                test_strip_grid.scaled(20, 10),
                test_strip_grid.scaled(10, 20),
                test_grid_metadata.thermal(90),
                test_grid_metadata.thermal(110),
            ]
        ),
        "survey": survey.replace("\n", os.linesep),
        "commonPoints": points.replace("\n", os.linesep),
        "gpkgFixture": test_geopackage.package().model_dump(),
        "staleParcel": test_gpkg_extents.altered(
            sql="UPDATE gpkg_contents SET max_x=500270"
        ).model_dump(),
        "gpkgBatch": records([test_gpkg_parcels.school()[0], test_gpkg_parcels.multiple()]),
        "badFields": test_gpkg_parcels.invalid_fields().model_dump(),
        "damagedLayer": test_gpkg_layer_retry.damaged().model_dump(),
        "siteBatch": records([test_site_columns.sites(), test_site_columns.school()[1]]),
        "idSet": records(test_parcel_ids.numbered()),
        "crossingSet": records(test_parcel_geometry.crossing()),
        "guideInput": records(test_buffer_guide.layers()),
        "regions": records(test_zonal.example()),
        "shapePair": records(test_zonal_shp.sample()),
        "zonesPackage": test_zonal_gpkg.sample().model_dump(),
        "zippedInput": test_archive.sample_zip().model_dump(),
        "tiny": base64.b64decode(tiny.content).decode("utf-8"),
    }


def raster_rechecks() -> Json:
    return {
        "classes": records(test_revision_classes.classes()),
        "classValidity": records(test_revision_exceptions.validity_only()),
        "classSample": records(test_revision_history.sampled()),
        "corners": records(test_raster_edges.corner_pair()[2]),
        "scaledPairs": records(
            [
                *test_scale_threshold.scaled_pair(3, "0.3"),
                *test_scale_threshold.scaled_pair(4, "0.3"),
            ]
        ),
        "calibrationPairs": records(
            [
                *test_pair_coefficients.misaligned(),
                *test_coefficient_recovery.corrected(),
                *test_coefficient_recovery.tiny(),
            ]
        ),
        "differencePairs": records(
            [
                *test_integer_difference.scene(1, 2**56),
                *test_integer_difference.scene(0, 2**56),
            ]
        ),
        "integerPairs": records(
            [
                *test_integer_raster.images(2**56, 6, "uint64"),
                *test_integer_raster.images(2**53, 6, "uint64"),
            ]
        ),
        "replacements": records([test_raster_nodata.raster(), *test_raster_replacement.replacements()]),
    }


def desktop_dataset() -> Json:
    # Keep the original demonstration set intact and build the error cases in the same process.
    base, checks = inputs(), raster_rechecks()
    if base.keys() & checks.keys():
        raise ValueError("桌面复查数据与原示例重名")
    return base | checks


if __name__ == "__main__":
    json.dump(desktop_dataset(), sys.stdout, allow_nan=False)
