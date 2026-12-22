"""Area in cm² from a traced boundary and the marker.

Three methods are kept so they can be benchmarked against each other:
  scale       pixels divided by the marker's px/mm. Ignores tilt.
  homography  rectifies with the marker's four corners. Exact in theory, but noisy far from a small marker.
  pose        rectifies with the marker's 3D pose and an assumed phone focal length.
"""

from __future__ import annotations

import cv2
import numpy as np

from .marker import MARKER_MM, camera_matrix, pose

DEFAULT_METHOD = "pose"


def polygon_area(p: np.ndarray) -> float:
    x, y = p[:, 0], p[:, 1]
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2)


def _cross(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def self_intersects(p: np.ndarray) -> bool:
    n = len(p)
    for i in range(n):
        a, b = p[i], p[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = p[j], p[(j + 1) % n]
            if _cross(a, b, c) * _cross(a, b, d) < 0 and _cross(c, d, a) * _cross(c, d, b) < 0:
                return True
    return False


def validate(polygon: list, shape: tuple[int, int]) -> np.ndarray:
    p = np.asarray(polygon, float)
    if p.ndim != 2 or p.shape[1] != 2 or not 3 <= len(p) <= 400 or not np.isfinite(p).all():
        raise ValueError("Boundary needs 3 to 400 points.")
    h, w = shape
    if (p < -1).any() or (p[:, 0] > w + 1).any() or (p[:, 1] > h + 1).any():
        raise ValueError("Boundary goes outside the photo.")
    if self_intersects(p):
        raise ValueError("Boundary crosses itself.")
    if polygon_area(p) < 9:
        raise ValueError("Boundary is too small to measure.")
    return p


def to_mm(p: np.ndarray, corners: np.ndarray, shape: tuple[int, ...], method: str = DEFAULT_METHOD) -> np.ndarray:
    corners = np.asarray(corners, float)
    if method == "scale":
        return p / (np.sqrt(polygon_area(corners)) / MARKER_MM)
    if method == "homography":
        s = MARKER_MM
        h = cv2.getPerspectiveTransform(
            corners.astype(np.float32), np.array([[0, 0], [s, 0], [s, s], [0, s]], np.float32)
        )
        return cv2.perspectiveTransform(p.reshape(-1, 1, 2), h).reshape(-1, 2)
    if method == "pose":
        r, t = pose(corners, shape)
        rays = np.c_[p, np.ones(len(p))] @ np.linalg.inv(camera_matrix(shape)).T
        n = r[:, 2]
        hit = rays * (n @ t / (rays @ n))[:, None]
        return ((hit - t) @ r)[:, :2]
    raise ValueError(f"unknown method {method}")


def area_cm2(p: np.ndarray, corners: np.ndarray, shape: tuple[int, ...], method: str = DEFAULT_METHOD) -> float:
    return polygon_area(to_mm(np.asarray(p, float), corners, shape, method)) / 100
