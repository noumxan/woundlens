"""Finds AZH crops that were cut from a photo in a test set.

A perceptual hash misses crops, so this matches SIFT keypoints and needs them to
agree on one rotation, scale and shift. Matching crops are never used for training.
Writes artifacts/azh_audit.json.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from woundml import data as D

cv2.setNumThreads(1)
MIN_INLIERS = 12


def keypoints(path: Path, side: int = 512):
    img = cv2.imread(str(path))
    x0, y0, x1, y1 = D.content_box(img)
    g = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    k = side / max(g.shape)
    if k < 1:
        g = cv2.resize(g, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    kp, d = cv2.SIFT_create(600).detectAndCompute(g, None)
    return (np.float32([p.pt for p in kp]), d) if d is not None and len(kp) >= MIN_INLIERS else None


def inliers(a, b) -> int:
    if a is None or b is None:
        return 0
    m = cv2.BFMatcher(cv2.NORM_L2).knnMatch(a[1], b[1], k=2)
    good = [p[0] for p in m if len(p) == 2 and p[0].distance < 0.72 * p[1].distance]
    if len(good) < MIN_INLIERS:
        return 0
    M, ok = cv2.estimateAffinePartial2D(
        a[0][[g.queryIdx for g in good]], b[0][[g.trainIdx for g in good]], ransacReprojThreshold=4.0
    )
    if M is None:
        return 0
    scale = np.hypot(M[0, 0], M[1, 0])
    return int(ok.sum()) if 0.2 < scale < 5 else 0


def main() -> None:
    crops = sorted(p for s in ("Train", "Test") for p in (D.DATA / "azh" / s / s).rglob("*.jpg"))
    s = D.load_splits()
    held = [D.DATA / a for part in ("dev", "test", "external") for a, _ in s[part]]
    held += [D.DATA / a for part in ("dev", "test") for a, _ in s["tissue"][part]]
    with ThreadPoolExecutor(2) as ex:
        kc, kh = list(ex.map(keypoints, crops)), list(ex.map(keypoints, held))

        def worst(i):
            r = [inliers(kc[i], h) for h in kh]
            j = int(np.argmax(r))
            return r[j], j

        hits = list(ex.map(worst, range(len(crops))))
    leak = {
        str(crops[i].relative_to(D.DATA)): [str(held[j].relative_to(D.DATA)), n]
        for i, (n, j) in enumerate(hits)
        if n >= MIN_INLIERS
    }
    out = {
        "method": "SIFT, ratio test 0.72, one similarity transform",
        "min_inliers": MIN_INLIERS,
        "crops": len(crops),
        "held_out_photos_checked": len(held),
        "crops_without_enough_texture_to_check": sum(k is None for k in kc),
        "crops_matching_a_held_out_photo": len(leak),
        "matches": leak,
        "unchecked": [str(c.relative_to(D.DATA)) for c, k in zip(crops, kc) if k is None],
    }
    (D.OUT / "azh_audit.json").write_text(json.dumps(out, indent=1))
    print({k: v for k, v in out.items() if k not in ("matches", "unchecked")})


if __name__ == "__main__":
    main()
