"""Compares boundary models on four sources, picks one on development photos, and exports it.

    python eval_v3.py --stage dev      scores every candidate on development photos
    python eval_v3.py --stage final --name v3_all    one look at the held-out photos, then writes the app's files

Same rules for every model: threshold, self-check and area range come from
development photos of FUSeg and LUTSeg. Scoring uses the app's own code.
"""

from __future__ import annotations

import argparse
import itertools
import json
import re
import shutil
from pathlib import Path

import cv2
import numpy as np
import onnx
import onnxruntime as ort
import torch
from eval_seg import GOOD, ROOT, S, export, ita
from onnx import TensorProto, helper, numpy_helper
from sklearn.metrics import roc_auc_score
from woundml import data as D
from woundml import more
from woundml.metrics import bootstrap_ci

MODELS = {
    "v1": ("seg_v1", "mobilenetv2_100"),
    "v3_open": ("v3_open", "pvt_v2_b2"),
    "v3_all": ("v3_all", "pvt_v2_b2"),
}


def halve(path: Path) -> None:
    """Stores weights as 16-bit and casts them back when the model loads. Half the file, same arithmetic."""
    m = onnx.load(str(path))
    casts, keep = [], []
    for t in m.graph.initializer:
        a = numpy_helper.to_array(t)
        if t.data_type == TensorProto.FLOAT and a.size > 1024 and np.abs(a).max() < 6e4:
            keep.append(numpy_helper.from_array(a.astype(np.float16), t.name + "_16"))
            casts.append(helper.make_node("Cast", [t.name + "_16"], [t.name], to=TensorProto.FLOAT))
        else:
            keep.append(t)
    del m.graph.initializer[:]
    m.graph.initializer.extend(keep)
    nodes = list(m.graph.node)
    del m.graph.node[:]
    m.graph.node.extend(casts + nodes)
    onnx.save(m, str(path))


def candidate(name: str) -> Path:
    """Exports a checkpoint to its own folder, once."""
    ckpt, encoder = MODELS[name]
    folder = D.OUT / "candidates" / name
    src, dst = D.OUT / f"{ckpt}.pt", folder / "seg.onnx"
    if not dst.exists() or dst.stat().st_mtime < src.stat().st_mtime:
        folder.mkdir(parents=True, exist_ok=True)
        export(src, dst, 1, D.SIZE, encoder)
        halve(dst)
    return folder


def session(folder: Path):
    o = ort.SessionOptions()
    o.intra_op_num_threads = 2
    return ort.InferenceSession(str(folder / "seg.onnx"), o, providers=["CPUExecutionProvider"])


def load(pairs: list):
    for a, b in pairs:
        bgr = cv2.imread(str(D.DATA / a))
        mask = D.read_mask(D.DATA / b)
        if mask.shape != bgr.shape[:2]:
            mask = cv2.resize(mask, bgr.shape[1::-1], interpolation=cv2.INTER_NEAREST)
        x0, y0, x1, y1 = D.content_box(bgr)
        yield bgr[y0:y1, x0:x1], mask[y0:y1, x0:x1] > 127


def views(sess, bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    box, _, x, y, nw, nh = S._box(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), D.SIZE)
    lg = sess.run(None, {"image": S.flips(S._prep(box))})[0][:, 0]
    v = S.unflip(1 / (1 + np.exp(-lg)))
    full = cv2.resize(v.mean(0)[y : y + nh, x : x + nw], bgr.shape[1::-1], interpolation=cv2.INTER_LINEAR)
    return v, full.astype(np.float16)


def sets(stage: str) -> dict:
    b, e = D.load_splits(), more.load()
    if stage == "dev":
        return {"fuseg": b["dev"], "lutseg": e["lutseg"]["dev"], "wseg": e["wseg"]["dev"]}
    return {"fuseg": b["test"], "medetec": b["external"], "lutseg": e["lutseg"]["test"], "wseg": e["wseg"]["test"]}


def run(sess, pairs: list) -> list[dict]:
    out = []
    for (bgr, mask), (path, _) in zip(load(pairs), pairs):
        v, p = views(sess, bgr)
        out.append({"views": v, "prob": p, "mask": mask, "ita": ita({"mask": mask, "bgr": bgr}), "path": path})
    return out


def calibrate(rows: list[dict]) -> dict:
    grid = np.arange(0.3, 0.71, 0.05)
    thr = float(max(grid, key=lambda t: np.mean([S._dice(r["prob"] > t, r["mask"]) for r in rows])))
    agree = np.array([S.agreement(r["views"], thr) for r in rows])
    d = np.array([S._dice(r["prob"] > thr, r["mask"]) for r in rows])
    good = d >= GOOD
    cut = float(
        max(
            np.unique(np.round(agree, 3)),
            key=lambda c: (agree[good] >= c).mean() + ((agree[~good] < c).mean() if (~good).any() else 0),
        )
    )
    ratio = [
        r["mask"].sum() / (r["prob"] > thr).sum()
        for r, a in zip(rows, agree)
        if a >= cut and r["mask"].any() and (r["prob"] > thr).any()
    ]
    n = len(ratio)
    lo, hi = np.quantile(ratio, [max(0, np.floor(0.05 * (n + 1)) / n), min(1, np.ceil(0.95 * (n + 1)) / n)])
    return {
        "size": D.SIZE,
        "threshold": round(thr, 2),
        "agreement_min": round(cut, 3),
        "area_ratio_90": [round(float(lo), 3), round(float(hi), 3)],
        "tissue_size": 256,
    }


def describe(v) -> dict:
    v = np.asarray(v, float)
    return {"n": len(v), "dice_mean": round(float(v.mean()), 4), "dice_ci95": bootstrap_ci(v), "under_0.5": round(float((v < 0.5).mean()), 3)}


