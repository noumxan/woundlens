"""Train the wound boundary model on FUSeg.  python train_seg.py --encoder-weights weights/mobilenetv2_imagenet.pt"""

from __future__ import annotations

import argparse
import json
import math
import time

import numpy as np
import torch
import torch.nn.functional as F
from woundml import data as D
from woundml.metrics import dice
from woundml.model import WoundUNet

DEV = "cuda" if torch.cuda.is_available() else "cpu"


def loss_fn(logit: torch.Tensor, y: torch.Tensor) -> torch.Tensor:
    p = torch.sigmoid(logit)
    inter = (p * y).sum((1, 2, 3))
    soft_dice = 1 - (2 * inter + 1) / (p.sum((1, 2, 3)) + y.sum((1, 2, 3)) + 1)
    return F.binary_cross_entropy_with_logits(logit, y) + soft_dice.mean()


@torch.inference_mode()
def predict(model, x: np.ndarray, bs: int = 16) -> np.ndarray:
    model.eval()
    out = []
    for i in range(0, len(x), bs):
        b = torch.from_numpy(np.stack([D.normalise(v.astype(np.float32) / 255) for v in x[i : i + bs]]))
        out.append(torch.sigmoid(model(b.to(DEV, memory_format=torch.channels_last)).float()).cpu().numpy()[:, 0])
    return np.concatenate(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--encoder-weights", default=None)
    ap.add_argument(
        "--encoder",
        default="mobilenetv2_100",
        help="any timm model with features_only, e.g. efficientnet_b2, convnextv2_tiny, pvt_v2_b2",
    )
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--init", default=None, help="start from an earlier checkpoint")
    ap.add_argument("--robust", action="store_true", help="close-up and darker-skin augmentation")
    ap.add_argument("--name", default="seg")
    a = ap.parse_args()
    torch.manual_seed(a.seed)
    rng = np.random.default_rng(a.seed)
    s = D.load_splits()
    xtr, ytr = D.load_set(s["train"])
    xdv, ydv = D.load_set(s["dev"])
    model = WoundUNet(1, a.encoder_weights, a.encoder).to(DEV, memory_format=torch.channels_last)
    if a.init:
        model.load_state_dict(torch.load(a.init, map_location=DEV))
    aug_fn = D.augment_robust if a.robust else D.augment
    enc = list(model.enc.parameters())
    ids = {id(p) for p in enc}
    opt = torch.optim.AdamW(
        [
            {"params": enc, "lr": a.lr * (0.2 if a.encoder_weights or a.init else 1)},
            {"params": [p for p in model.parameters() if id(p) not in ids], "lr": a.lr},
        ],
        weight_decay=1e-4,
    )
    steps = a.epochs * (len(xtr) // a.batch)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda t: min(1, (t + 1) / 100) * 0.5 * (1 + math.cos(math.pi * min(1, t / steps)))
    )
    best, hist = -1.0, []
    for ep in range(a.epochs):
        model.train()
        t0, tot = time.time(), 0.0
        order = rng.permutation(len(xtr))[: len(xtr) // a.batch * a.batch]
        for i in range(0, len(order), a.batch):
            aug = [aug_fn(xtr[k], ytr[k], rng) for k in order[i : i + a.batch]]
            x = torch.from_numpy(np.stack([D.normalise(im) for im, _ in aug])).to(
                DEV, memory_format=torch.channels_last
            )
            y = torch.from_numpy(np.stack([(m > 127) for _, m in aug]).astype(np.float32))[:, None].to(DEV)
            with torch.autocast(DEV, dtype=torch.bfloat16):
                out = model(x)
            loss = loss_fn(out.float(), y)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            tot += loss.item() * a.batch
        p = predict(model, xdv) > 0.5
        d = float(np.mean([dice(u, v > 127) for u, v in zip(p, ydv)]))
        hist.append(
            {
                "epoch": ep + 1,
                "loss": round(tot / len(order), 4),
                "dev_dice": round(d, 4),
                "sec": round(time.time() - t0, 1),
            }
        )
        print(json.dumps(hist[-1]), flush=True)
        if d > best:
            best = d
            torch.save(model.state_dict(), D.OUT / f"{a.name}.pt")
        (D.OUT / f"{a.name}_history.json").write_text(
            json.dumps({"args": vars(a), "best_dev_dice": round(best, 4), "history": hist}, indent=1)
        )


if __name__ == "__main__":
    main()
