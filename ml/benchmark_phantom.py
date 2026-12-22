"""First O4 benchmark on rendered phantoms: is the quality gate right, and how far off is the area?

A photo counts as unusable when a fault was added at a clearly harmful level.
Thresholds in app/evidence/quality.py were set by eye on seeds below 1000; this
script reports on seeds from 5000 up. Swap render() for real photographs of
printed phantoms to produce the figures for the dissertation.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.evidence import measure, quality  # noqa: E402
from app.evidence.phantom import TONES, make_scene, photograph  # noqa: E402

FAULTS = {
    "none": lambda r: {},
    "blur": lambda r: {"blur_mm": r.uniform(0.4, 0.9)},
    "motion": lambda r: {"motion_mm": r.uniform(1.8, 4.0)},
    "too_bright": lambda r: {"gain": r.uniform(2.2, 5.0)},
    "too_dark": lambda r: {"gain": r.uniform(0.03, 0.1)},
    "steep_angle": lambda r: {"tilt": (r.uniform(38, 50), 0)},
    "curled_marker": lambda r: {"marker_curl": r.uniform(36, 50)},
}


def main(n: int = 60) -> None:
    out: dict = {}
    err = {k: [] for k in ("scale", "homography", "pose")}
    by_tilt = {k: {"0-10": [], "10-20": [], "20-30": []} for k in err}
    ok, tones = {f: [] for f in FAULTS}, {t: [] for t in TONES}
    names = list(TONES)
    for i in range(n):
        for fault, make in FAULTS.items():
            r = np.random.default_rng([5000 + i, list(FAULTS).index(fault)])
            tone = names[i % len(names)]
            cm2 = float(r.uniform(1.5, 22))
            base = {
                "distance_mm": r.uniform(150, 230),
                "roll": r.uniform(-20, 20),
                "gradient": r.uniform(0, 0.25),
                "gain": r.uniform(0.7, 1.05),
                "tilt": (r.uniform(-14, 14), r.uniform(-14, 14)),
                "focal": r.uniform(0.72, 0.9),
                "seed": 5000 + i,
            }
            shot = photograph(make_scene(cm2, 5000 + i, tone, r.uniform(0, 0.6)), **{**base, **make(r)})
            q, m = quality.assess(shot.image)
            usable = q["grade"] != "C"
            right = usable == (fault == "none")
            ok[fault].append(right)
            tones[tone].append(right)
            if fault == "none" and m:
                for k in err:
                    err[k].append(100 * abs(measure.area_cm2(shot.wound_px, m.corners, shot.image.shape, k) / cm2 - 1))
    for i in range(90):  # tilt sweep
        r = np.random.default_rng([9000 + i])
        t = i % 3
        cm2, ang, d = float(r.uniform(2, 20)), r.uniform(10 * t, 10 * t + 10), r.uniform(0, 6.28)
        shot = photograph(
            make_scene(cm2, 9000 + i, names[i % 5]),
            distance_mm=185,
            tilt=(ang * np.cos(d), ang * np.sin(d)),
            focal=r.uniform(0.72, 0.9),
            seed=i,
        )
        _, m = quality.assess(shot.image)
        if m:
            for k in err:
                by_tilt[k][["0-10", "10-20", "20-30"][t]].append(
                    100 * abs(measure.area_cm2(shot.wound_px, m.corners, shot.image.shape, k) / cm2 - 1)
                )
    bad = [x for f, v in ok.items() if f != "none" for x in v]
    out["gate"] = {
        "n": n * len(FAULTS),
        "balanced_accuracy": round(float((np.mean(ok["none"]) + np.mean(bad)) / 2), 4),
        "correct_by_condition": {k: round(float(np.mean(v)), 3) for k, v in ok.items()},
        "correct_by_tone": {k: round(float(np.mean(v)), 3) for k, v in tones.items()},
    }
    out["area"] = {
        "n": len(err["pose"]),
        "note": "exact outline, so this is calibration error only",
        **{
            k: {"mape": round(float(np.mean(v)), 2), "p95": round(float(np.percentile(v, 95)), 2)}
            for k, v in err.items()
        },
    }
    out["area_error_by_tilt_deg"] = {
        k: {b: round(float(np.mean(v)), 2) for b, v in d.items()} for k, d in by_tilt.items()
    }
    (Path(__file__).parent / "artifacts/phantom_metrics.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
