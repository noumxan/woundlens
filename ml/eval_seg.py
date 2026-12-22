"""Tests the boundary model, chooses its settings on dev only, and exports it for the app.

Writes artifacts/seg_metrics.json, backend/models/seg.onnx and backend/models/config.json.
Scores are computed on the full original image, not on the resized network input.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import torch
from sklearn.metrics import roc_auc_score
from woundml import data as D
from woundml.metrics import bootstrap_ci, dice, summary
from woundml.model import WoundUNet

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
# The app's own pre- and post-processing, so what is tested is what ships
from app.evidence import segment as S  # noqa: E402

GOOD = 0.7  # an outline below this Dice counts as wrong


def export(ckpt: Path, out: Path, classes: int, size: int, encoder: str = "mobilenetv2_100") -> None:
    model = WoundUNet(classes, encoder=encoder)
    model.load_state_dict(torch.load(ckpt, map_location="cpu"))
    model.eval()
    x = torch.randn(4, 3, size, size)
    out.parent.mkdir(exist_ok=True)
    torch.onnx.export(
        model,
        (x,),
        str(out),
        input_names=["image"],
        output_names=["logits"],
        dynamo=True,
        external_data=False,
        verbose=False,
    )
    gap = np.abs(ort.InferenceSession(str(out)).run(None, {"image": x.numpy()})[0] - model(x).detach().numpy()).max()
    if gap > 1e-2:
        raise RuntimeError(f"ONNX output differs from PyTorch by {gap}")
    print(f"{out.name}: {out.stat().st_size / 1e6:.1f} MB, max difference from PyTorch {gap:.1e}")


def run(pairs: list, sess) -> list[dict]:
    """Four flipped views per photo, mapped back to the original pixels."""
    out = []
    for a, b in pairs:
        bgr = cv2.imread(str(D.DATA / a))
        mask = D.read_mask(D.DATA / b)
        if mask.shape != bgr.shape[:2]:
            mask = cv2.resize(mask, bgr.shape[1::-1], interpolation=cv2.INTER_NEAREST)
        x0, y0, x1, y1 = D.content_box(bgr)
        rgb = cv2.cvtColor(bgr[y0:y1, x0:x1], cv2.COLOR_BGR2RGB)
        box, _, bx, by, nw, nh = S._box(rgb, D.SIZE)
        lg = sess.run(None, {"image": S.flips(S._prep(box))})[0][:, 0]
        views = S.unflip(1 / (1 + np.exp(-lg)))
        full = np.zeros((2, *mask.shape), np.float32)  # single view, averaged views
        for k, p in enumerate((views[0], views.mean(0))):
            full[k, y0:y1, x0:x1] = cv2.resize(
                p[by : by + nh, bx : bx + nw], (x1 - x0, y1 - y0), interpolation=cv2.INTER_LINEAR
            )
        out.append({"prob": full, "views": views, "mask": mask > 127, "bgr": bgr})
    return out


def scored(rows: list[dict], thr: float, k: int = 1) -> dict:
    return (
        summary(np.stack([r["prob"][k] > thr for r in rows]), np.stack([r["mask"] for r in rows]))
        if len({r["mask"].shape for r in rows}) == 1
        else _mixed(rows, thr, k)
    )


def _mixed(rows, thr, k):
    size = max(r["mask"].shape for r in rows)
    pad = lambda m: np.pad(m, ((0, size[0] - m.shape[0]), (0, size[1] - m.shape[1])))  # noqa: E731
    return summary(np.stack([pad(r["prob"][k] > thr) for r in rows]), np.stack([pad(r["mask"]) for r in rows]))


def ita(row: dict) -> float | None:
    """Individual typology angle of the skin in a ring around the wound. Lighting is not controlled, so this is a rough guide."""
    m = row["mask"].astype(np.uint8)
    if not m.any():
        return None
    r = max(9, int(0.35 * np.sqrt(m.sum())))
    ring = (
        (cv2.dilate(m, np.ones((2 * r + 1,) * 2)) > 0)
        & (cv2.dilate(m, np.ones((r | 1,) * 2)) == 0)
        & (row["bgr"].max(2) > 30)
    )
    if ring.sum() < 80:
        return None
    lab = cv2.cvtColor(row["bgr"].astype(np.float32) / 255, cv2.COLOR_BGR2LAB)[ring]
    return float(np.degrees(np.arctan2(np.median(lab[:, 0]) - 50, np.median(lab[:, 2]))))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="seg")
    ap.add_argument("--encoder", default="mobilenetv2_100")
    a = ap.parse_args()
    onnx = ROOT / "backend/models/seg.onnx"
    export(D.OUT / f"{a.name}.pt", onnx, 1, D.SIZE, a.encoder)
    sess = ort.InferenceSession(str(onnx))
    s = D.load_splits()
    dev, test, ext = (run(s[k], sess) for k in ("dev", "test", "external"))

    grid = np.arange(0.3, 0.71, 0.05)
    thr = float(max(grid, key=lambda t: np.mean([dice(r["prob"][1] > t, r["mask"]) for r in dev])))

    # self-check: does disagreement between flipped views predict a bad outline?
    def check(rows):
        return np.array([S.agreement(r["views"], thr) for r in rows]), np.array(
            [dice(r["prob"][1] > thr, r["mask"]) for r in rows]
        )

    ad, dd = check(dev)
    at, dt = check(test)
    ae, de = check(ext)
    cuts = np.unique(np.round(ad, 3))
    cut = float(
        max(
            cuts,
            key=lambda c: (
                ((ad >= c) & (dd >= GOOD)).sum() / max(1, (dd >= GOOD).sum())
                + ((ad < c) & (dd < GOOD)).sum() / max(1, (dd < GOOD).sum())
            ),
        )
    )

    # split conformal range for area, from dev outlines the self-check accepts
    def ratios(rows, agree):
        return np.array(
            [
                r["mask"].sum() / (r["prob"][1] > thr).sum()
                for r, g in zip(rows, agree)
                if g >= cut and r["mask"].any() and (r["prob"][1] > thr).any()
            ]
        )

    rd, rt, re_ = ratios(dev, ad), ratios(test, at), ratios(ext, ae)
    n = len(rd)
    lo, hi = np.quantile(rd, max(0, np.floor(0.05 * (n + 1)) / n)), np.quantile(rd, min(1, np.ceil(0.95 * (n + 1)) / n))
    cover = lambda r: round(float(((r >= lo) & (r <= hi)).mean()), 3)  # noqa: E731

    # simplest possible baseline: redness, threshold tuned on dev
    red = lambda r: cv2.GaussianBlur(cv2.cvtColor(r["bgr"], cv2.COLOR_BGR2LAB)[:, :, 1], (0, 0), 3)  # noqa: E731
    bt = max(range(136, 180, 2), key=lambda t: np.mean([dice(red(r) > t, r["mask"]) for r in dev]))
    base = summary(np.stack([red(r) > bt for r in test]), np.stack([r["mask"] for r in test]))

    tones: dict[str, list[float]] = {
        "Lighter (ITA over 28)": [],
        "Medium (ITA 10 to 28)": [],
        "Darker (ITA under 10)": [],
    }
    for r, v in zip(test, dt):
        t = ita(r)
        if t is not None:
            tones[list(tones)[0 if t > 28 else 1 if t >= 10 else 2]].append(float(v))

    ok = at >= cut
    res = {
        "encoder": a.encoder,
        "input_size": D.SIZE,
        "threshold": round(thr, 2),
        "audit": s["audit"],
        "n": {k: len(s[k]) for k in ("train", "dev", "test", "external")},
        "baseline": base,
        "single_view": scored(test, thr, 0),
        "test": scored(test, thr),
        "external": scored(ext, thr),
        "self_check": {
            "bad_outline_is_dice_below": GOOD,
            "auroc": round(float(roc_auc_score(dt < GOOD, -at)), 4),
            "auroc_external": round(float(roc_auc_score(de < GOOD, -ae)), 4),
            "agreement_min": round(cut, 3),
            "accepted_share": round(float(ok.mean()), 3),
            "dice_when_accepted": round(float(dt[ok].mean()), 4),
            "dice_when_rejected": round(float(dt[~ok].mean()), 4) if (~ok).any() else None,
        },
        "area_range": {
            "target_coverage": 0.9,
            "ratio_low": round(float(lo), 3),
            "ratio_high": round(float(hi), 3),
            "dev_n": n,
            "test_coverage": cover(rt),
            "test_n": len(rt),
            "external_coverage": cover(re_),
            "external_n": len(re_),
        },
        "by_skin_tone": {
            k: {"n": len(v), "dice_mean": round(float(np.mean(v)), 4), "dice_ci95": bootstrap_ci(v)}
            for k, v in tones.items()
            if v
        },
    }
    (D.OUT / "seg_metrics.json").write_text(json.dumps(res, indent=1))
    cfg = {
        "size": D.SIZE,
        "threshold": round(thr, 2),
        "agreement_min": round(cut, 3),
        "area_ratio_90": [round(float(lo), 3), round(float(hi), 3)],
        "tissue_size": 256,
    }
    (ROOT / "backend/models/config.json").write_text(json.dumps(cfg, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
