"""Whole-image quality features, computed at one working size so photos from different phones compare."""

from __future__ import annotations

import cv2
import numpy as np

FEATURE_NAMES = [
    "log_laplacian",
    "log_tenengrad",
    "hf_ratio",
    "bright_clip",
    "dark_clip",
    "p90_luma",
    "mean_luma",
    "contrast",
]
WORK = 512


def quality_features(bgr: np.ndarray) -> dict[str, float]:
    s = WORK / max(bgr.shape[:2])
    img = cv2.resize(bgr, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    f = g.astype(np.float32)
    lap = float(cv2.Laplacian(f, cv2.CV_32F).var())  # focus (Pertuz, Puig and Garcia, 2013)
    ten = float(np.mean(cv2.Sobel(f, cv2.CV_32F, 1, 0) ** 2 + cv2.Sobel(f, cv2.CV_32F, 0, 1) ** 2))
    fine = float(np.abs(f - cv2.GaussianBlur(f, (0, 0), 1.0)).mean())
    coarse = float(np.abs(f - cv2.GaussianBlur(f, (0, 0), 4.0)).mean())
    return {
        "log_laplacian": float(np.log1p(lap)),
        "log_tenengrad": float(np.log1p(ten)),
        "hf_ratio": fine / (coarse + 1e-3),
        "bright_clip": float((g >= 250).mean()),
        "dark_clip": float((g <= 5).mean()),
        "p90_luma": float(np.percentile(g, 90)),
        "mean_luma": float(g.mean()),
        "contrast": float(g.std()),
    }
