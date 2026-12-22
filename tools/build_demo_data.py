"""Rebuilds the demo snapshot by running the real pipeline.  python tools/build_demo_data.py"""

import json
import os
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
out = ROOT / "backend/app/demo"
shutil.rmtree(out / "photos", ignore_errors=True)
tmp = tempfile.mkdtemp()
os.environ["WOUNDLENS_DATABASE_URL"] = f"sqlite:///{tmp}/d.db"
os.environ["WOUNDLENS_STORAGE"] = f"{tmp}/images"

from sqlalchemy import select  # noqa: E402

from app import seed  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import Patient  # noqa: E402

Base.metadata.create_all(engine)
today, rows = date.today(), []
with SessionLocal() as db:
    seed.seed(db)
    for p in db.scalars(select(Patient).order_by(Patient.code)):
        e = p.episodes[0]
        visits = []
        for a in e.assessments:
            m = a.measurement
            visits.append(
                {
                    "days_ago": (today - a.taken_on).days,
                    **{
                        k: getattr(a, k)
                        for k in ("exudate", "pain", "signs", "red_flags", "vitals", "bed", "care", "ruler_length", "ruler_width")
                    },
                    "image": {k: getattr(a.image, k) for k in ("sha256", "dhash", "width", "height")},
                    "quality": {k: getattr(a.quality, k) for k in ("grade", "report", "suggestion")},
                    "measurement": m and {k: getattr(m, k) for k in ("polygon", "area_cm2", "method", "source")},
                }
            )
        rows.append(
            {
                "code": p.code,
                "name": p.name,
                "birth_year": p.birth_year,
                "site": e.site, "profile": e.profile,
                "started_days_ago": (today - e.started_on).days,
                "visits": visits,
            }
        )
shutil.copytree(f"{tmp}/images", out / "photos")
(out / "snapshot.json").write_text(json.dumps(rows, separators=(",", ":")))
print(len(rows), "patients,", sum(len(r["visits"]) for r in rows), "visits")
