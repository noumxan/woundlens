"""Runs the trained ONNX models. Every suggestion comes with a self-check score.

Self-check: the boundary model sees the photo and three flipped copies. If the
four answers disagree, the suggestion is unlikely to be right. The cut-off is
chosen on dev images and tested on held-out ones (see ml/eval_seg.py).
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

MODELS = Path(__file__).resolve().parents[2] / "models"
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)
TISSUE = ["background", "necrotic", "slough", "granulation", "epithelial"]


@lru_cache
def _session(name: str):
    import onnxruntime as ort

    path = MODELS / f"{name}.onnx"
    return ort.InferenceSession(str(path), providers=["CPUExecutionProvider"]) if path.exists() else None


@lru_cache
def config() -> dict:
    p = MODELS / "config.json"
    return (
        json.loads(p.read_text())
        if p.exists()
        else {"size": 320, "threshold": 0.5, "agreement_min": 0.8, "tissue_size": 256}
    )


def available(name: str = "seg") -> bool:
    return _session(name) is not None


def _box(img: np.ndarray, size: int) -> tuple[np.ndarray, float, int, int, int, int]:
    h, w = img.shape[:2]
    s = size / max(h, w)
    nh, nw = max(1, round(h * s)), max(1, round(w * s))
    y, x = (size - nh) // 2, (size - nw) // 2
    out = np.zeros((size, size, 3), np.uint8)
    out[y : y + nh, x : x + nw] = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA)
    return out, s, x, y, nw, nh


def _prep(rgb: np.ndarray) -> np.ndarray:
    return ((rgb.astype(np.float32) / 255 - MEAN) / STD).transpose(2, 0, 1)


def _dice(a: np.ndarray, b: np.ndarray) -> float:
    s = a.sum() + b.sum()
    return 1.0 if s == 0 else float(2 * (a & b).sum() / s)


def flips(x: np.ndarray) -> np.ndarray:
    """CHW to a batch of 4: identity, horizontal, vertical, both."""
    return np.stack([x, x[:, :, ::-1], x[:, ::-1], x[:, ::-1, ::-1]]).astype(np.float32)


def unflip(p: np.ndarray) -> np.ndarray:
    turn = (lambda x: x, lambda x: x[:, ::-1], lambda x: x[::-1], lambda x: x[::-1, ::-1])
    return np.stack([f(x) for f, x in zip(turn, p)])


def agreement(probs: np.ndarray, thr: float) -> float:
    """Mean Dice between each view and the averaged mask."""
    mean = probs.mean(0) > thr
    return float(np.mean([_dice(p > thr, mean) for p in probs]))


def suggest(bgr: np.ndarray, hide: np.ndarray | None = None, usable: bool = True) -> dict | None:
    """Boundary suggestion in photo pixels, or None if no model is installed. `hide` masks out the marker card.

    A photo that failed the quality gate (`usable` false) never gets a trusted suggestion.
    """
    sess = _session("seg")
    if sess is None:
        return None
    cfg = config()
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    box, s, x0, y0, nw, nh = _box(rgb, cfg["size"])
    logits = sess.run(None, {"image": flips(_prep(box))})[0][:, 0]
    probs = unflip(1 / (1 + np.exp(-logits)))
    agree = agreement(probs, cfg["threshold"])
    prob = cv2.resize(probs.mean(0)[y0 : y0 + nh, x0 : x0 + nw], bgr.shape[1::-1], interpolation=cv2.INTER_LINEAR)
    if hide is not None:
        c = hide.mean(0)
        cv2.fillConvexPoly(prob, np.round((hide - c) * 1.5 + c).astype(np.int32), 0.0)
    mask = (prob > cfg["threshold"]).astype(np.uint8)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    contours = [c for c in contours if cv2.contourArea(c) > 0.0002 * mask.size]
    if not contours:
        return {"polygon": None, "agreement": round(agree, 3), "trusted": False, "tissue": None, "regions": 0}
    best = max(contours, key=cv2.contourArea)
    eps = 0.0025 * cv2.arcLength(best, True)
    poly = cv2.approxPolyDP(best, eps, True).reshape(-1, 2)
    only = np.zeros_like(mask)
    cv2.drawContours(only, [best], -1, 1, -1)
    return {
        "polygon": poly.astype(float).tolist(),
        "agreement": round(agree, 3),
        "trusted": usable and agree >= cfg["agreement_min"],
        "tissue": tissue(rgb, only),
        "regions": len(contours),
    }


# Two squares around a tap, as shares of the photo's long side: the whole scene, and a closer look. Each is seen as it
# is and mirrored. Averaging them beat picking the best of six on development photos, and needs one pass of the model.
WINDOWS = (1.0, 0.5)


def _window(rgb: np.ndarray, x: float, y: float, side: int) -> tuple[np.ndarray, int, int]:
    """A square centred on the tap, black where it leaves the photo, as in training."""
    h, w = rgb.shape[:2]
    x0, y0 = round(x - side / 2), round(y - side / 2)
    out = np.zeros((side, side, 3), np.uint8)
    a, b, c, d = max(0, y0), min(h, y0 + side), max(0, x0), min(w, x0 + side)
    out[a - y0 : b - y0, c - x0 : d - x0] = rgb[a:b, c:d]
    return out, x0, y0


def outline_at(bgr: np.ndarray, x: float, y: float, hide: np.ndarray | None = None, usable: bool = True) -> dict | None:
    """Finds the wound under a tap from two zoom levels."""
    sess = _session("seg")
    if sess is None:
        return None
    cfg = config()
    size, thr = cfg["size"], cfg["threshold"]
    nothing = {"polygon": None, "agreement": 0.0, "trusted": False, "tissue": None, "regions": 0}
    around = None
    if hide is not None:
        c = hide.mean(0)
        around = np.round((hide - c) * 1.5 + c).astype(np.int32)
        if cv2.pointPolygonTest(around.astype(np.float32), (float(x), float(y)), False) >= 0:
            return nothing
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    h, w = bgr.shape[:2]
    z = min(1.0, 1200 / max(h, w))  # combine the views on a smaller canvas
    cw, ch = round(w * z), round(h * z)
    crops, inputs = [], []
    for share in WINDOWS:
        side = max(32, round(share * max(h, w)))
        crop, x0, y0 = _window(rgb, x, y, side)
        small = cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA if side > size else cv2.INTER_LINEAR)
        crops.append((side, x0, y0))
        inputs.append(flips(_prep(small))[:2])
    logits = sess.run(None, {"image": np.concatenate(inputs)})[0][:, 0]
    maps = []
    for i, (side, x0, y0) in enumerate(crops):
        k = side / size * z
        move = np.float32([[k, 0, x0 * z + (k - 1) / 2], [0, k, y0 * z + (k - 1) / 2]])
        for p in unflip(1 / (1 + np.exp(-logits[2 * i : 2 * i + 2]))):
            maps.append(cv2.warpAffine(p.astype(np.float32), move, (cw, ch), borderValue=-1.0))
    maps = np.stack(maps)
    seen = maps >= 0  # the close look does not reach the edges of the photo
    prob = (maps * seen).sum(0) / np.maximum(1, seen.sum(0))
    if around is not None:
        cv2.fillConvexPoly(prob, np.round(around * z).astype(np.int32), 0.0)
    _, labels = cv2.connectedComponents((prob > thr).astype(np.uint8))
    r = max(3, round(0.012 * max(cw, ch)))  # a tap just outside the edge still counts
    tx, ty = int(np.clip(x * z, 0, cw - 1)), int(np.clip(y * z, 0, ch - 1))
    near = labels[max(0, ty - r) : ty + r + 1, max(0, tx - r) : tx + r + 1]
    near = near[near > 0]
    if not near.size:
        return nothing
    one = labels == np.bincount(near).argmax()
    if one.sum() < 0.0002 * one.size:
        return nothing
    reach = cv2.dilate(one.astype(np.uint8), np.ones((15, 15), np.uint8)) > 0
    agree = float(np.mean([_dice((m > thr) & reach, one & s) for m, s in zip(maps, seen)]))
    contours, _ = cv2.findContours(one.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    c = max(contours, key=cv2.contourArea)
    poly = cv2.approxPolyDP(c, 0.005 * cv2.arcLength(c, True), True).reshape(-1, 2) / z
    if len(poly) < 3:
        return nothing
    only = np.zeros((h, w), np.uint8)
    cv2.fillPoly(only, [np.round(poly).astype(np.int32)], 1)
    return {
        "polygon": np.round(poly, 1).tolist(),
        "agreement": round(agree, 3),
        "trusted": usable and agree >= cfg.get("tap_agreement_min", cfg["agreement_min"]),
        "tissue": tissue(rgb, only),
        "regions": 1,
    }


def tissue(rgb: np.ndarray, mask: np.ndarray) -> dict | None:
    """Rough share of each tissue inside the boundary."""
    sess = _session("tissue")
    if sess is None or not mask.any():
        return None
    ys, xs = np.where(mask)
    m = int(0.35 * max(np.ptp(xs), np.ptp(ys))) + 8
    a, b, c, d = max(0, ys.min() - m), ys.max() + m, max(0, xs.min() - m), xs.max() + m
    crop, cm = rgb[a:b, c:d], mask[a:b, c:d]
    box, _, x0, y0, nw, nh = _box(crop, config()["tissue_size"])
    logits = sess.run(None, {"image": flips(_prep(box))})[0]
    p = np.exp(logits - logits.max(1, keepdims=True))
    p /= p.sum(1, keepdims=True)
    p = (p[0] + p[1][:, :, ::-1] + p[2][:, ::-1] + p[3][:, ::-1, ::-1])[1:5, y0 : y0 + nh, x0 : x0 + nw]
    inside = cv2.resize(cm, (nw, nh), interpolation=cv2.INTER_NEAREST) > 0
    if not inside.any():
        return None
    win = p.argmax(0)[inside]
    return {k: round(float((win == i).mean()), 3) for i, k in enumerate(TISSUE[1:])}


def area_range(area: float, source: str) -> dict:
    """Range that held the expert area in 90% of dev cases (split conformal). Only for outlines taken straight from the model."""
    r = config().get("area_ratio_90")
    return {"area_low": round(area * r[0], 2), "area_high": round(area * r[1], 2)} if r and source == "model" else {}
