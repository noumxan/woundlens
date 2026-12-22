"""Version 3: a transformer encoder, more sources, and weights averaged over training.

    python train_v3.py --name v3_open --mix open
    python train_v3.py --name v3_all --mix all --init v3_open --epochs 6

`open` uses FUSeg, LUTSeg and no-wound crops. `all` adds the United States photos.
The two are trained and scored apart, so it is clear what the extra photos did.
Every epoch draws the same number of photos, whatever the sources.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import time

import numpy as np
import torch
import torch.nn.functional as F
from train_seg import DEV, predict
from woundml import data as D
from woundml import more
from woundml.metrics import dice
from woundml.model import WoundUNet

MIX = {
    "fuseg": {"fuseg": 1.0},
    "open": {"fuseg": 0.68, "lutseg": 0.22, "negatives": 0.10},
    "all": {"fuseg": 0.50, "lutseg": 0.17, "negatives": 0.08, "wseg": 0.25},
}
TRUST = {"wseg": 0.5}  # its masks are blocky, so they count half


def loss_fn(logit, y, w):
    p = torch.sigmoid(logit)
    inter = (p * y).sum((1, 2, 3))
    soft = 1 - (2 * inter + 1) / (p.sum((1, 2, 3)) + y.sum((1, 2, 3)) + 1)
    bce = F.binary_cross_entropy_with_logits(logit, y, reduction="none").mean((1, 2, 3))
    return ((bce + soft) * w).sum() / w.sum()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--mix", choices=MIX, default="open")
    ap.add_argument("--encoder", default="pvt_v2_b2")
    ap.add_argument("--encoder-weights", default=None)
    ap.add_argument("--init", default=None)
    ap.add_argument("--epochs", type=int, default=14)
    ap.add_argument("--per-epoch", type=int, default=800)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr", type=float, default=8e-4)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    torch.manual_seed(a.seed)
    rng = np.random.default_rng(a.seed)
    base, extra = D.load_splits(), more.load()
    train = {k: more.load_set(base["train"] if k == "fuseg" else extra[k]["train"]) for k in MIX[a.mix]}
    dev = {"fuseg": more.load_set(base["dev"]), **{k: more.load_set(extra[k]["dev"]) for k in ("lutseg", "wseg")}}
    print({k: len(v[0]) for k, v in train.items()}, flush=True)

    model = WoundUNet(1, None if a.init else a.encoder_weights, a.encoder).to(DEV, memory_format=torch.channels_last)
    if a.init:
        model.load_state_dict(torch.load(D.OUT / f"{a.init}.pt", map_location=DEV))
    ema = copy.deepcopy(model).eval()
    ids = {id(p) for p in model.enc.parameters()}
    opt = torch.optim.AdamW(
        [
            {"params": list(model.enc.parameters()), "lr": a.lr * 0.15},
            {"params": [p for p in model.parameters() if id(p) not in ids], "lr": a.lr},
        ],
        weight_decay=0.02,
    )
    per = a.per_epoch // a.batch
    steps = a.epochs * per
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda t: min(1, (t + 1) / 80) * (0.02 + 0.98 * 0.5 * (1 + math.cos(math.pi * min(1, t / steps))))
    )
    names, share = list(MIX[a.mix]), np.array(list(MIX[a.mix].values()))
    best, hist, step = -1.0, [], 0
    for ep in range(a.epochs):
        model.train()
        t0, tot = time.time(), 0.0
        for _ in range(per):
            pick = rng.choice(len(names), a.batch, p=share)
            xs, ys, ws = [], [], []
            for k in pick:
                X, Y = train[names[k]]
                j = rng.integers(len(X))
                im, m = D.augment_robust(X[j], Y[j], rng)
                xs.append(D.normalise(im))
                ys.append(m > 127)
                ws.append(TRUST.get(names[k], 1.0))
            x = torch.from_numpy(np.stack(xs)).to(DEV, memory_format=torch.channels_last)
            y = torch.from_numpy(np.stack(ys).astype(np.float32))[:, None].to(DEV)
            with torch.autocast(DEV, dtype=torch.bfloat16):
                out = model(x)
            loss = loss_fn(out.float(), y, torch.tensor(ws, device=DEV))
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            sched.step()
            step += 1
            decay = min(0.995, (1 + step) / (10 + step))
            with torch.no_grad():
                for q, r in zip(ema.state_dict().values(), model.state_dict().values()):
                    q.lerp_(r, 1 - decay) if q.dtype.is_floating_point else q.copy_(r)
            tot += loss.item()
        score = {
            k: round(float(np.mean([dice(u, v > 127) for u, v in zip(predict(ema, X, 8) > 0.5, Y)])), 4)
            for k, (X, Y) in dev.items()
        }
        pick_by = (score["fuseg"] + score["lutseg"]) / 2  # precise masks only
        hist.append({"epoch": ep + 1, "loss": round(tot / per, 4), "dev": score, "sec": round(time.time() - t0)})
        print(json.dumps(hist[-1]), flush=True)
        if pick_by > best:
            best = pick_by
            torch.save(ema.state_dict(), D.OUT / f"{a.name}.pt")
        (D.OUT / f"{a.name}_history.json").write_text(
            json.dumps({"args": vars(a), "best_dev": round(best, 4), "history": hist}, indent=1)
        )


if __name__ == "__main__":
    main()
