"""Builds the "Is it healing?" stall game: pairs of rendered photos of one wound, with the truth and the app's own answer.

python tools/make_fest_rounds.py

The app's answer is whatever the real pipeline says. A round it gets wrong is kept and shown as wrong.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app import certainty  # noqa: E402
from app.evidence import quality, segment  # noqa: E402
from app.evidence.compare import compare  # noqa: E402
from app.evidence.measure import area_cm2  # noqa: E402
from app.evidence.phantom import make_scene, photograph  # noqa: E402

SIZE = (1200, 900)
# seed, skin, (true cm², camera), (true cm², camera)
ROUNDS = [
    (61, "light", (5.0, {"distance_mm": 215}), (5.0, {"distance_mm": 150})),
    (62, "tan", (7.5, {"distance_mm": 225}), (4.2, {"distance_mm": 160})),
    (63, "medium", (4.6, {"distance_mm": 155}), (6.6, {"distance_mm": 215})),
    (64, "deep", (6.5, {"distance_mm": 180}), (4.6, {"distance_mm": 185, "blur_mm": 1.6})),
    (65, "medium", (8.0, {"distance_mm": 170}), (7.7, {"distance_mm": 205, "tilt": (12, 8)})),
    (66, "dark", (9.0, {"distance_mm": 215}), (5.6, {"distance_mm": 170})),
]


def read(shot):
    report, m = quality.assess(shot.image)
    at = shot.wound_px.mean(0)
    found = segment.outline_at(shot.image, *at, m.corners if m else None, report["grade"] != "C")
    if not m or not found["polygon"]:
        return report, None, None
    d = certainty.draws(found["polygon"], m.corners.tolist(), shot.image.shape[:2])
    return report, area_cm2(np.array(found["polygon"]), m.corners, shot.image.shape[:2]), d


def main():
    out = ROOT / "frontend/public/fest"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, (seed, tone, *visits) in enumerate(ROUNDS, 1):
        shots = [
            photograph(make_scene(a, seed, tone, 0.2), size=SIZE, seed=seed + k, **cam)
            for k, (a, cam) in enumerate(visits)
        ]
        for k, s in zip("ab", shots):
            cv2.imwrite(str(out / f"{i}{k}.jpg"), s.image, [cv2.IMWRITE_JPEG_QUALITY, 86])
        (ra, area_a, da), (rb, area_b, db) = (read(s) for s in shots)
        pair = compare(ra, rb)
        blocked = pair["label"] == "not_comparable" or da is None or db is None
        c = None if blocked else certainty.change(da, db)
        true = [round(s.area_cm2, 1) for s in shots]
        change = true[1] / true[0] - 1
        rows.append(
            {
                "id": i,
                "true": true,
                # under 5% is less than anyone could see, so it counts as no real change
                "truth": "same" if abs(change) < 0.05 else "smaller" if change < 0 else "larger",
                "app": "retake" if blocked else c["verdict"],
                "p_smaller": c and c["p_smaller"],
                "measured": [a and round(a, 1) for a in (area_a, area_b)],
                "reasons": [r["text"] for r in pair["reasons"]],
            }
        )
        print(rows[-1])
    (ROOT / "frontend/src/fest.json").write_text(json.dumps(rows, indent=2) + "\n")


if __name__ == "__main__":
    main()
