"""Scale and pose from one printed ArUco marker (Garrido-Jurado et al., 2014)."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

DICT = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
MARKER_ID = 0
MARKER_MM = 20.0
_params = cv2.aruco.DetectorParameters()
_params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
_detector = cv2.aruco.ArucoDetector(DICT, _params)


@dataclass
class Marker:
    corners: np.ndarray  # 4x2 px: top-left, top-right, bottom-right, bottom-left
    px_per_mm: float
    tilt_deg: float
    white: float  # mean luminance of the marker's white cells
    black: float
    white_clip: float  # share of white-cell pixels that are clipped
    edge_blur_mm: float  # 10-90% edge width across the marker border


def camera_matrix(shape: tuple[int, ...]) -> np.ndarray:
    """Typical phone main camera: focal length about 0.8 of the long side. An assumption, not a calibration."""
    h, w = shape[:2]
    f = 0.8 * max(h, w)
    return np.array([[f, 0, w / 2], [0, f, h / 2], [0, 0, 1]], np.float64)


def _object_points() -> np.ndarray:
    m = MARKER_MM / 2
    return np.array([[-m, m, 0], [m, m, 0], [m, -m, 0], [-m, -m, 0]], np.float32)


def pose(corners: np.ndarray, shape: tuple[int, ...]) -> tuple[np.ndarray, np.ndarray]:
    ok, rvec, tvec = cv2.solvePnP(
        _object_points(), corners.astype(np.float32), camera_matrix(shape), None, flags=cv2.SOLVEPNP_IPPE_SQUARE
    )
    if not ok:
        raise ValueError("marker pose could not be solved")
    return cv2.Rodrigues(rvec)[0], tvec.ravel()


def _edge_blur(gray: np.ndarray, corners: np.ndarray, px_per_mm: float) -> float:
    """Median 10-90% width of the white-to-black step across the four outer edges, in mm."""
    c = corners.mean(0)
    reach = 2.4 * px_per_mm
    n = max(24, int(reach * 2 * 2))
    t = np.linspace(-reach, reach, n)
    widths = []
    for k in range(4):
        a, b = corners[k], corners[(k + 1) % 4]
        for s in np.linspace(0.15, 0.85, 8):
            p = a + (b - a) * s
            d = (b - a) / np.linalg.norm(b - a)
            nrm = np.array([-d[1], d[0]])
            if np.dot(nrm, p - c) < 0:
                nrm = -nrm
            line = p[None] + t[:, None] * nrm[None]
            v = cv2.remap(
                gray,
                line[:, 0].astype(np.float32)[None],
                line[:, 1].astype(np.float32)[None],
                cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REPLICATE,
            )[0]
            lo, hi = np.percentile(v[: n // 4], 50), np.percentile(v[-n // 4 :], 50)
            if hi - lo < 25:
                continue
            u = (v - lo) / (hi - lo)
            i10 = int(np.argmax(u > 0.1))
            i90 = i10 + int(np.argmax(u[i10:] > 0.9))
            widths.append((t[i90] - t[i10]) / px_per_mm if i90 > i10 else 4.0)
    return float(np.median(widths)) if widths else 9.0


def detect(bgr: np.ndarray) -> Marker | None:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    hits: list[np.ndarray] = []
    # soft photos are often only decodable after shrinking, so fall back to smaller copies
    for s in (1.0, 0.5, 0.25):
        g = gray if s == 1 else cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        corners, ids, _ = _detector.detectMarkers(g)
        if ids is not None:
            hits = [(c.reshape(4, 2) + 0.5) / s - 0.5 for c, i in zip(corners, ids.ravel()) if int(i) == MARKER_ID]
        if hits:
            break
    if not hits:
        return None
    q = max(hits, key=lambda c: cv2.contourArea(c.astype(np.float32))).astype(np.float64)
    px_per_mm = float(np.sqrt(cv2.contourArea(q.astype(np.float32))) / MARKER_MM)
    r, _ = pose(q, bgr.shape)
    tilt = float(np.degrees(np.arccos(min(1.0, abs(r[2, 2])))))
    n = 120
    h = cv2.getPerspectiveTransform(q.astype(np.float32), np.array([[0, 0], [n, 0], [n, n], [0, n]], np.float32))
    patch = cv2.warpPerspective(gray, h, (n, n))
    ref = cv2.aruco.generateImageMarker(DICT, MARKER_ID, n)
    inner = cv2.erode(ref, np.ones((9, 9))) > 0
    dark = cv2.erode(255 - ref, np.ones((9, 9))) > 0
    return Marker(
        q,
        px_per_mm,
        tilt,
        float(patch[inner].mean()),
        float(patch[dark].mean()),
        float((patch[inner] >= 250).mean()),
        _edge_blur(gray, q, px_per_mm),
    )
