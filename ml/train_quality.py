"""Quality gate on real wound photos: hand-set thresholds vs learned classifiers.

Every FUSeg photo is used once untouched, once with a mild change that should
still pass, and with several faults that should fail. Splits follow
splits.json, so no photo appears on both sides.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from woundml import data as D

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.evidence.features import FEATURE_NAMES, quality_features  # noqa: E402


def motion(img, k, ang):
    ker = np.zeros((k, k), np.float32)
    ker[k // 2] = 1
    ker = cv2.warpAffine(ker, cv2.getRotationMatrix2D((k / 2 - 0.5, k / 2 - 0.5), ang, 1), (k, k))
    return cv2.filter2D(img, -1, ker / ker.sum())


def expose(img, gain):
    lin = (img.astype(np.float32) / 255) ** 2.2 * gain
    return (np.clip(lin, 0, 1) ** (1 / 2.2) * 255).astype(np.uint8)


def variants(img, rng):
    s = max(img.shape[:2]) / 512
    yield "original", 1, img
    yield "mild", 1, expose(cv2.GaussianBlur(img, (0, 0), 0.5 * s), rng.uniform(0.75, 1.3))
    yield "blur", 0, cv2.GaussianBlur(img, (0, 0), rng.uniform(1.8, 4.0) * s)
    yield "motion", 0, motion(img, int(rng.integers(9, 19) * s) | 1, rng.uniform(0, 180))
    yield "overexposed", 0, expose(img, rng.uniform(3.0, 6.0))
    yield "underexposed", 0, expose(img, rng.uniform(0.03, 0.12))


def table(pairs, seed):
    rng = np.random.default_rng(seed)
    X, y, k = [], [], []
    for a, _ in pairs:
        img = cv2.imread(str(D.DATA / a))
        x0, y0, x1, y1 = D.content_box(img)
        for name, ok, v in variants(img[y0:y1, x0:x1], rng):
            # phone JPEG re-encoding after the fault, as in a real upload
            v = cv2.imdecode(cv2.imencode(".jpg", v, [cv2.IMWRITE_JPEG_QUALITY, int(rng.integers(75, 95))])[1], 1)
            X.append([quality_features(v)[f] for f in FEATURE_NAMES])
            y.append(ok)
            k.append(name)
    return np.array(X), np.array(y), np.array(k)


def report(y, k, p, score):
    return {
        "balanced_accuracy": round(balanced_accuracy_score(y, p), 4),
        "auroc": None if score is None else round(roc_auc_score(y, score), 4),
        "correct_by_condition": {c: round(float((p == y)[k == c].mean()), 3) for c in dict.fromkeys(k)},
    }


def main():
    s = D.load_splits()
    Xt, yt, _ = table(s["train"], 1)
    Xd, yd, _ = table(s["dev"], 2)
    Xe, ye, ke = table(s["test"], 3)
    i = {f: n for n, f in enumerate(FEATURE_NAMES)}
    # classical gate: three thresholds, grid-searched on train+dev only
    Xa, ya = np.vstack([Xt, Xd]), np.r_[yt, yd]
    best = (-1.0, None)
    for f in np.quantile(Xa[:, i["log_laplacian"]], np.linspace(0.02, 0.7, 35)):
        for hi in np.quantile(Xa[:, i["bright_clip"]], np.linspace(0.6, 0.98, 14)):
            for lo in np.quantile(Xa[:, i["p90_luma"]], np.linspace(0.02, 0.4, 14)):
                p = (Xa[:, i["log_laplacian"]] > f) & (Xa[:, i["bright_clip"]] < hi) & (Xa[:, i["p90_luma"]] > lo)
                b = balanced_accuracy_score(ya, p)
                if b > best[0]:
                    best = (b, (f, hi, lo))
    f, hi, lo = best[1]
    res = {
        "n_photos": {"train": len(s["train"]), "dev": len(s["dev"]), "test": len(s["test"])},
        "variants_per_photo": 6,
        "thresholds": {
            "log_laplacian_min": round(float(f), 4),
            "bright_clip_max": round(float(hi), 5),
            "p90_luma_min": round(float(lo), 2),
        },
    }
    p = ((Xe[:, i["log_laplacian"]] > f) & (Xe[:, i["bright_clip"]] < hi) & (Xe[:, i["p90_luma"]] > lo)).astype(int)
    res["classical_thresholds"] = report(ye, ke, p, None)
    models = {
        "logistic_regression": make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced")
        ),
        "gradient_boosting": HistGradientBoostingClassifier(
            max_iter=250, learning_rate=0.06, class_weight="balanced", random_state=0
        ),
    }
    for n, m in models.items():
        m.fit(Xt, yt)
        res[n] = report(ye, ke, m.predict(Xe), m.predict_proba(Xe)[:, 1])
        res[n]["dev_balanced_accuracy"] = round(balanced_accuracy_score(yd, m.predict(Xd)), 4)
    joblib.dump(models["gradient_boosting"], D.OUT / "quality_gbm.joblib")
    (D.OUT / "quality_metrics.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
