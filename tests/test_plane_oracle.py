"""Independent rational solution using all pairwise coordinate differences."""

import base64
import itertools
import math
import random
from fractions import Fraction

import pytest
from sa_spec.models import File
from sa_tools.registry import execute
from test_survey import Q


def reference(rows):
    controls = [tuple(map(Fraction, values)) for _, role, *values in rows if role == "control"]
    denominator = along = across = Fraction(0)
    for left, right in itertools.combinations(controls, 2):
        e, n, _, target_e, target_n, _ = (v - u for u, v in zip(left, right, strict=True))
        denominator += e * e + n * n
        along += e * target_e + n * target_n
        across += e * target_n - n * target_e
    a, b = along / denominator, across / denominator
    te = tn = dh = Fraction(0)
    for e, n, h, ee, nn, hh in controls:
        te += ee - a * e + b * n
        tn += nn - b * e - a * n
        dh += hh - h
    count = len(controls)
    return {
        "translationE": float(te / count),
        "translationN": float(tn / count),
        "dh": float(dh / count),
        "a": float(a),
        "b": float(b),
        "scale": math.hypot(a, b),
        "angle": math.degrees(math.atan2(b, a)),
    }


def network(seed):
    rng = random.Random(seed)
    a = rng.uniform(0.998, 1.002)
    b = rng.choice([-1, 1]) * rng.uniform(0.0003, 0.001)
    rows = []
    for i in range(12):
        e = 500000 + rng.uniform(-1500, 1500)
        n = 3320000 + rng.uniform(-1500, 1500)
        h = rng.uniform(-10, 60)
        ee = 500003 + a * (e - 500000) - b * (n - 3320000) + rng.uniform(-0.01, 0.01)
        nn = 3320002 + b * (e - 500000) + a * (n - 3320000) + rng.uniform(-0.01, 0.01)
        hh = h + 1.5 + rng.uniform(-0.01, 0.01)
        rows.append([str(i), "control" if i < 8 else "check", e, n, h, ee, nn, hh])
    rng.shuffle(rows)
    return rows


def data(rows):
    content = "id,role,e,n,h,ref_e,ref_n,ref_h\n" + "\n".join(",".join(map(str, row)) for row in rows)
    return File(name="公共点.csv", content=base64.b64encode(content.encode()).decode())


@pytest.mark.parametrize("seed", range(32))
def test_K02_04_plane_fit_matches_exact_pair_differences(seed):
    rows = network(seed)
    expected = reference(rows)
    result = execute("survey.fit", Q, [data(rows)]).result
    for key, value in expected.items():
        assert result["fit"][key] == pytest.approx(value, rel=1e-9, abs=0)
    assert result["stats"]["checks"] == 4 and result["stats"]["controls"] == 8
    assert len(result["rows"]) == len(rows)


def benchmark():
    import collections
    import json

    maximum = collections.Counter()
    comparisons = 0
    networks = 512
    for seed in range(networks):
        points = network(seed)
        result = execute("survey.fit", Q, [data(points)])
        if result.error:
            raise ValueError(seed, result.error)
        for key, goal in reference(points).items():
            error = abs((result.result["fit"][key] - goal) / goal)
            if not math.isfinite(error):
                raise ValueError(seed, key)
            maximum[key] = max(maximum[key], error)
            comparisons += 1
    print(json.dumps({"networks": networks, "comparisons": comparisons, "maxRelative": maximum}))
    return max(maximum.values()) <= 1e-9


if __name__ == "__main__":
    raise SystemExit(0 if benchmark() else 1)
