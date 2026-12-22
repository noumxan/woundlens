"""One short instruction at a time while the nurse aims the camera."""

from __future__ import annotations

import numpy as np

from .marker import detect, pose


def advise(bgr: np.ndarray, scale: float = 1.0) -> dict:
    """`scale` is how many times wider the final photo will be than this preview frame."""
    m = detect(bgr)
    if m is None:
        dark = float(np.percentile(bgr, 95)) < 70
        return {
            "ready": False,
            "tip": "Turn on more light" if dark else "Get the whole marker in view",
            "marker": None,
            "level": None,
        }
    h, w = bgr.shape[:2]
    normal = pose(m.corners, bgr.shape)[0][:, 2]
    level = [round(float(normal[0]), 3), round(float(normal[1]), 3)]
    detail = m.px_per_mm * scale
    if m.white < 150 or m.white - m.black < 80:
        tip = "Turn on more light"
    elif m.white_clip > 0.05:
        tip = "Too bright, block the glare"
    elif detail < 3.4:
        tip = "Move closer"
    elif m.tilt_deg > 15:
        tip = "Level the phone"
    elif m.edge_blur_mm > 0.75:
        tip = "Hold still"
    else:
        tip = "Good, hold it there"
    return {
        "ready": tip.startswith("Good"),
        "tip": tip,
        "marker": (m.corners / [w, h]).round(4).tolist(),
        "level": level,
    }
