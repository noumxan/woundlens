"""Simulated phone photos of the sample cards, each tapped once.  python ml/sample_cards.py

A stand-in until real phones have photographed them. Random tilt, distance, framing, blur, light and noise.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.evidence import quality, segment  # noqa: E402
from app.evidence.measure import area_cm2  # noqa: E402

VIEWS, W, H, PX = 12, 1920, 1440, 8


def photo(card, rng):
    """The card on a grey desk, through a tilted camera. Also returns the card-to-photo mapping."""
    f = 0.8 * W
    k = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1.0]])
    r = cv2.Rodrigues(np.radians(rng.uniform(-14, 14, 3)))[0]
    t = np.array([rng.uniform(-6, 6), rng.uniform(-5, 5), rng.uniform(105, 210)]) - r @ np.array([60, 45, 0])
    p = k @ np.c_[r[:, 0], r[:, 1], t] @ np.diag([1 / PX, 1 / PX, 1])
    img = cv2.warpPerspective(card, p, (W, H), flags=cv2.INTER_AREA, borderValue=(120, 125, 128)).astype(np.float32)
    img = cv2.GaussianBlur(img, (0, 0), rng.uniform(0.6, 1.4)) * rng.uniform(0.75, 1.12) + rng.normal(0, 3, img.shape)
    return np.clip(img, 0, 255).astype(np.uint8), p


def main():
    rng = np.random.default_rng(22)
    rows = []
    for c in json.loads((ROOT / "frontend/src/samples.json").read_text()):
        card = cv2.imread(str(ROOT / f"frontend/public/samples/{c['id']}.jpg"))
        for _ in range(VIEWS):
            img, p = photo(card, rng)
            report, m = quality.assess(img)
            at = p @ np.array([0.41 * card.shape[1], 0.5 * card.shape[0], 1])
            s = segment.outline_at(img, *(at[:2] / at[2]), m.corners if m else None, report["grade"] != "C")
            area = area_cm2(np.array(s["polygon"]), m.corners, img.shape[:2]) if s["polygon"] and m else None
            rows.append(
                {**c, "grade": report["grade"], "measured": area, "found": bool(s["polygon"]), "sure": s["trusted"]}
            )
    wounds = [r for r in rows if r["area"]]

    def error(some):
        e = [100 * (r["measured"] / r["area"] - 1) for r in some if r["measured"]]
        return {
            "n": len(e),
            "mean_abs_pct": round(float(np.mean(np.abs(e))), 1),
            "mean_pct": round(float(np.mean(e)), 1),
        }

    out = {
        "what": "simulated photos of rendered cards, one tap each",
        "views_per_card": VIEWS,
        "wounds": {
            "photos": len(wounds),
            "found": sum(r["found"] for r in wounds),
            "area_error": error(wounds),
            "area_error_worst": round(
                max(100 * abs(r["measured"] / r["area"] - 1) for r in wounds if r["measured"]), 1
            ),
            "by_skin": {
                t: error([r for r in wounds if r["skin"] == t]) for t in ("light", "medium", "tan", "dark", "deep")
            },
        },
        "tricks": {
            f"{c}": {
                "photos": len(some := [r for r in rows if r["id"] == c]),
                "kind": some[0]["kind"],
                "outlined": sum(r["found"] for r in some),
                "outlined_and_sure": sum(r["sure"] for r in some),
            }
            for c in (11, 12, 13)
        },
    }
    (ROOT / "ml/artifacts/sample_cards.json").write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out))


if __name__ == "__main__":
    main()
