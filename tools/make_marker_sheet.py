"""Prints the scale marker and wound phantoms of known area, true to size on A4.  python tools/make_marker_sheet.py"""

import csv
import io
import sys
from pathlib import Path

import cv2
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.evidence.marker import DICT, MARKER_ID, MARKER_MM  # noqa: E402
from app.evidence.phantom import blob  # noqa: E402

out = ROOT / "docs/phantom-sheets.pdf"
c = canvas.Canvas(str(out), pagesize=A4)
W, H = A4
png = cv2.imencode(".png", cv2.aruco.generateImageMarker(DICT, MARKER_ID, 600))[1].tobytes()


def marker(x, y):
    c.setFillColor(HexColor("#ffffff"))
    c.rect(x - 4 * mm, y - 4 * mm, (MARKER_MM + 8) * mm, (MARKER_MM + 8) * mm, stroke=1, fill=1)
    c.drawImage(ImageReader(io.BytesIO(png)), x, y, MARKER_MM * mm, MARKER_MM * mm)


def ruler():
    c.setFillColor(HexColor("#14171f"))
    c.setFont("Helvetica", 9)
    c.line(20 * mm, 18 * mm, 120 * mm, 18 * mm)
    for i in range(11):
        c.line((20 + 10 * i) * mm, 18 * mm, (20 + 10 * i) * mm, (21 if i % 5 else 23) * mm)
    c.drawString(
        20 * mm, 12 * mm, "Print at 100%. This line must measure exactly 100 mm. If it does not, do not use the sheet."
    )


rows = []
skins = ["#ecd0bc", "#cea078", "#b07a54", "#6a442e", "#442c20"]
c.setLineWidth(0.3)
c.setFont("Helvetica", 14)
c.drawString(20 * mm, H - 22 * mm, "WoundLens scale markers, 20 mm")
for i in range(4):
    for j in range(5):
        marker((26 + 42 * i) * mm, (50 + 42 * j) * mm)
ruler()
c.showPage()
n = 0
for page, skin in enumerate(skins):
    c.setFillColor(HexColor(skin))
    c.rect(12 * mm, 30 * mm, W - 24 * mm, H - 50 * mm, stroke=0, fill=1)
    for k, (cx, cy) in enumerate([(58, 235), (150, 235), (58, 165), (150, 165), (58, 85)]):
        n += 1
        area = [2, 4, 7, 11, 16][(k + page) % 5]
        p = blob(area, 100 + n)
        path = c.beginPath()
        path.moveTo((cx + p[0][0]) * mm, (cy + p[0][1]) * mm)
        for q in p[1:]:
            path.lineTo((cx + q[0]) * mm, (cy + q[1]) * mm)
        path.close()
        c.setFillColor(HexColor("#9c2b2e"))
        c.drawPath(path, stroke=0, fill=1)
        c.setFillColor(HexColor("#ffffff" if page > 2 else "#14171f"))
        c.setFont("Helvetica", 9)
        c.drawString((cx - 8) * mm, (cy - 31) * mm, f"P{n:02d}")
        rows.append([f"P{n:02d}", page + 2, area, skin])
    marker(140 * mm, 72 * mm)
    ruler()
    c.showPage()
c.save()
with (ROOT / "docs/phantom-areas.csv").open("w", newline="") as f:
    csv.writer(f).writerows([["phantom", "page", "true_area_cm2", "background"], *rows])
print(out, n, "phantoms")
