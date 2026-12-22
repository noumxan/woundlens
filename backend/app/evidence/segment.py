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
TISSUE = ["background", "fibrin", "granulation", "callus"]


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
    return np.stack([p[0], p[1][:, ::-1], p[2][::-1], p[3][::-1, ::-1]])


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


def tissue(rgb: np.ndarray, mask: np.ndarray) -> dict | None:
    """Rough share of fibrin and granulation inside the boundary."""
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
    p = (p[0] + p[1][:, :, ::-1] + p[2][:, ::-1] + p[3][:, ::-1, ::-1])[1:3, y0 : y0 + nh, x0 : x0 + nw]
    inside = cv2.resize(cm, (nw, nh), interpolation=cv2.INTER_NEAREST) > 0
    if not inside.any():
        return None
    win = p.argmax(0)[inside]
    return {"fibrin": round(float((win == 0).mean()), 3), "granulation": round(float((win == 1).mean()), 3)}


def area_range(area: float, source: str) -> dict:
    """Range that held the expert area in 90% of dev cases (split conformal). Only for outlines taken straight from the model."""
    r = config().get("area_ratio_90")
    return {"area_low": round(area * r[0], 2), "area_high": round(area * r[1], 2)} if r and source == "model" else {}
