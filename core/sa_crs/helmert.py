"""Static geocentric fit, with ENH input and PROJ's linearized rotation convention."""

from typing import Literal

import numpy as np
from numpy.typing import NDArray
from pyproj import CRS, Transformer
from pyproj.enums import TransformDirection
from sa_spec.models import Issue, Json

from sa_crs.plane import to_geo

type Matrix = NDArray[np.float64]
type Variant = Literal["translation_scale", "position_vector", "coordinate_frame"]


def frame(code: int) -> int:
    if code in (4326, 4490, 3857):
        raise Issue("survey_extent")
    return 4479 if to_geo(code) == 4490 else 4978


def transform(points: Matrix, code: int, *, inverse: bool = False) -> Matrix:
    # Only change the representation within each frame. Never apply a datum shift from a grid.
    conversion = Transformer.from_crs(
        CRS.from_epsg(code).to_3d(), frame(code), always_xy=True, allow_ballpark=False
    )
    direction = TransformDirection.INVERSE if inverse else TransformDirection.FORWARD
    coords = conversion.transform(
        points[:, 0], points[:, 1], points[:, 2], direction=direction, errcheck=True
    )
    out = np.column_stack(coords).astype(np.float64)
    if not np.all(np.isfinite(out)):
        raise Issue("survey_extent")
    return out


def reference_coordinates(projected: Matrix, code: int) -> Matrix:
    """Invert the reporting transform with one round-trip refinement on the derived ECEF values.

    The measured ENH stays fixed. Even nanometres lost by a PROJ round trip can
    be amplified by the ratio between earth radius and control baseline.
    """
    initial = transform(projected, code)
    discrepancy = transform(initial, code, inverse=True) - projected
    # ENH is in metres. Centre the numerical derivative on each observed coordinate.
    jacobian = np.stack(
        [
            (transform(projected + unit, code) - transform(projected - unit, code)) / 2
            for unit in np.eye(3)
        ],
        axis=2,
    )
    refined: Matrix = initial - np.einsum("ijk,ik->ij", jacobian, discrepancy)
    return refined


def coefficients(
    source: Matrix, reference: Matrix, controls: int, variant: Variant
) -> tuple[Matrix, float, Matrix]:
    """Fit ECEF translations, scale and optionally rotations on control rows only.

    See PROJ Helmert equation (7), https://proj.org/en/stable/operations/transformations/helmert.html
    Translation is eliminated by centring. Solve for the change in scale and scaled rotations
    using coordinate differences, to avoid subtracting two near-unit scale estimates.
    """
    if variant not in ("translation_scale", "position_vector", "coordinate_frame"):
        raise Issue("params")
    if source.shape != reference.shape or source.shape[1:] != (3,) or not 3 <= controls <= len(source):
        raise Issue("survey_count")
    positions = source[:controls]
    shifts = reference[:controls] - positions
    centre, mean = positions.mean(axis=0), shifts.mean(axis=0)
    centred = positions - centre
    columns = [centred.ravel()]
    rotation = np.zeros(3)
    if variant != "translation_scale":
        columns.extend(np.cross(axis, centred).ravel() for axis in np.eye(3))
    design = np.column_stack(columns)
    params, _, rank, _ = np.linalg.lstsq(design, (shifts - mean).ravel(), rcond=None)
    if rank != len(columns) or 1 + params[0] <= 0 or not np.isfinite(params).all():
        raise Issue("survey_degenerate")
    scale = params[0]
    if variant != "translation_scale":
        rotation[:] = params[1:]
    translation = mean - centre * scale - np.cross(rotation, centre)
    return translation, float(scale), rotation


def fit_geocentric(
    source: Matrix, reference: Matrix, controls: int, variant: Variant
) -> tuple[Json, Matrix]:
    translation, scale, rotation = coefficients(source, reference, controls, variant)
    predicted = source + (translation + source * scale + np.cross(rotation, source))
    fit = {
        "translationX": float(translation[0]),
        "translationY": float(translation[1]),
        "translationZ": float(translation[2]),
        "scalePpm": float(scale * 1e6),
    }
    if variant != "translation_scale":
        sign = -1 if variant == "coordinate_frame" else 1
        angles = np.rad2deg(sign * rotation / (1 + scale))
        fit.update(rotationX=float(angles[0]), rotationY=float(angles[1]), rotationZ=float(angles[2]))
    return fit, predicted
