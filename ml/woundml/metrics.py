from __future__ import annotations

import numpy as np


def dice(p: np.ndarray, t: np.ndarray) -> float:
    """Dice of two boolean masks. Both empty counts as a perfect match."""
    s = int(p.sum()) + int(t.sum())
    return 1.0 if s == 0 else 2.0 * float((p & t).sum()) / s


def iou(p: np.ndarray, t: np.ndarray) -> float:
    u = int((p | t).sum())
    return 1.0 if u == 0 else float((p & t).sum()) / u


def bootstrap_ci(x, n: int = 2000, seed: int = 0) -> tuple[float, float]:
    x = np.asarray(x, float)
    means = x[np.random.default_rng(seed).integers(0, len(x), (n, len(x)))].mean(1)
    return tuple(round(float(v), 4) for v in np.percentile(means, [2.5, 97.5]))


def summary(p: np.ndarray, t: np.ndarray) -> dict:
    d = [dice(a, b) for a, b in zip(p, t)]
    tp, fp, fn = int((p & t).sum()), int((p & ~t).sum()), int((~p & t).sum())
    return {
        "n": len(d),
        "dice_mean": round(float(np.mean(d)), 4),
        "dice_ci95": bootstrap_ci(d),
        "dice_median": round(float(np.median(d)), 4),
        "iou_mean": round(float(np.mean([iou(a, b) for a, b in zip(p, t)])), 4),
        "dice_pixel_pooled": round(2 * tp / max(1, 2 * tp + fp + fn), 4),
        "precision": round(tp / max(1, tp + fp), 4),
        "recall": round(tp / max(1, tp + fn), 4),
    }
