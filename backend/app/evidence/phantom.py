"""Synthetic wound phantoms with exactly known area.

make_scene() draws a flat patch of skin with a wound and a marker, in millimetres.
photograph() views that scene through a virtual phone camera. Used for tests,
demo data and the first benchmark. Printed phantoms replace it in the real study.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .marker import DICT, MARKER_ID, MARKER_MM
from .measure import polygon_area

PX = 8  # scene pixels per mm
TONES = {
    "light": (188, 208, 236),
    "medium": (120, 158, 206),
    "tan": (84, 122, 176),
    "dark": (46, 68, 106),
    "deep": (32, 44, 68),
}  # BGR


@dataclass
class Scene:
    plane: np.ndarray
    wound_mm: np.ndarray
    area_cm2: float
    marker_xy: tuple[float, float]


@dataclass
class Shot:
    image: np.ndarray
    wound_px: np.ndarray
    area_cm2: float


def _noise(shape, rng, scales=(64, 24, 9, 3), weights=(1, 0.7, 0.45, 0.3)) -> np.ndarray:
    h, w = shape
    out = np.zeros(shape, np.float32)
    for s, k in zip(scales, weights):
        g = rng.standard_normal((h // s + 3, w // s + 3)).astype(np.float32)
        out += k * cv2.resize(g, (w, h), interpolation=cv2.INTER_CUBIC)
    return out / np.sqrt(sum(k * k for k in weights))


def blob(area_cm2: float, seed: int, aspect: float = 1.35, rough: float = 0.09, n: int = 160) -> np.ndarray:
    """Smooth irregular outline in mm, centred on 0, scaled to the exact area."""
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    r = 1 + sum(rng.normal(0, rough / (k**0.7)) * np.cos(k * t + rng.uniform(0, 6.28)) for k in range(2, 8))
    p = np.c_[r * np.cos(t) * np.sqrt(aspect), r * np.sin(t) / np.sqrt(aspect)]
    a = rng.uniform(-0.4, 0.4)
    p = p @ np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
    return p * np.sqrt(area_cm2 * 100 / polygon_area(p))


def make_scene(
    area_cm2: float,
    seed: int = 0,
    tone: str = "medium",
    slough: float = 0.25,
    texture_seed: int | None = None,
    size_mm=(170, 130),
    aspect: float = 1.35,
) -> Scene:
    rng = np.random.default_rng(seed if texture_seed is None else texture_seed)
    w, h = size_mm[0] * PX, size_mm[1] * PX
    img = np.empty((h, w, 3), np.float32)
    img[:] = TONES[tone]
    img *= (1 + 0.045 * _noise((h, w), rng, (260, 90, 14, 3), (1, 0.6, 0.25, 0.25)))[..., None]
    outline = blob(area_cm2, seed, aspect)
    centre = np.array([size_mm[0] * 0.42, size_mm[1] * 0.5])
    wound_mm = outline + centre
    pts = np.round(wound_mm * PX * 16).astype(np.int32)
    mask = np.zeros((h, w), np.uint8)
    cv2.fillPoly(mask, [pts], 255, cv2.LINE_AA, 4)
    inside = cv2.distanceTransform((mask > 127).astype(np.uint8), cv2.DIST_L2, 5) / PX
    outside = cv2.distanceTransform((mask <= 127).astype(np.uint8), cv2.DIST_L2, 5) / PX
    # inflamed skin around the wound, then a pale rim
    halo = np.exp(-outside / 7.0)[..., None] * 0.42
    img = img * (1 - halo) + np.array([0.62, 0.58, 1.02], np.float32) * img * halo
    rim = np.exp(-(((outside - 0.7) / 0.9) ** 2))[..., None] * 0.32
    img = (
        img * (1 - rim)
        + np.array([150, 178, 214], np.float32) * rim * (0.35 + 0.65 * np.mean(TONES[tone]) / 200)
        + img * rim * 0.2
    )
    # granulation bed with slough patches
    red = np.empty_like(img)
    red[:] = (44, 38, 158)
    red *= (1 + 0.2 * _noise((h, w), rng, (40, 14, 6, 3), (0.7, 1, 0.9, 0.5)))[..., None]
    red *= (0.72 + 0.28 * np.clip(inside / 3.5, 0, 1))[..., None]
    yellow = np.empty_like(img)
    yellow[:] = (92, 158, 196)
    yellow *= (1 + 0.1 * _noise((h, w), rng, (20, 8, 3), (1, 0.7, 0.4)))[..., None]
    patch = _noise((h, w), rng, (70, 28, 10), (1, 0.8, 0.3))
    vals = patch[mask > 127]
    if slough > 0 and len(vals):
        s = np.clip((patch - np.quantile(vals, 1 - slough)) * 2.6 + 0.5, 0, 1)[..., None] * 0.88
        red = red * (1 - s) + yellow * s
    wet = np.clip(_noise((h, w), rng, (30, 9, 4), (0.6, 1, 0.8)) - 1.75, 0, 1)[..., None]
    red = red + wet * 150
    a = (cv2.GaussianBlur(mask, (0, 0), PX * 0.12).astype(np.float32) / 255)[..., None]
    img = img * (1 - a) + red * a
    return Scene(
        np.clip(img, 0, 255).astype(np.uint8),
        wound_mm,
        polygon_area(wound_mm) / 100,
        (size_mm[0] * 0.83, size_mm[1] * 0.27),
    )


def _card() -> tuple[np.ndarray, float]:
    side = int(MARKER_MM + 8) * PX
    card = np.full((side, side, 3), 238, np.uint8)
    m = cv2.aruco.generateImageMarker(DICT, MARKER_ID, int(MARKER_MM * PX), borderBits=1)
    o = 4 * PX
    card[o : o + len(m), o : o + len(m)] = np.clip(m[..., None], 24, 238)
    return card, MARKER_MM + 8


def _rot(rx: float, ry: float, rz: float) -> np.ndarray:
    return (
        cv2.Rodrigues(np.radians([rx, 0, 0]))[0]
        @ cv2.Rodrigues(np.radians([0, ry, 0]))[0]
        @ cv2.Rodrigues(np.radians([0, 0, rz]))[0]
    )


def photograph(
    scene: Scene,
    *,
    distance_mm=230.0,
    tilt=(0.0, 0.0),
    roll=0.0,
    marker_curl=0.0,
    blur_mm=0.0,
    motion_mm=0.0,
    gain=1.0,
    gradient=0.15,
    warmth=0.0,
    noise=2.0,
    focal=0.8,
    size=(1200, 900),
    jpeg=90,
    seed=0,
) -> Shot:
    """marker_curl tips the marker card away from the wound plane, as happens on a curved limb."""
    rng = np.random.default_rng(seed)
    W, H = size
    f = focal * W
    K = np.array([[f, 0, W / 2], [0, f, H / 2], [0, 0, 1]], float)
    R = _rot(tilt[0], tilt[1], roll)
    aim = np.array([scene.plane.shape[1] / PX * 0.52, scene.plane.shape[0] / PX * 0.48, 0])
    T = np.array([0, 0, distance_mm]) - R @ aim

    def plane_h(Rp, Tp):  # maps plane mm (x, y) to pixels
        return K @ np.c_[Rp[:, 0], Rp[:, 1], Tp]

    Hs = plane_h(R, T) @ np.diag([1 / PX, 1 / PX, 1])
    img = cv2.warpPerspective(scene.plane, Hs, (W, H), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REFLECT_101)
    card, side = _card()
    Rm = R @ _rot(0, marker_curl, 0)
    origin = R @ np.array([scene.marker_xy[0], scene.marker_xy[1], 0]) + T  # card centre
    Tm = origin - Rm @ np.array([side / 2, side / 2, 0])
    Hm = plane_h(Rm, Tm) @ np.diag([1 / PX, 1 / PX, 1])
    ss = cv2.warpPerspective(card, Hm, (W, H), flags=cv2.INTER_AREA)
    al = cv2.warpPerspective(np.full(card.shape[:2], 255, np.uint8), Hm, (W, H), flags=cv2.INTER_LINEAR)
    al = (al.astype(np.float32) / 255)[..., None]
    shadow = cv2.GaussianBlur(al[..., 0], (0, 0), 6)[..., None] * 0.18
    out = img * (1 - shadow) * (1 - al) + ss * al
    # light falls off across the frame, applied in linear light
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    d = np.deg2rad(rng.uniform(0, 360))
    ramp = 1 + gradient * ((xx / W - 0.5) * np.cos(d) + (yy / H - 0.5) * np.sin(d)) * 2
    lin = (
        (np.clip(out, 0, 255) / 255) ** 2.2 * ramp[..., None] * gain * np.array([1 - warmth, 1, 1 + warmth], np.float32)
    )
    px_mm = f / distance_mm
    lin = lin.astype(np.float32)
    if blur_mm > 0:
        lin = cv2.GaussianBlur(lin, (0, 0), blur_mm * px_mm)
    if motion_mm > 0:
        k = max(3, int(motion_mm * px_mm) | 1)
        ker = np.zeros((k, k), np.float32)
        ker[k // 2] = 1
        ker = cv2.warpAffine(ker, cv2.getRotationMatrix2D((k // 2, k // 2), rng.uniform(0, 180), 1), (k, k))
        lin = cv2.filter2D(lin, -1, ker / ker.sum())
    out = np.clip(lin, 0, 1) ** (1 / 2.2) * 255 + rng.normal(0, noise, lin.shape)
    out = np.clip(out, 0, 255).astype(np.uint8)
    out = cv2.imdecode(cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, jpeg])[1], 1)
    wound = cv2.perspectiveTransform(scene.wound_mm.reshape(-1, 1, 2), plane_h(R, T)).reshape(-1, 2)
    return Shot(out, wound, scene.area_cm2)
