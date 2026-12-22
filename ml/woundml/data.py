"""Dataset loading, leakage audit and splits.

FUSeg's official test masks are not public, so the published *validation* folder
is used here as the held-out test set, and a dev set is carved out of the
training folder. Medetec is never trained on: it is the external test.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import cv2
import numpy as np

DATA = Path(os.environ.get("WOUNDML_DATA", Path(__file__).resolve().parents[1] / "data"))
FUSEG = DATA / "wound-segmentation/data/Foot Ulcer Segmentation Challenge"
MEDETEC = DATA / "wound-segmentation/data/Medetec_foot_ulcer_224"
TISSUE = DATA / "DFUTissueSegNet/DFUTissue/Labeled"
OUT = Path(__file__).resolve().parents[1] / "artifacts"
SIZE = 320
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def content_box(img: np.ndarray, thr: int = 8) -> tuple[int, int, int, int]:
    """Bounding box of the photo inside its zero padding, as x0, y0, x1, y1."""
    mask = img.max(axis=2) > thr
    xs, ys = np.where(mask.mean(0) > 0.02)[0], np.where(mask.mean(1) > 0.02)[0]
    if len(xs) < 16 or len(ys) < 16:
        return 0, 0, img.shape[1], img.shape[0]
    return int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1


def letterbox(img: np.ndarray, size: int, interp: int) -> np.ndarray:
    """Resize the long side to `size` and zero-pad to a square."""
    h, w = img.shape[:2]
    s = size / max(h, w)
    nh, nw = max(1, round(h * s)), max(1, round(w * s))
    out = np.zeros((size, size) + img.shape[2:], img.dtype)
    y, x = (size - nh) // 2, (size - nw) // 2
    out[y : y + nh, x : x + nw] = cv2.resize(img, (nw, nh), interpolation=interp)
    return out


def load_pair(img_path: Path, mask_path: Path, size: int = SIZE) -> tuple[np.ndarray, np.ndarray]:
    img = cv2.cvtColor(cv2.imread(str(img_path)), cv2.COLOR_BGR2RGB)
    mask = read_mask(mask_path)
    if mask.shape != img.shape[:2]:
        mask = cv2.resize(mask, img.shape[1::-1], interpolation=cv2.INTER_NEAREST)
    x0, y0, x1, y1 = content_box(img)
    img, mask = img[y0:y1, x0:x1], mask[y0:y1, x0:x1]
    return letterbox(img, size, cv2.INTER_AREA), letterbox(mask, size, cv2.INTER_NEAREST)


def dhash(img: np.ndarray, n: int = 16) -> np.ndarray:
    x0, y0, x1, y1 = content_box(img)
    g = cv2.resize(cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY), (n + 1, n), interpolation=cv2.INTER_AREA)
    return (g[:, 1:] > g[:, :-1]).ravel()


def read_mask(path: Path) -> np.ndarray:
    """0 to 255 mask. Medetec stores its masks as 0 and 1."""
    m = cv2.imread(str(path), 0)
    return m * 255 if m.max() == 1 else m


def _flip_distance(paths: list[Path], other: np.ndarray) -> np.ndarray:
    """Smallest hash distance over the four flips, since some datasets ship flipped copies as separate images."""
    out = []
    for f in (None, 1, 0, -1):
        imgs = [cv2.imread(str(p)) for p in paths]
        h = np.stack([dhash(i if f is None else cv2.flip(i, f)) for i in imgs]).astype(np.int16)
        out.append(_hamming(h, other))
    return np.min(out, 0)


def _hashes(paths: list[Path]) -> np.ndarray:
    return np.stack([dhash(cv2.imread(str(p))) for p in paths]).astype(np.int16)


def _hamming(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return (a @ (1 - b).T) + ((1 - a) @ b.T)


def _pairs(folder: Path) -> list[tuple[Path, Path]]:
    return [(p, folder / "labels" / p.name) for p in sorted((folder / "images").iterdir())]


def build_splits(max_dist: int = 26, dev_fraction: float = 0.12, seed: int = 7) -> dict:
    """Group near-duplicates, drop training images that match a test image, save splits."""
    train, test = _pairs(FUSEG / "train"), _pairs(FUSEG / "validation")
    ext = _pairs(MEDETEC / "train") + _pairs(MEDETEC / "test")
    htr = _hashes([p for p, _ in train])
    leak = set(np.where((_flip_distance([p for p, _ in test], htr) <= max_dist).any(0))[0])
    leak |= set(np.where((_flip_distance([p for p, _ in ext], htr) <= max_dist).any(0))[0])

    # Medetec as published is about 40 photos, each stored in four flips. Keep one of each.
    published = len(ext)
    same = _flip_distance([p for p, _ in ext], _hashes([p for p, _ in ext])) <= max_dist
    ext = [e for i, e in enumerate(ext) if not same[i, :i].any()]

    # union-find so a near-duplicate group never straddles train and dev
    parent = list(range(len(train)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in zip(*np.where(_hamming(htr, htr) <= max_dist)):
        parent[find(int(i))] = find(int(j))
    keep = [i for i in range(len(train)) if i not in leak]
    groups: dict[int, list[int]] = {}
    for i in keep:
        groups.setdefault(find(i), []).append(i)
    order = np.random.default_rng(seed).permutation(sorted(groups))
    dev: list[int] = []
    for g in order:
        if len(dev) >= dev_fraction * len(keep):
            break
        dev += groups[g]
    devset = set(dev)

    # DFUTissue comes from the same clinic, so its test images may be in FUSeg
    names = {
        s: (TISSUE / f).read_text().split()
        for s, f in (("train", "labeled_train_names.txt"), ("dev", "labeled_val_names.txt"), ("test", "test_names.txt"))
    }
    tissue = {s: [_tissue_paths(n) for n in ns] for s, ns in names.items()}
    ht = _hashes([Path(p[0]) for p in tissue["test"]])
    tissue_hits = int((_hamming(ht, htr) <= max_dist).any(1).sum())

    rel = lambda ps: [[str(a.relative_to(DATA)), str(b.relative_to(DATA))] for a, b in ps]  # noqa: E731
    out = {
        "train": rel([train[i] for i in keep if i not in devset]),
        "dev": rel([train[i] for i in dev]),
        "test": rel(test),
        "external": rel(ext),
        "tissue": {
            s: [[str(Path(a).relative_to(DATA)), str(Path(b).relative_to(DATA))] for a, b in v]
            for s, v in tissue.items()
        },
        "audit": {
            "hash": "256-bit dHash on the unpadded photo",
            "max_hamming": max_dist,
            "train_images_removed_as_near_duplicates_of_test": len(leak),
            "external_images_published": published,
            "external_photos_after_removing_flipped_copies": len(ext),
            "near_duplicate_groups_in_train": sum(len(g) > 1 for g in groups.values()),
            "tissue_test_images_matching_fuseg_train": tissue_hits,
        },
    }
    OUT.mkdir(exist_ok=True)
    (OUT / "splits.json").write_text(json.dumps(out, indent=1))
    return out


def _tissue_paths(name: str) -> tuple[str, str]:
    stem = Path(name).stem
    for part in ("TrainVal", "Test"):
        p = TISSUE / "Padded/Images" / part / f"{stem}.png"
        if p.exists():
            return str(p), str(TISSUE / "Padded/Annotations" / part / f"{stem}.png")
    raise FileNotFoundError(name)


def load_splits() -> dict:
    p = OUT / "splits.json"
    return json.loads(p.read_text()) if p.exists() else build_splits()


def load_set(pairs: list, size: int = SIZE) -> tuple[np.ndarray, np.ndarray]:
    loaded = [load_pair(DATA / a, DATA / b, size) for a, b in pairs]
    return np.stack([i for i, _ in loaded]), np.stack([m for _, m in loaded])


def augment(img: np.ndarray, mask: np.ndarray, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    s = img.shape[0]
    m = cv2.getRotationMatrix2D((s / 2, s / 2), rng.uniform(-35, 35), rng.uniform(0.8, 1.45))
    m[:, 2] += rng.uniform(-0.1, 0.1, 2) * s
    if rng.random() < 0.5:
        img, mask = img[:, ::-1], mask[:, ::-1]
    if rng.random() < 0.3:
        img, mask = img[::-1], mask[::-1]
    img = cv2.warpAffine(np.ascontiguousarray(img), m, (s, s), flags=cv2.INTER_LINEAR)
    mask = cv2.warpAffine(np.ascontiguousarray(mask), m, (s, s), flags=cv2.INTER_NEAREST)
    x = img.astype(np.float32) / 255
    x = np.clip(x, 0, 1) ** rng.uniform(0.7, 1.4)
    x = x * rng.uniform(0.88, 1.12, 3).astype(np.float32)
    grey = x.mean(2, keepdims=True)
    x = grey + (x - grey) * rng.uniform(0.75, 1.25)
    if rng.random() < 0.15:
        x = cv2.GaussianBlur(x, (0, 0), rng.uniform(0.5, 1.5))
    return np.clip(x, 0, 1).astype(np.float32), mask


def augment_robust(
    img: np.ndarray, mask: np.ndarray, rng: np.random.Generator
) -> tuple[np.ndarray, np.ndarray]:
    """Version 2: aimed at the two weaknesses found in version 1.

    Close-ups (Medetec wounds fill the frame): sometimes zoom hard on the wound.
    Darker skin: sometimes darken and warm everything outside the wound, which
    is a crude stand-in for real photos of darker skin, not a replacement.
    """
    if rng.random() < 0.4 and mask.any():
        ys, xs = np.where(mask > 127)
        if len(ys):
            s = img.shape[0]
            span = max(np.ptp(ys), np.ptp(xs)) + 8
            side = int(np.clip(span * rng.uniform(1.15, 3.0), 48, s))
            y0 = int(np.clip(ys.mean() - side / 2 + rng.uniform(-0.15, 0.15) * side, 0, s - side))
            x0 = int(np.clip(xs.mean() - side / 2 + rng.uniform(-0.15, 0.15) * side, 0, s - side))
            img = cv2.resize(img[y0 : y0 + side, x0 : x0 + side], (s, s), interpolation=cv2.INTER_LINEAR)
            mask = cv2.resize(mask[y0 : y0 + side, x0 : x0 + side], (s, s), interpolation=cv2.INTER_NEAREST)
    if rng.random() < 0.35:
        soft = cv2.GaussianBlur((mask > 127).astype(np.float32), (0, 0), 3)[..., None]
        x = img.astype(np.float32) / 255
        dark = x ** rng.uniform(1.2, 2.0) * np.array([1.0, 0.86, 0.74], np.float32) * rng.uniform(0.7, 1.0)
        img = (np.clip(dark * (1 - soft) + x * soft, 0, 1) * 255).astype(np.uint8)
    return augment(img, mask, rng)


def normalise(x: np.ndarray) -> np.ndarray:
    """HWC float in 0..1 to CHW, ImageNet-normalised."""
    return ((x - MEAN) / STD).transpose(2, 0, 1).astype(np.float32)
