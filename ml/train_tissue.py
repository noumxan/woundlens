"""Fine-tune the boundary model into a 4-class tissue model (background, fibrin, granulation, callus)."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from woundml import data as D
from woundml.model import WoundUNet

CLASSES = ["background", "fibrin", "granulation", "callus"]
SIZE = 256


def load(pairs: list, size: int = SIZE):
    xs, ys = [], []
    for a, b in pairs:
        img = cv2.cvtColor(cv2.imread(str(D.DATA / a)), cv2.COLOR_BGR2RGB)
        m = cv2.imread(str(D.DATA / b), 0)
        x0, y0, x1, y1 = D.content_box(img)
        xs.append(D.letterbox(img[y0:y1, x0:x1], size, cv2.INTER_AREA))
        ys.append(D.letterbox(m[y0:y1, x0:x1], size, cv2.INTER_NEAREST))
    return np.stack(xs), np.stack(ys)


@torch.inference_mode()
def predict(model, x: np.ndarray) -> np.ndarray:
    """Average over horizontal and vertical flips."""
    model.eval()
    b = torch.from_numpy(np.stack([D.normalise(v.astype(np.float32) / 255) for v in x]))
    p = model(b).softmax(1) + model(b.flip(3)).softmax(1).flip(3) + model(b.flip(2)).softmax(1).flip(2)
    return p.argmax(1).numpy()


def scores(p: np.ndarray, t: np.ndarray) -> dict:
    out = {}
    for c in range(1, 4):
        tp, fp, fn = ((p == c) & (t == c)).sum(), ((p == c) & (t != c)).sum(), ((p != c) & (t == c)).sum()
        out[CLASSES[c]] = {
            "dice": round(float(2 * tp / max(1, 2 * tp + fp + fn)), 4),
            "iou": round(float(tp / max(1, tp + fp + fn)), 4),
            "images_with_class": int((t == c).any((1, 2)).sum()),
        }
    out["mean_dice"] = round(float(np.mean([out[c]["dice"] for c in CLASSES[1:]])), 4)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--init", default=str(D.OUT / "seg.pt"))
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--batch", type=int, default=8)
    a = ap.parse_args()
    torch.manual_seed(0)
    rng = np.random.default_rng(0)
    s = D.load_splits()["tissue"]
    (xtr, ytr), (xdv, ydv), (xte, yte) = (load(s[k]) for k in ("train", "dev", "test"))
    model = WoundUNet(4)
    if Path(a.init).exists():
        sd = {k: v for k, v in torch.load(a.init, map_location="cpu").items() if not k.startswith("head")}
        model.load_state_dict(sd, strict=False)
    model = model.to(memory_format=torch.channels_last)
    freq = np.bincount(ytr.ravel(), minlength=4) / ytr.size
    w = torch.tensor((1 / np.sqrt(freq)) / (1 / np.sqrt(freq)).mean(), dtype=torch.float32)
    opt = torch.optim.AdamW(
        [
            {"params": model.enc.parameters(), "lr": 2e-4},
            {"params": [*model.ups.parameters(), *model.head.parameters()], "lr": 1.5e-3},
        ],
        weight_decay=1e-3,
    )
    steps = a.epochs * (len(xtr) // a.batch)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda t: 0.5 * (1 + math.cos(math.pi * min(1, t / steps))))
    best = -1.0
    for ep in range(a.epochs):
        model.train()
        order = rng.permutation(len(xtr))[: len(xtr) // a.batch * a.batch]
        for i in range(0, len(order), a.batch):
            aug = [D.augment(xtr[k], ytr[k], rng) for k in order[i : i + a.batch]]
            x = torch.from_numpy(np.stack([D.normalise(im) for im, _ in aug])).to(memory_format=torch.channels_last)
            y = torch.from_numpy(np.stack([m for _, m in aug]).astype(np.int64))
            with torch.autocast("cpu", dtype=torch.bfloat16):
                out = model(x)
            out = out.float()
            p, t = out.softmax(1), F.one_hot(y, 4).permute(0, 3, 1, 2).float()
            dl = 1 - ((2 * (p * t).sum((0, 2, 3)) + 1) / (p.sum((0, 2, 3)) + t.sum((0, 2, 3)) + 1))[1:].mean()
            loss = F.cross_entropy(out, y, weight=w) + dl
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            sched.step()
        if ep % 3 == 2 or ep == a.epochs - 1:
            d = scores(predict(model, xdv), ydv)
            print(ep + 1, round(loss.item(), 3), d["mean_dice"], flush=True)
            if d["mean_dice"] > best:
                best = d["mean_dice"]
                torch.save(model.state_dict(), D.OUT / "tissue.pt")
    model.load_state_dict(torch.load(D.OUT / "tissue.pt"))
    res = {
        "dataset": "DFUTissue (labelled part)",
        "n": {"train": len(xtr), "dev": len(xdv), "test": len(xte)},
        "dev": scores(predict(model, xdv), ydv),
        "test": scores(predict(model, xte), yte),
    }
    (D.OUT / "tissue_metrics.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
