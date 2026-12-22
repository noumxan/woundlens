"""Finds things in a record that do not agree with each other.

Each check compares two independent sources and says what to do. It never
corrects a record by itself. Limits are engineering choices.
"""

from __future__ import annotations

import math
from datetime import date

import cv2
import numpy as np

LIMITS = {"outline_dice": 0.70, "ruler_ratio": (0.55, 1.9), "weekly_change": 0.45, "photo_hash": 10}


def _finding(code: str, title: str, text: str, action: str) -> dict:
    return {"code": code, "title": title, "text": text, "action": action}


def photo_hash(bgr: np.ndarray) -> str:
    """256-bit difference hash as hex."""
    g = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), (17, 16), interpolation=cv2.INTER_AREA)
    return np.packbits(g[:, 1:] > g[:, :-1]).tobytes().hex()


def hash_distance(a: str, b: str) -> int:
    return (int(a, 16) ^ int(b, 16)).bit_count()


def outline_dice(a: list, b: list, shape: tuple[int, int]) -> float:
    masks = []
    for p in (a, b):
        m = np.zeros(shape, np.uint8)
        cv2.fillPoly(m, [np.round(np.asarray(p, float)).astype(np.int32)], 1)
        masks.append(m.astype(bool))
    total = masks[0].sum() + masks[1].sum()
    return float(2 * (masks[0] & masks[1]).sum() / total) if total else 1.0


def check(
    *,
    taken_on: date,
    polygon: list | None,
    area_cm2: float | None,
    suggestion: dict | None,
    shape: tuple[int, int],
    ruler: tuple[float, float] | None,
    exif_date: date | None,
    photo: str,
    others: list[dict],
    previous: dict | None,
    exudate: str,
    signs: list[str],
) -> list[dict]:
    """`others` are earlier photos as {"hash", "label"}. `previous` is {"area", "date"} of the last measured visit."""
    out = []
    if polygon and suggestion and suggestion.get("polygon") and suggestion.get("trusted"):
        d = outline_dice(polygon, suggestion["polygon"], shape)
        if d < LIMITS["outline_dice"]:
            out.append(
                _finding(
                    "D1",
                    "Your outline and the model disagree",
                    f"They overlap by {d:.0%}. One of them is missing part of the wound or includes healthy skin.",
                    "Check the edge, then keep whichever is right.",
                )
            )
    if ruler and area_cm2:
        expected = math.pi / 4 * ruler[0] * ruler[1]  # an ellipse, since length x width overstates area
        lo, hi = LIMITS["ruler_ratio"]
        if not lo <= area_cm2 / expected <= hi:
            out.append(
                _finding(
                    "D2",
                    "Ruler and photo sizes do not match",
                    f"{ruler[0]:g} by {ruler[1]:g} cm suggests about {expected:.1f} cm², but the photo gives {area_cm2:.1f} cm².",
                    "Check for a typing slip, or a marker that was not flat.",
                )
            )
    match = next((o for o in others if hash_distance(o["hash"], photo) <= LIMITS["photo_hash"]), None)
    if match:
        out.append(
            _finding(
                "D3",
                "This photo looks already used",
                f"It is almost identical to the one from {match['label']}.",
                "Upload the photo from this visit.",
            )
        )
    if exif_date and exif_date != taken_on:
        out.append(
            _finding(
                "D4",
                "Photo date and visit date differ",
                f"The camera says {exif_date:%d %b %Y}. The visit is {taken_on:%d %b %Y}.",
                "Correct the visit date or choose another photo.",
            )
        )
    if previous and area_cm2:
        days = max(1, (taken_on - previous["date"]).days)
        change = area_cm2 / previous["area"] - 1
        if abs(change) > LIMITS["weekly_change"] * max(1.0, days / 7):
            out.append(
                _finding(
                    "D5",
                    "Unusually fast change",
                    f"{change:+.0%} in {days} days. Real wounds rarely change this fast, so check the evidence first.",
                    "Compare the two photos and re-trace if needed.",
                )
            )
    if exudate == "none" and "pus" in signs:
        out.append(
            _finding(
                "D6",
                "Exudate and signs disagree",
                "Exudate is recorded as none, but purulent discharge is ticked.",
                "Correct one of them.",
            )
        )
    return out
