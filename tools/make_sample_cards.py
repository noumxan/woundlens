"""Draws the sample cards for testing on a phone: ten rendered wounds of known area and three trick cards.

python tools/make_sample_cards.py

Writes frontend/public/samples/*.jpg for a screen, frontend/public/samples/cards.pdf for paper, and
frontend/src/samples.json with the true areas. The marker is part of each card, so the area is right at any size.
"""

import json
import sys
from pathlib import Path

import cv2
import numpy as np
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.evidence.marker import MARKER_MM  # noqa: E402
from app.evidence.phantom import PX, TONES, _card, _noise, make_scene  # noqa: E402

SIZE = (120, 90)  # mm
# area cm2, skin, slough share, length to width
WOUNDS = [
    (4, "light", 0.15, 1.35),
    (9, "deep", 0.25, 1.35),
    (2, "medium", 0.0, 1.2),
    (12, "tan", 0.35, 1.5),
    (6, "dark", 0.1, 1.35),
    (3, "tan", 0.2, 4.0),
    (15, "light", 0.3, 1.3),
    (5, "deep", 0.0, 1.8),
    (7, "medium", 0.5, 1.35),
    (10, "dark", 0.2, 1.6),
]
TRICKS = [("Healed scar", "medium"), ("Healed scar", "dark"), ("Bruise", "light")]


def with_marker(plane, xy):
    card, side = _card()
    x, y = (int((v - side / 2) * PX) for v in xy)
    plane[y : y + len(card), x : x + len(card)] = card
    return plane


def trick(kind, tone, seed):
    """Closed skin. Nothing here is a wound, so the right answer is no outline."""
    rng = np.random.default_rng(seed)
    w, h = SIZE[0] * PX, SIZE[1] * PX
    img = np.empty((h, w, 3), np.float32)
    img[:] = TONES[tone]
    img *= (1 + 0.045 * _noise((h, w), rng, (260, 90, 14, 3), (1, 0.6, 0.25, 0.25)))[..., None]
    mask = np.zeros((h, w), np.uint8)
    if kind == "Bruise":
        cv2.ellipse(mask, (int(w * 0.4), h // 2), (20 * PX, 14 * PX), 20, 0, 360, 255, -1)
        a = cv2.GaussianBlur(mask, (0, 0), 5 * PX).astype(np.float32) / 255
        a *= 0.55 + 0.12 * np.clip(_noise((h, w), rng, (90, 40), (1, 0.6)), -2, 2)
        a = a[..., None]
        img = img * (1 - a) + img * np.array([0.78, 0.56, 0.66], np.float32) * a
    else:
        t = np.linspace(0, 1, 80)
        x = (0.13 + 0.52 * t) * w
        y = (0.5 + 0.05 * np.sin(t * 5 + seed)) * h
        cv2.polylines(mask, [np.c_[x, y].round().astype(np.int32)], False, 255, int(2.6 * PX), cv2.LINE_AA)
        for i in range(8, 76, 9):  # marks left by stitches
            for side in (-1, 1):
                cv2.circle(mask, (int(x[i]), int(y[i] + side * 4.5 * PX)), int(0.6 * PX), 170, -1, cv2.LINE_AA)
        a = (cv2.GaussianBlur(mask, (0, 0), 0.5 * PX).astype(np.float32) / 255 * 0.6)[..., None]
        scar = np.array(TONES[tone], np.float32) * np.array([1.12, 1.06, 1.14], np.float32) + np.array([14, 8, 20])
        img = img * (1 - a) + scar.astype(np.float32) * a
    return np.clip(img, 0, 255).astype(np.uint8)


def main():
    out = ROOT / "frontend/public/samples"
    out.mkdir(parents=True, exist_ok=True)
    rows, xy = [], (SIZE[0] * 0.84, SIZE[1] * 0.25)
    for i, (area, tone, slough, aspect) in enumerate(WOUNDS, 1):
        s = make_scene(area, 500 + i, tone, slough, size_mm=SIZE, aspect=aspect)
        rows.append({"id": i, "kind": "wound", "area": round(s.area_cm2, 2), "skin": tone})
        cv2.imwrite(str(out / f"{i}.jpg"), with_marker(s.plane, xy), [cv2.IMWRITE_JPEG_QUALITY, 93])
    for i, (kind, tone) in enumerate(TRICKS, len(WOUNDS) + 1):
        rows.append({"id": i, "kind": kind, "area": 0, "skin": tone})
        cv2.imwrite(str(out / f"{i}.jpg"), with_marker(trick(kind, tone, i), xy), [cv2.IMWRITE_JPEG_QUALITY, 93])
    (ROOT / "frontend/src/samples.json").write_text(json.dumps(rows, indent=2) + "\n")

    c = canvas.Canvas(str(out / "cards.pdf"), pagesize=A4, invariant=1)
    for k, r in enumerate(rows):
        x, y = 45 * mm, (165 if k % 2 == 0 else 45) * mm
        c.drawImage(str(out / f"{r['id']}.jpg"), x, y, SIZE[0] * mm, SIZE[1] * mm)
        c.setFont("Helvetica", 11)
        c.drawString(x, y - 6 * mm, f"Card {r['id']}. Rendered, not a real wound.")
        if k % 2 or k == len(rows) - 1:
            c.setFont("Helvetica", 9)
            c.drawString(45 * mm, 18 * mm, f"Print at 100%. The black square must measure {MARKER_MM:.0f} mm.")
            c.showPage()
    c.save()


if __name__ == "__main__":
    main()
