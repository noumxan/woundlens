"""Removes photos that may show a written label or ruler, because some carry a patient's name.

It looks for bright, colourless areas with writing-like edges and is set to
throw away too many rather than too few. Flagged photos are deleted from disk.
    python screen_labels.py --delete
"""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from woundml import data as D

FOLDER = D.DATA / "wseg/wseg_dataset"


def label_score(bgr: np.ndarray) -> float:
    """Largest share of the photo covered by one bright, colourless patch that has print or writing on it."""
    img = cv2.resize(bgr, (331, 331), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.int16)
    chroma = np.hypot(lab[..., 1] - 128, lab[..., 2] - 128)
    light = lab[..., 0]
    grey = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    hat = cv2.morphologyEx(grey, cv2.MORPH_BLACKHAT, np.ones((9, 9), np.uint8)) > 28  # thin dark strokes
    best = 0.0
    # white card in neutral light, then card tinted by warm or coloured light, which needs more writing to count
    for colour, writing in ((17, 0.035), (34, 0.075)):
        pale = ((chroma < colour) & (light > max(120, np.percentile(light, 55)))).astype(np.uint8)
        pale = cv2.morphologyEx(pale, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        n, lb, st, _ = cv2.connectedComponentsWithStats(pale)
        for i in range(1, n):
            a = st[i, cv2.CC_STAT_AREA]
            if a > 0.006 * pale.size and hat[lb == i].mean() > writing:
                best = max(best, a / pale.size)
    return best


def around_wound(img: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Crops to the wound and its surroundings, which cuts off most of what lies at the edges."""
    ys, xs = np.where(mask > 127)
    side = int(max(110, 1.9 * max(np.ptp(ys), np.ptp(xs)) + 30))
    h, w = mask.shape
    y0, x0 = max(0, int(ys.min() + ys.max() - side) // 2), max(0, int(xs.min() + xs.max() - side) // 2)
    return img[y0 : min(h, y0 + side), x0 : min(w, x0 + side)], mask[y0 : min(h, y0 + side), x0 : min(w, x0 + side)]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--delete", action="store_true")
    a = ap.parse_args()
    files = sorted((FOLDER / "sample").glob("*.jpg"))
    flagged = [p for p in files if label_score(cv2.imread(str(p))) > 0]
    print(len(files), "photos,", len(flagged), "flagged,", len(files) - len(flagged), "kept")
    if a.delete:
        for p in flagged:
            p.unlink()
            (FOLDER / "mask" / p.name).unlink()
        kept = [p for p in files if p.exists()]
        dropped = 0
        for p in kept:
            img, mask = cv2.imread(str(p)), cv2.imread(str(FOLDER / "mask" / p.name), 0)
            mask = cv2.resize(mask, img.shape[1::-1], interpolation=cv2.INTER_NEAREST)
            mask = cv2.morphologyEx((mask > 127).astype(np.uint8) * 255, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
            p.unlink()
            (FOLDER / "mask" / p.name).unlink()
            if not mask.any():
                dropped += 1
                continue
            img, mask = around_wound(img, mask)
            cv2.imwrite(str(p.with_suffix(".png")), img)
            cv2.imwrite(str((FOLDER / "mask" / p.name).with_suffix(".png")), mask)
        (D.OUT / "wseg_screen.json").write_text(json.dumps({"published": len(files), "removed": len(flagged), "kept": len(kept) - dropped, "cropped_to_wound": True}))
    else:
        rng = np.random.default_rng(3)
        kept = [p for p in files if p not in set(flagged)]
        for name, group in (("kept", kept), ("flagged", flagged)):
            t = [cv2.resize(cv2.imread(str(p)), (84, 84), interpolation=cv2.INTER_AREA) for p in rng.choice(group, 180, False)]
            cv2.imwrite(f"/tmp/screen_{name}.jpg", np.vstack([np.hstack(t[i : i + 18]) for i in range(0, 180, 18)]))
