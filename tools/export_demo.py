"""Exports fixtures for the landing page and offline demo from the real backend.  python tools/export_demo.py"""

import json
import os
import random
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
tmp = tempfile.mkdtemp()
os.environ["WOUNDLENS_DATABASE_URL"] = f"sqlite:///{tmp}/d.db"
os.environ["WOUNDLENS_STORAGE"] = f"{tmp}/images"

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import safety, seed, storage  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.evidence import measure, quality, segment  # noqa: E402
from app.evidence.phantom import make_scene, photograph  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Image  # noqa: E402

web = ROOT / "frontend"
img_dir = web / "public/demo"
shutil.rmtree(img_dir, ignore_errors=True)
img_dir.mkdir(parents=True)

with TestClient(app) as c:
    with SessionLocal() as s:
        seed.seed(s)
    t = c.post("/api/auth/login", data={"username": seed.USERS[0][0], "password": seed.PASSWORD}).json()["access_token"]
    get = lambda p: c.get(f"/api{p}", headers={"Authorization": f"Bearer {t}"}).json()  # noqa: E731
    patients = get("/patients")
    episodes = [get(f"/episodes/{e['id']}") for p in patients for e in p["episodes"]]
    with SessionLocal() as s:
        for e in episodes:
            for a in e["assessments"]:
                raw = storage.get(s, s.get(Image, a["image"]["id"]).sha256)
                im = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
                cv2.imwrite(str(img_dir / f"{a['image']['id']}.jpg"), im, [cv2.IMWRITE_JPEG_QUALITY, 84])
                a["image"]["url"] = f"./demo/{a['image']['id']}.jpg"
    options, models = get("/safety/options"), get("/models")
    nursing = get("/nursing/options")

samples = []
for name, shot in (
    ("Good photo", {}),
    ("Too blurred", {"blur_mm": 0.45}),
    ("Curled marker", {"marker_curl": 38.0}),
    ("Too dark", {"gain": 0.07}),
):
    sh = photograph(make_scene(5.2, 23, "dark", 0.22), **{"distance_mm": 170.0, "seed": 77, **shot})
    q, m = quality.assess(sh.image)
    f = f"sample-{len(samples)}.jpg"
    cv2.imwrite(str(img_dir / f), sh.image, [cv2.IMWRITE_JPEG_QUALITY, 84])
    k = measure.area_cm2(sh.wound_px, m.corners, sh.image.shape) / measure.polygon_area(sh.wound_px) if m else 0
    samples.append(
        {
            "name": name,
            "image": f"./demo/{f}",
            "cm2_per_px": k,
            "tap": segment.outline_at(sh.image, *sh.wound_px.mean(0), m.corners if m else None, q["grade"] != "C"),
            "analysis": {
                "width": sh.image.shape[1],
                "height": sh.image.shape[0],
                "quality": {x: q[x] for x in ("grade", "checks", "marker")},
                "suggestion": segment.suggest(sh.image, m.corners if m else None, q["grade"] != "C"),
            },
        }
    )

(web / "src/demo/fixtures.json").write_text(
    json.dumps(
        {"patients": patients, "episodes": episodes, "options": options, "nursing": nursing, "models": models, "samples": samples},
        separators=(",", ":"),
    )
)

rng, cases = random.Random(4), []
pick = lambda x: x if rng.random() < 0.8 else None  # noqa: E731
for _ in range(1500):
    v = {
        "resp_rate": pick(rng.randint(6, 32)),
        "spo2": pick(rng.randint(80, 100)),
        "on_oxygen": rng.random() < 0.2,
        "spo2_scale2": rng.random() < 0.2,
        "systolic": pick(rng.randint(80, 225)),
        "usual_systolic": pick(rng.randint(100, 170)) if rng.random() < 0.3 else None,
        "pulse": pick(rng.randint(36, 140)),
        "temp": pick(rng.randint(345, 398) / 10),
        "acvpu": pick(rng.choice("AAAAAC")),
    }
    signs = sorted(rng.sample(sorted(safety.ALL_SIGNS), rng.choice([0, 0, 1, 2, 3])))
    flags = sorted(rng.sample(sorted(safety.RED_FLAGS), rng.choice([0, 0, 0, 1, 2])))
    cases.append({"input": {**v, "signs": signs, "red_flags": flags}, "output": safety.review(signs, flags, v)})
(web / "src/demo/safety-cases.json").write_text(json.dumps({"options": options, "cases": cases}, separators=(",", ":")))
print(len(episodes), "episodes,", len(samples), "samples,", len(cases), "safety cases")
