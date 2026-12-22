"""Tissue model 3: the four tissues a nurse records, from two sources.

LUTSeg (Colombia, CC BY 4.0, split by patient) labels necrotic, slough,
granulation and epithelial tissue. DFUTissue (United States) adds slough, which
it calls fibrin, and granulation. Its callus is outside the wound, so it counts
as background. Writes artifacts/tissue_metrics.json and backend/models/tissue.onnx.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from eval_seg import ROOT, export
from eval_v3 import halve
from woundml import data as D
from woundml import more
from woundml.model import WoundUNet

CLASSES = ["background", "necrotic", "slough", "granulation", "epithelial"]
LUT = np.zeros(256, np.uint8)
LUT[[1, 2, 3, 4]] = [4, 2, 3, 1]
DFU = np.zeros(256, np.uint8)
DFU[[1, 2]] = [2, 3]
SIZE, ENCODER = 256, "pvt_v2_b0"


def load(pairs: list, table: np.ndarray):
    xs, ys = [], []
    for a, b in pairs:
        img = cv2.cvtColor(cv2.imread(str(D.DATA / a)), cv2.COLOR_BGR2RGB)
        m = cv2.imread(str(D.DATA / b), 0)
        x0, y0, x1, y1 = D.content_box(img)
        xs.append(D.letterbox(img[y0:y1, x0:x1], SIZE, cv2.INTER_AREA))
        ys.append(D.letterbox(table[m][y0:y1, x0:x1], SIZE, cv2.INTER_NEAREST))
    return np.stack(xs), np.stack(ys)


def lut_pairs(part: str) -> list:
    return [[a, b.replace("Wound_Masks", "Masks")] for a, b in more.load()["lutseg"][part]]


@torch.inference_mode()
def predict(model, x: np.ndarray) -> np.ndarray:
    model.eval()
    out = []
    for i in range(0, len(x), 8):
        b = torch.from_numpy(np.stack([D.normalise(v.astype(np.float32) / 255) for v in x[i : i + 8]]))
        p = model(b).softmax(1) + model(b.flip(3)).softmax(1).flip(3) + model(b.flip(2)).softmax(1).flip(2)
        out.append(p.argmax(1).numpy())
    return np.concatenate(out)


def scores(p: np.ndarray, t: np.ndarray) -> dict:
    out = {}
    for c in range(1, 5):
        tp, fp, fn = ((p == c) & (t == c)).sum(), ((p == c) & (t != c)).sum(), ((p != c) & (t == c)).sum()
        if tp + fn:
            out[CLASSES[c]] = {
                "dice": round(float(2 * tp / (2 * tp + fp + fn)), 4),
                "iou": round(float(tp / (tp + fp + fn)), 4),
                "images_with_class": int((t == c).any((1, 2)).sum()),
            }
    out["mean_dice"] = round(float(np.mean([v["dice"] for v in out.values()])), 4)
    # what the nurse sees: the share of the wound that is each tissue, judged inside the expert's outline
    gap = []
    for a, b in zip(p, t):
        w = (b > 0) & (a > 0)
        if w.sum() > 50:
            gap.append([abs((a[w] == c).mean() - (b[w] == c).mean()) for c in range(1, 5)])
    out["share_error_points"] = {CLASSES[c + 1]: round(100 * float(v), 1) for c, v in enumerate(np.mean(gap, 0))}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=45)
    a = ap.parse_args()
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    s = D.load_splits()["tissue"]
    lx, ly = load(lut_pairs("train"), LUT)
    dx, dy = load(s["train"], DFU)
    X, Y = np.concatenate([lx, dx]), np.concatenate([ly, dy])
    dev = {"lutseg": load(lut_pairs("dev"), LUT), "dfutissue": load(s["dev"], DFU)}
    model = WoundUNet(5, "download", ENCODER).to(memory_format=torch.channels_last)
    ema = copy.deepcopy(model)
    freq = np.bincount(Y.ravel(), minlength=5) / Y.size
    w = torch.tensor((1 / np.sqrt(freq)) / (1 / np.sqrt(freq)).mean(), dtype=torch.float32)
    # photos with rarer tissue are drawn more often
    weight = np.array([1 + 2 * (y == 1).any() + (y == 4).any() for y in Y], float)
    weight /= weight.sum()
    opt = torch.optim.AdamW(
        [
            {"params": model.enc.parameters(), "lr": 1.5e-4},
            {"params": [*model.ups.parameters(), *model.head.parameters()], "lr": 1e-3},
        ],
        weight_decay=0.02,
    )
    per = len(X) // 8
    steps, step, best = a.epochs * per, 0, -1.0
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda t: min(1, (t + 1) / 40) * 0.5 * (1 + math.cos(math.pi * min(1, t / steps))))
    for ep in range(a.epochs):
        model.train()
        for _ in range(per):
            aug = [D.augment(X[k], Y[k], rng) for k in rng.choice(len(X), 8, p=weight)]
            x = torch.from_numpy(np.stack([D.normalise(im) for im, _ in aug])).to(memory_format=torch.channels_last)
            y = torch.from_numpy(np.stack([m for _, m in aug]).astype(np.int64))
            with torch.autocast("cpu", dtype=torch.bfloat16):
                out = model(x)
            out = out.float()
            p, t = out.softmax(1), F.one_hot(y, 5).permute(0, 3, 1, 2).float()
            dl = 1 - ((2 * (p * t).sum((0, 2, 3)) + 1) / (p.sum((0, 2, 3)) + t.sum((0, 2, 3)) + 1))[1:].mean()
            loss = F.cross_entropy(out, y, weight=w) + dl
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            step += 1
            k = min(0.99, (1 + step) / (10 + step))
            with torch.no_grad():
                for q, r in zip(ema.state_dict().values(), model.state_dict().values()):
                    q.lerp_(r, 1 - k) if q.dtype.is_floating_point else q.copy_(r)
        if ep % 5 == 4 or ep == a.epochs - 1:
            d = {k: scores(predict(ema, v[0]), v[1])["mean_dice"] for k, v in dev.items()}
            print(ep + 1, round(loss.item(), 3), d, flush=True)
            if np.mean(list(d.values())) > best:
                best = np.mean(list(d.values()))
                torch.save(ema.state_dict(), D.OUT / "tissue_v3.pt")
    ema.load_state_dict(torch.load(D.OUT / "tissue_v3.pt"))
    test = {"lutseg": load(lut_pairs("test"), LUT), "dfutissue": load(s["test"], DFU)}
    res = {
        "sources": "LUTSeg (CC BY 4.0) and DFUTissue",
        "encoder": ENCODER,
        "n": {"train": len(X), "dev": {k: len(v[0]) for k, v in dev.items()}, "test": {k: len(v[0]) for k, v in test.items()}},
        "dev": {k: scores(predict(ema, v[0]), v[1]) for k, v in dev.items()},
        "test": {k: scores(predict(ema, v[0]), v[1]) for k, v in test.items()},
    }
    (D.OUT / "tissue_metrics.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    onnx: Path = ROOT / "backend/models/tissue.onnx"
    export(D.OUT / "tissue_v3.pt", onnx, 5, SIZE, ENCODER)
    halve(onnx)


if __name__ == "__main__":
    main()
