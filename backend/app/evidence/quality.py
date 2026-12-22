"""Quality gate: grades a photo A, B or C from focus, exposure, marker, tilt and resolution.

Exposure is read from the marker's printed white and black, never from skin, so
skin tone cannot move the result. All thresholds are engineering choices tuned
on synthetic phantoms. They are not clinically validated.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from .features import quality_features
from .marker import Marker, detect

THRESHOLDS = {  # name: (limit for grade A, limit for grade B); beyond B is a fail
    "edge_blur_mm": (0.55, 0.95),
    "white_clip": (0.05, 0.35),
    "white_min": (150.0, 100.0),
    "marker_contrast": (80.0, 45.0),
    "tilt_deg": (20.0, 35.0),
    "px_per_mm": (3.4, 2.2),
}


@dataclass
class Check:
    name: str
    level: str  # pass | warn | fail
    value: float | None
    unit: str
    message: str


def _level(v: float, limits: tuple[float, float], low_is_good: bool) -> str:
    a, b = limits
    if low_is_good:
        return "pass" if v <= a else "warn" if v <= b else "fail"
    return "pass" if v >= a else "warn" if v >= b else "fail"


def assess(bgr: np.ndarray, thresholds: dict | None = None) -> tuple[dict, Marker | None]:
    t = {**THRESHOLDS, **(thresholds or {})}
    m = detect(bgr)
    feats = quality_features(bgr)
    if m is None:
        checks = [Check("marker", "fail", None, "", "Scale marker not found, so the photo cannot be measured.")]
        return {"grade": "C", "checks": [asdict(c) for c in checks], "features": feats, "marker": None}, None
    say = {
        "focus": {
            "pass": "Sharp enough to trace.",
            "warn": "Slightly soft edges.",
            "fail": "Too blurred to trace reliably.",
        },
        "exposure": {
            "pass": "Lighting is even on the marker.",
            "warn": "Lighting is off, but usable.",
            "fail": "Too bright or too dark to judge the wound edge.",
        },
        "angle": {
            "pass": "Camera is close to square-on.",
            "warn": "Camera is tilted.",
            "fail": "Steep angle or curled marker, so area may be wrong.",
        },
        "resolution": {
            "pass": "Enough detail.",
            "warn": "Taken from quite far away.",
            "fail": "Too far away for a reliable area.",
        },
    }
    focus = _level(m.edge_blur_mm, t["edge_blur_mm"], True)
    order = {"pass": 0, "warn": 1, "fail": 2}
    exposure = max(
        (
            _level(m.white_clip, t["white_clip"], True),
            _level(m.white, t["white_min"], False),
            _level(m.white - m.black, t["marker_contrast"], False),
        ),
        key=order.get,
    )
    angle = _level(m.tilt_deg, t["tilt_deg"], True)
    res = _level(m.px_per_mm, t["px_per_mm"], False)
    checks = [
        Check("marker", "pass", None, "", "Scale marker found."),
        Check("focus", focus, round(m.edge_blur_mm, 2), "mm edge width", say["focus"][focus]),
        Check("exposure", exposure, round(m.white, 0), "marker white, 0-255", say["exposure"][exposure]),
        Check("angle", angle, round(m.tilt_deg, 1), "degrees", say["angle"][angle]),
        Check("resolution", res, round(m.px_per_mm, 1), "px per mm", say["resolution"][res]),
    ]
    worst = max((c.level for c in checks), key=order.get)
    grade = {"pass": "A", "warn": "B", "fail": "C"}[worst]
    marker = {
        "corners": m.corners.round(2).tolist(),
        "px_per_mm": round(m.px_per_mm, 4),
        "tilt_deg": round(m.tilt_deg, 2),
        "white": round(m.white, 1),
        "black": round(m.black, 1),
    }
    return {"grade": grade, "checks": [asdict(c) for c in checks], "features": feats, "marker": marker}, m
