"""Display area balances from original square metres without rounding intermediate fields."""

from collections.abc import Iterator
from typing import Literal, NotRequired, TypedDict

from sa_spec import zh

AreaUnit = Literal["平方米", "亩", "公顷", "平方公里"]
type Metric = Literal["parcel_area", "union", "area", "uncovered", "outside_parcels"]


class AreaDisplay(TypedDict):
    unit: AreaUnit
    parcel_area: float
    union: float
    area: float
    uncovered: float
    outside_parcels: float


class AreaBalance(TypedDict):
    parcel_area_m2: float
    union_m2: float
    area_m2: float
    uncovered_m2: float
    outside_parcels_m2: float
    area_display: NotRequired[AreaDisplay]


# Display policy from archive B's area_units, not a geometric tolerance.
_FACTORS: dict[AreaUnit, tuple[int, int]] = {
    "平方米": (1, 1),
    "公顷": (1, 10000),
    "亩": (15, 10000),
    "平方公里": (1, 1000000),
}


def coverage_percent(area: float, covered: float) -> float:
    """Archive B's parcel percentage before formatting. Inputs are checked square metres."""
    return min(covered / area, 1.0) * 100


def factor(unit: AreaUnit) -> float:
    multiplier, divisor = _FACTORS[unit]
    return multiplier / divisor


def convert(area_m2: float, unit: AreaUnit) -> float:
    multiplier, divisor = _FACTORS[unit]
    value = area_m2 * multiplier / divisor
    digits = 10 if unit == "平方公里" else 6
    return float(f"{value:.6g}") if abs(value) < 10 ** (5 - digits) else round(value, digits)


def balance_lines(stats: AreaBalance) -> Iterator[str]:
    yield zh.AREA_HEADING
    values: list[tuple[Metric, float]] = [
        ("parcel_area", stats["parcel_area_m2"]),
        ("union", stats["union_m2"]),
        ("area", stats["area_m2"]),
        ("uncovered", stats["uncovered_m2"]),
        ("outside_parcels", stats["outside_parcels_m2"]),
    ]
    for key, raw in values:
        display = stats.get("area_display")
        number = f"{raw:.6g}" if 0 < raw < 0.0001 else f"{raw:.4f}"
        line = zh.AREA_LINE.format(label=zh.AREA_FIELDS[key], number=number)
        if display:
            line += zh.AREA_APPROX.format(value=display[key], unit=display["unit"])
        yield line
    yield ""


def summary(
    total: float, union: float, covered: float, remaining: float, outside: float, unit: AreaUnit | None
) -> list[str]:
    stats: AreaBalance = {
        "parcel_area_m2": total,
        "union_m2": union,
        "area_m2": covered,
        "uncovered_m2": remaining,
        "outside_parcels_m2": outside,
    }
    if unit and unit != "平方米":
        stats["area_display"] = {
            "unit": unit,
            "parcel_area": convert(total, unit),
            "union": convert(union, unit),
            "area": convert(covered, unit),
            "uncovered": convert(remaining, unit),
            "outside_parcels": convert(outside, unit),
        }
    return list(balance_lines(stats))[:-1]