def dices(rows: list[dict], cfg: dict) -> np.ndarray:
    return np.array([S._dice(r["prob"] > cfg["threshold"], r["mask"]) for r in rows])


def visit(path: str) -> tuple[str, int]:
    return Path(path).parent.name, int(re.findall(r"(\d+)(?=\.\w+$)", path)[0])


def follow_up(rows: list[dict], cfg: dict) -> dict:
    """Same patient, next visit: does the model see the same direction of change as the clinician?

    Photos have no scale, so each wound is measured against its own photo. Zoom differs between
    visits, but it moves the clinician's and the model's outline alike.
    """
    people: dict[str, list] = {}
    for r in rows:
        who, k = visit(r["path"])
        people.setdefault(who, []).append((k, r["mask"].mean(), (r["prob"] > cfg["threshold"]).mean()))
    e, m = [], []
    for v in people.values():
        for a, b in itertools.pairwise(sorted(v)):
            if min(a[1], b[1], a[2], b[2]) > 0:
                e.append(np.log(b[1] / a[1]))
                m.append(np.log(b[2] / a[2]))
    e, m = np.array(e), np.array(m)
    return {
        "pairs": len(e),
        "patients": len(people),
        "correlation": round(float(np.corrcoef(e, m)[0, 1]), 3) if len(e) > 2 else None,
        "median_gap_in_change": round(float(np.median(np.abs(np.exp(m - e) - 1))), 3),
        "same_direction": round(float(np.mean(np.sign(e) == np.sign(m))), 3),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["dev", "final"], required=True)
    ap.add_argument("--name", default="v3_all")
    a = ap.parse_args()
    names = [n for n, (c, _) in MODELS.items() if (D.OUT / f"{c}.pt").exists()]
    out = {}
    for n in names if a.stage == "dev" else ["v1", a.name]:
        folder = candidate(n)
        sess = session(folder)
        dev = {k: run(sess, p) for k, p in sets("dev").items()}
        cfg = calibrate(dev["fuseg"] + dev["lutseg"])
        (folder / "config.json").write_text(json.dumps(cfg, indent=1))
        res = {"config": cfg, "dev": {k: describe(dices(r, cfg)) for k, r in dev.items()}}
        if a.stage == "final":
            held = {k: run(sess, p) for k, p in sets("final").items()}
            res["held_out"] = {k: describe(dices(r, cfg)) for k, r in held.items()}
            res["_d"] = {k: dices(r, cfg) for k, r in held.items()}
            tones: dict[str, list] = {"lighter": [], "medium": [], "darker": []}
            for k in ("fuseg", "lutseg", "wseg"):
                for r, d in zip(held[k], res["_d"][k]):
                    if r["ita"] is not None:
                        tones["lighter" if r["ita"] > 28 else "medium" if r["ita"] >= 10 else "darker"].append(d)
            res["by_skin_tone_all_sources"] = {k: describe(v) for k, v in tones.items() if v}
            res["follow_up"] = follow_up(held["lutseg"] + dev["lutseg"], cfg)
            rows = held["fuseg"] + held["lutseg"]
            ag = np.array([S.agreement(r["views"], cfg["threshold"]) for r in rows])
            d = np.concatenate([res["_d"]["fuseg"], res["_d"]["lutseg"]])
            ok = ag >= cfg["agreement_min"]
            res["self_check"] = {
                "auroc": round(float(roc_auc_score(d < GOOD, -ag)), 4),
                "accepted_share": round(float(ok.mean()), 3),
                "dice_when_accepted": round(float(d[ok].mean()), 4),
                "dice_when_rejected": round(float(d[~ok].mean()), 4) if (~ok).any() else None,
            }
            lo, hi = cfg["area_ratio_90"]
            for k, r in held.items():
                q = [
                    x["mask"].sum() / (x["prob"] > cfg["threshold"]).sum()
                    for x in r
                    if S.agreement(x["views"], cfg["threshold"]) >= cfg["agreement_min"]
                    and (x["prob"] > cfg["threshold"]).any()
                ]
                res["held_out"][k]["area_range_coverage"] = round(float(np.mean([(lo <= v <= hi) for v in q])), 3) if q else None
                res["held_out"][k]["area_range_n"] = len(q)
        out[n] = res
        print(n, json.dumps({k: v for k, v in res.items() if k != "_d"}, indent=1), flush=True)
    if a.stage == "final":
        out["gain_over_v1"] = {
            k: {
                "dice_mean": round(float((out[a.name]["_d"][k] - out["v1"]["_d"][k]).mean()), 4),
                "dice_ci95": bootstrap_ci(out[a.name]["_d"][k] - out["v1"]["_d"][k]),
            }
            for k in out["v1"]["_d"]
        }
        print(json.dumps(out["gain_over_v1"], indent=1))
        for r in out.values():
            r.pop("_d", None)
    (D.OUT / f"v3_{a.stage}_metrics.json").write_text(json.dumps(out, indent=1))
    if a.stage == "final":  # what the app and the README show
        shown = {
            "old": out["v1"],
            "new": out[a.name],
            "gain": out["gain_over_v1"],
            "new_model": {"name": a.name, "encoder": MODELS[a.name][1], "millions_of_weights": 25.0},
            "old_model": {"name": "v1", "encoder": MODELS["v1"][1]},
        }
        (D.OUT / "boundary_metrics.json").write_text(json.dumps(shown, indent=1))
        for f in ("seg.onnx", "config.json"):
            shutil.copy(candidate(a.name) / f, ROOT / "backend/models" / f)
        print("Now run eval_tap.py --split dev, then eval_tap.py")


if __name__ == "__main__":
    torch.set_num_threads(2)
    main()
