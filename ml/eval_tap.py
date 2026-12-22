"""Does tapping the wound help? Compares the automatic outline with the outline after one tap.

The tap is simulated: a point inside the expert mask, moved at random by up to a third
of the distance to the wound edge. Real taps by nurses still have to be tested.
    python eval_tap.py --split dev      choose settings here
    python eval_tap.py                  held-out and external photos, once settings are fixed
"""

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from woundml import data as D
from woundml import more
from woundml.metrics import bootstrap_ci

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.evidence import segment as S  # noqa: E402


S.tissue = lambda *_: None  # not scored here


def filled(out: dict, shape) -> np.ndarray:
    m = np.zeros(shape, np.uint8)
    if out["polygon"]:
        cv2.fillPoly(m, [np.round(out["polygon"]).astype(np.int32)], 1)
    return m > 0


def biggest(mask: np.ndarray) -> np.ndarray:
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    return lab == 1 + st[1:, cv2.CC_STAT_AREA].argmax()


def score(pairs: list, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    auto, tap, trusted, found, agree = [], [], [], [0, 0], []
    for a, b in pairs:
        bgr = cv2.imread(str(D.DATA / a))
        mask = D.read_mask(D.DATA / b)
        if mask.shape != bgr.shape[:2]:
            mask = cv2.resize(mask, bgr.shape[1::-1], interpolation=cv2.INTER_NEAREST)
        x0, y0, x1, y1 = D.content_box(bgr)
        bgr, mask = bgr[y0:y1, x0:x1], mask[y0:y1, x0:x1] > 127
        if not mask.any():
            continue
        one = biggest(mask)  # a tap picks one wound, so both methods are scored on the largest
        dist = cv2.distanceTransform(np.pad(one, 1).astype(np.uint8), cv2.DIST_L2, 5)[1:-1, 1:-1]
        y, x = np.unravel_index(dist.argmax(), dist.shape)
        r, t = dist.max() / 3 * np.sqrt(rng.random()), rng.random() * 2 * np.pi
        A, T = S.suggest(bgr), S.outline_at(bgr, x + r * np.cos(t), y + r * np.sin(t))
        found[0] += A["polygon"] is not None
        found[1] += T["polygon"] is not None
        auto.append(S._dice(filled(A, one.shape), one))
        tap.append(S._dice(filled(T, one.shape), one))
        agree.append(T["agreement"])
        if T["trusted"]:
            trusted.append(tap[-1])
    auto, tap = np.array(auto), np.array(tap)
    row = lambda v: {
        "dice_mean": round(float(v.mean()), 4),
        "dice_ci95": bootstrap_ci(v),
        "missed_under_0.5": round(float((v < 0.5).mean()), 3),
    }
    global CUT
    good, agree = tap >= 0.7, np.array(agree)
    CUT = max(np.unique(agree), key=lambda c: (agree[good] >= c).mean() + ((agree[~good] < c).mean() if (~good).any() else 0))
    return {
        "n": len(auto),
        "automatic": {**row(auto), "outline_found": found[0]},
        "one_tap": {**row(tap), "outline_found": found[1]},
        "gain": {"dice_mean": round(float((tap - auto).mean()), 4), "dice_ci95": bootstrap_ci(tap - auto)},
        "tap_trusted_share": round(len(trusted) / len(tap), 3),
        "tap_dice_when_trusted": round(float(np.mean(trusted)), 4) if trusted else None,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "final"], default="final")
    a = ap.parse_args()
    splits = json.loads((ROOT / "ml/artifacts/splits.json").read_text())
    lut = more.load()["lutseg"]
    if a.split == "dev":
        print(json.dumps(score(splits["dev"] + lut["dev"]), indent=1))
        cfg = json.loads((S.MODELS / "config.json").read_text())
        cfg["tap_agreement_min"] = float(CUT)  # below this, the app says it is unsure
        (S.MODELS / "config.json").write_text(json.dumps(cfg, indent=1))
        print(cfg)
    else:
        out = {
            "tap": "simulated",
            "windows": S.WINDOWS,
            "dev": score(splits["dev"]),
            "test": score(splits["test"]),
            "external": score(splits["external"]),
            "lutseg": score(lut["test"]),
        }
        (ROOT / "ml/artifacts/tap_metrics.json").write_text(json.dumps(out, indent=1))
        print(json.dumps(out, indent=1))
