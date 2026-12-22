"""Is a measured change real, or just measurement error?

Every area is re-measured many times with the inputs nudged by the errors that
really occur: marker corners found slightly off, a hand that traces slightly in
or out, and a phone lens we have not calibrated. The spread of answers is the
uncertainty. Two visits are then compared draw by draw.

The error sizes are assumptions, listed in ERRORS and checked for coverage on
rendered phantoms by ml/benchmark_certainty.py. They need repeat tracings by
real users before anyone relies on them.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np

from .evidence.measure import polygon_area, to_mm

ERRORS = {
    "corner_px": 0.35,  # marker corner position, per 1000 px of image width
    "trace_bias_mm": 0.35,  # tracing consistently inside or outside the edge
    "trace_noise_mm": 0.5,  # wobble along the edge
    "focal": 0.08,  # relative error in the assumed focal length
    "plane_deg": 2.5,  # marker not lying perfectly in the wound's plane
}
# How far one clinician's edge sits from another's, as a share of the wound's own size. Measured, not assumed:
# five clinicians, 46 photos, LUTSeg (CC BY 4.0), see ml/expert_agreement.py.
BETWEEN_PEOPLE = np.array(
    [
        -0.1978,
        -0.0871,
        -0.0493,
        -0.0374,
        -0.0279,
        -0.0186,
        -0.0146,
        -0.0102,
        -0.0059,
        -0.0016,
        -0.0000,
        0.0000,
        -0.0000,
        -0.0000,
        0.0000,
        0.0016,
        0.0059,
        0.0102,
        0.0146,
        0.0186,
        0.0279,
        0.0374,
        0.0493,
        0.0871,
        0.1978,
    ]
)
DRAWS = 400


def _seed(polygon: np.ndarray, corners: np.ndarray) -> np.random.Generator:
    """Same photo and outline, same answer, every time."""
    return np.random.default_rng(int(abs(polygon.sum() * 1000 + corners.sum() * 10)) % 2**32)


def draws(polygon: list, corners: list, shape: tuple[int, int], n: int = DRAWS, people: bool = False) -> np.ndarray:
    """Plausible true areas in cm². `people` adds the measured difference between two clinicians."""
    p, c = np.asarray(polygon, float), np.asarray(corners, float)
    rng = _seed(p, c)
    mm = to_mm(p, c, shape)
    area, k = polygon_area(mm), len(mm)
    perimeter = float(np.linalg.norm(np.roll(mm, -1, 0) - mm, axis=1).sum())
    # calibration: re-solve the marker pose with shifted corners
    calib = np.empty(48)
    sd = ERRORS["corner_px"] * max(shape) / 1000
    for i in range(len(calib)):
        try:
            calib[i] = polygon_area(to_mm(p, c + rng.normal(0, sd, c.shape), shape)) / area
        except ValueError:
            calib[i] = 1.0
    scale = rng.choice(calib, n) * (1 + rng.normal(0, ERRORS["focal"], n) * _tilt_weight(c, shape))
    scale *= 1 + np.sin(np.radians(rng.normal(0, ERRORS["plane_deg"], n))) * math.tan(math.radians(_tilt(c, shape)))
    # tracing: a band of width b along an edge of length P changes area by about b * P
    shift = rng.normal(0, ERRORS["trace_bias_mm"], n) + rng.normal(
        0, ERRORS["trace_noise_mm"] / math.sqrt(max(6, k / 4)), n
    )
    if people:
        shift = shift + rng.choice(BETWEEN_PEOPLE, n) * math.sqrt(area)
    return np.maximum(0.05 * area, area * scale + shift * perimeter) / 100


def _tilt(c: np.ndarray, shape) -> float:
    from .evidence.marker import pose

    return float(np.degrees(np.arccos(min(1.0, abs(pose(c, shape)[0][2, 2])))))


def _tilt_weight(c: np.ndarray, shape) -> float:
    """Focal length only matters when the camera is tilted."""
    return math.sin(math.radians(min(60.0, _tilt(c, shape)))) * 0.8


def interval(d: np.ndarray, level: float = 0.9) -> tuple[float, float]:
    a = (1 - level) / 2
    lo, hi = np.quantile(d, [a, 1 - a])
    return round(float(lo), 2), round(float(hi), 2)


def change(before: np.ndarray, after: np.ndarray) -> dict:
    """Probability that the wound is truly smaller, and a plain verdict."""
    p = float((after[None, :] < before[:, None]).mean())
    ratio = np.sort((after[None, ::4] / before[::4, None]).ravel()) - 1
    lo, hi = np.quantile(ratio, [0.05, 0.95])
    verdict = "smaller" if p >= 0.95 else "larger" if p <= 0.05 else "uncertain"
    return {"p_smaller": round(p, 3), "verdict": verdict, "low": round(float(lo), 3), "high": round(float(hi), 3)}


def edge_speed(area_a: float, perim_a: float, area_b: float, perim_b: float, days: int) -> float | None:
    """Average inward movement of the wound edge in mm per week (Gilman, 1990). Fair to both big and small wounds."""
    mean = (perim_a + perim_b) / 2
    return round((area_a - area_b) * 100 / mean / days * 7, 2) if days > 0 and mean > 0 else None


def perimeter_mm(polygon: list, corners: list, shape: tuple[int, int]) -> float:
    mm = to_mm(np.asarray(polygon, float), np.asarray(corners, float), shape)
    return float(np.linalg.norm(np.roll(mm, -1, 0) - mm, axis=1).sum())


def forecast(visits: list[tuple[date, np.ndarray]], horizon: int = 42) -> dict | None:
    """Carries the recent trend forward, assuming a steady percentage change per day.

    Needs three usable visits over at least ten days. It is a "what if nothing
    changes" line and says nothing about why a wound heals or stalls.
    """
    if len(visits) < 3 or (visits[-1][0] - visits[0][0]).days < 10:
        return None
    t = np.array([(d - visits[-1][0]).days for d, _ in visits], float)
    y = np.log(np.stack([d for _, d in visits]))  # visits x draws
    tm = t.mean()
    slope = ((t - tm)[:, None] * (y - y.mean(0))).sum(0) / ((t - tm) ** 2).sum()
    icept = y.mean(0) - slope * tm
    resid = float(np.sqrt(((y - icept - slope * t[:, None]) ** 2).sum(0).mean() / max(1, len(t) - 2)))
    rng = np.random.default_rng(1)
    slope = slope + rng.normal(0, resid / math.sqrt(((t - tm) ** 2).sum()), slope.shape)
    days = np.arange(0, horizon + 1, 7)
    paths = np.exp(
        icept + slope * days[:, None] + rng.normal(0, resid, slope.shape) * np.sqrt(1 + days[:, None] / horizon)
    )
    band = np.quantile(paths, [0.1, 0.5, 0.9], axis=1)
    half = -math.log(2) / slope
    ok = slope < 0
    return {
        "days": days.tolist(),
        "low": band[0].round(2).tolist(),
        "mid": band[1].round(2).tolist(),
        "high": band[2].round(2).tolist(),
        "p_shrinking": round(float(ok.mean()), 3),
        "halving_days": round(float(np.median(half[ok]))) if ok.mean() > 0.9 else None,
    }
