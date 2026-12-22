"""Version 3 data: three more sources beside FUSeg, each kept apart so its effect can be measured.

- LUTSeg: 141 photos of 39 leprosy patients in Colombia over several visits, CC BY 4.0. Split by patient.
- AZH: crops of normal skin and background with no wound, so the model learns when to stay quiet.
- WSeg: United States home-care photos, CC BY-NC 4.0, after screen_labels.py. Coarse masks. Research only.

FUSeg and Medetec splits stay exactly as they were.
"""

from __future__ import annotations

import json

import cv2
import numpy as np

from . import data as D

SPLITS = D.OUT / "splits_v3.json"


def build() -> dict:
    s = D.load_splits()
    rel = lambda p: str(p.relative_to(D.DATA))  # noqa: E731
    rng = np.random.default_rng(11)

    lut = D.DATA / "lutseg"
    rows = [json.loads(x) for x in (lut / "metadata.jsonl").read_text().splitlines()]
    pairs = lambda rs: [[rel(lut / r["image_file_name"]), rel(lut / r["wound_mask_file_name"])] for r in rs]  # noqa: E731
    people = sorted({r["patient_id"] for r in rows if r["split"] == "train"})
    dev_people = set(rng.choice(people, 5, replace=False))
    out = {
        "lutseg": {
            "train": pairs([r for r in rows if r["split"] == "train" and r["patient_id"] not in dev_people]),
            "dev": pairs([r for r in rows if r["patient_id"] in dev_people]),
            "test": pairs([r for r in rows if r["split"] != "train"]),
        }
    }

    audit = json.loads((D.OUT / "azh_audit.json").read_text())
    bad = set(audit["matches"])
    neg = sorted(p for k in ("N", "BG") for p in (D.DATA / "azh/Train/Train" / k).glob("*.jpg"))
    out["negatives"] = {"train": [[rel(p), None] for p in neg if rel(p) not in bad]}

    files = sorted((D.DATA / "wseg/wseg_dataset/sample").glob("*.png"))
    h = D._hashes(files)
    held = [D.DATA / a for k in ("dev", "test", "external") for a, _ in s[k]] + [lut / r["image_file_name"] for r in rows]
    clash = (D._flip_distance(held, h) <= 26).any(0)
    near = D._hamming(h, h) <= 34
    order, seen, groups = rng.permutation(len(files)), set(), []
    for i in order:
        if int(i) in seen:
            continue
        g = [int(i)]
        for j in g:
            g += [int(k) for k in np.where(near[j])[0] if int(k) not in g]
        seen |= set(g)
        groups.append(g)
    w = {"dev": [], "test": [], "train": []}
    for g in groups:
        part = "dev" if len(w["dev"]) < 70 else "test" if len(w["test"]) < 120 else "train"
        w[part] += [[rel(files[k]), rel(files[k].parents[1] / "mask" / files[k].name)] for k in g if not clash[k]]
    out["wseg"] = w
    out["audit"] = {
        "wseg_matching_a_held_out_photo": int(clash.sum()),
        "wseg_groups_of_near_copies": sum(len(g) > 1 for g in groups),
        "azh_crops_matching_a_held_out_photo": len(bad),
        "lutseg_patients": {"train": len(people) - 5, "dev": 5, "test": len({r["patient_id"] for r in rows}) - len(people)},
    }
    SPLITS.write_text(json.dumps(out, indent=1))
    return out


def load() -> dict:
    return json.loads(SPLITS.read_text()) if SPLITS.exists() else build()


def load_set(pairs: list, size: int = D.SIZE) -> tuple[np.ndarray, np.ndarray]:
    xs, ys = [], []
    for a, b in pairs:
        if b is None:
            img = cv2.cvtColor(cv2.imread(str(D.DATA / a)), cv2.COLOR_BGR2RGB)
            xs.append(D.letterbox(img, size, cv2.INTER_AREA))
            ys.append(np.zeros((size, size), np.uint8))
        else:
            x, y = D.load_pair(D.DATA / a, D.DATA / b, size)
            xs.append(x)
            ys.append(y)
    return np.stack(xs), np.stack(ys)
