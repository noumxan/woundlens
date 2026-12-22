"""Saves a picture of good, typical and bad outlines on real test photos, for your report. Kept out of git: these are patients."""

import cv2
import numpy as np
import onnxruntime as ort

from eval_seg import ROOT, S, run
from woundml import data as D
from woundml.metrics import dice

sess = ort.InferenceSession(str(ROOT / "backend/models/seg.onnx"))
thr = S.config()["threshold"]
rows = run(D.load_splits()["test"], sess)
rows = sorted((r for r in rows if r["mask"].any()), key=lambda r: dice(r["prob"][1] > thr, r["mask"]))
tiles = []
for i in [2, 8, 16, 30, len(rows) // 2, len(rows) // 2 + 8, len(rows) - 30, len(rows) - 3]:
    r = rows[i]
    img = r["bgr"].copy()
    for m, col in ((r["mask"], (90, 220, 120)), (r["prob"][1] > thr, (255, 170, 0))):
        c, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(img, c, -1, col, 3)
    label = f"Dice {dice(r['prob'][1] > thr, r['mask']):.2f}  self-check {S.agreement(r['views'], thr):.2f}"
    cv2.putText(img, label, (10, 498), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2, cv2.LINE_AA)
    tiles.append(cv2.resize(img, (400, 400)))
cv2.imwrite(str(D.OUT / "examples.jpg"), np.vstack([np.hstack(tiles[:4]), np.hstack(tiles[4:])]))
