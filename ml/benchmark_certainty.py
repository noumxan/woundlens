"""Does the uncertainty mean what it says? Checked on rendered phantoms with a simulated imperfect hand.

For each phantom the true outline is traced with random bias and wobble drawn
independently of the app. Reports how often the 90% range holds the true area,
and how often a change is called when the wound did not change at all.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app import certainty as C  # noqa: E402
from app.evidence import measure, quality  # noqa: E402
from app.evidence.phantom import make_scene, photograph  # noqa: E402

TONES = ["light", "medium", "tan", "dark", "deep"]


def trace(px: np.ndarray, px_per_mm: float, r: np.random.Generator) -> np.ndarray:
    """A hand: a constant offset plus slow wobble along the edge, uniform rather than normal on purpose."""
    c = px.mean(0)
    k = len(px)
    out = (px - c) / np.linalg.norm(px - c, axis=1, keepdims=True)
    t = np.linspace(0, 2 * np.pi, k, endpoint=False)
    wobble = sum(r.uniform(-0.45, 0.45) * np.cos(j * t + r.uniform(0, 6.28)) for j in range(2, 7)) / 2
    return (px + out * ((r.uniform(-0.6, 0.6) + wobble) * px_per_mm)[:, None])[::3]


def shoot(cm2: float, seed: int, r: np.random.Generator):
    s = photograph(
        make_scene(cm2, seed, TONES[seed % 5], 0.3),
        distance_mm=r.uniform(155, 215),
        tilt=(r.uniform(-14, 14), r.uniform(-14, 14)),
        focal=r.uniform(0.72, 0.9),
        seed=int(r.integers(1e6)),
    )
    q, m = quality.assess(s.image)
    if q["grade"] == "C":
        return None
    p = trace(s.wound_px, m.px_per_mm, r)
    return measure.area_cm2(p, m.corners, s.image.shape), C.draws(p, m.corners, s.image.shape[:2])


def main(n: int = 150) -> None:
    inside, width, false, found = [], [], {"certainty": [], "ten_percent_rule": []}, {0.9: [], 0.8: [], 0.7: []}
    for i in range(n):
        r = np.random.default_rng([31, i])
        cm2 = float(r.uniform(2, 18))
        a, b = shoot(cm2, 7000 + i, r), shoot(cm2, 7000 + i, r)
        if a is None or b is None:
            continue
        for area, d in (a, b):
            lo, hi = C.interval(d)
            inside.append(lo <= cm2 <= hi)
            width.append((hi - lo) / cm2)
        false["certainty"].append(C.change(a[1], b[1])["verdict"] != "uncertain")
        false["ten_percent_rule"].append(abs(b[0] / a[0] - 1) > 0.1)
        for k in found:
            c = shoot(cm2 * k, 7000 + i, r)
            if c:
                found[k].append(C.change(a[1], c[1])["verdict"] == "smaller")
    out = {
        "n_photos": len(inside),
        "target_coverage": 0.9,
        "coverage": round(float(np.mean(inside)), 3),
        "median_width": round(float(np.median(width)), 3),
        "false_change_rate": {k: round(float(np.mean(v)), 3) for k, v in false.items()},
        "detects_true_shrinkage": {f"{round((1 - k) * 100)}%": round(float(np.mean(v)), 3) for k, v in found.items()},
    }
    (Path(__file__).parent / "artifacts/certainty_metrics.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
