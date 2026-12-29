"""Fills the database with fictional patients and rendered phantom photos.  python -m app.seed [--reset]"""

from __future__ import annotations

import sys
from datetime import date, timedelta

from sqlalchemy import select

from .config import SERVERLESS
from .db import Base, SessionLocal, engine
from .evidence.phantom import make_scene, photograph
from .models import Episode, Patient, User, Workspace
from .routers.records import apply_boundary, store_assessment
from .schemas import BedIn, CareIn, ProfileIn
from .security import hasher

PASSWORD = "woundlens-demo"
USERS = [
    ("maya@demo.woundlens", "Maya Patel", "nurse"),
    ("daniel@demo.woundlens", "Daniel Okafor", "specialist"),
    ("admin@demo.woundlens", "Demo Admin", "admin"),
]
GOOD = {"distance_mm": 170.0}
# (code, name, born, site, tone, seed, days since last visit, visits). visit = (day, true cm², slough, exudate, pain, shot)
CASES = [
    (
        "WL-0021",
        "Joan H.",
        1948,
        "Left lower leg",
        "light",
        11,
        3,
        [
            (0, 9.6, 0.45, "moderate", 5, {}),
            (8, 8.2, 0.38, "moderate", 4, {"tilt": (6, 4)}),
            (15, 6.9, 0.28, "light", 3, {"distance_mm": 185}),
            (22, 5.4, 0.2, "light", 3, {"gain": 0.85}),
            (29, 4.1, 0.1, "light", 2, {}),
        ],
    ),
    (
        "WL-0034",
        "Marcus T.",
        1959,
        "Right heel",
        "dark",
        23,
        2,
        [
            (0, 7.4, 0.4, "moderate", 4, {}),
            (7, 6.8, 0.35, "light", 4, {"tilt": (5, -6)}),
            (14, 6.1, 0.3, "light", 3, {}),
            (21, 5.6, 0.26, "light", 3, {"marker_curl": 38.0}),
        ],
    ),
    (
        "WL-0042",
        "Eileen B.",
        1941,
        "Sacrum",
        "medium",
        37,
        4,
        [
            (0, 11.2, 0.5, "moderate", 6, {}),
            (9, 10.9, 0.5, "moderate", 6, {}),
            (18, 10.1, 0.55, "moderate", 6, {"tilt": (10, 3)}),
            (30, 9.8, 0.6, "heavy", 7, {}),
        ],
    ),
    (
        "WL-0057",
        "Samuel A.",
        1966,
        "Left foot, plantar",
        "deep",
        41,
        19,
        [
            (0, 4.2, 0.3, "light", 2, {}),
            (7, 4.0, 0.28, "light", 2, {}),
            (14, 5.3, 0.4, "moderate", 4, {"distance_mm": 160}),
        ],
    ),
    (
        "WL-0063",
        "Priya N.",
        1972,
        "Right shin",
        "tan",
        53,
        1,
        [
            (0, 6.0, 0.3, "light", 3, {}),
            (8, 5.1, 0.25, "light", 2, {"blur_mm": 0.75}),
            (15, 5.6, 0.4, "moderate", 6, {}),
        ],
    ),
]

# extra observations, keyed by (patient, visit index)
OBS = {
    ("WL-0021", 4): {
        "vitals": {"resp_rate": 16, "spo2": 97, "systolic": 128, "pulse": 74, "temp": 36.6, "acvpu": "A"},
        "ruler": (2.7, 2.0),
    },
    ("WL-0042", 3): {
        "signs": ["erythema", "warmth", "more_exudate", "new_pain"],
        "vitals": {"pulse": 94, "temp": 37.4},
    },
    ("WL-0063", 2): {
        "signs": ["spreading_redness", "pus", "malaise", "fever"],
        "red_flags": ["reported_confusion"],
        "vitals": {"resp_rate": 25, "spo2": 94, "systolic": 98, "pulse": 112, "temp": 38.6, "acvpu": "A"},
    },
}

PROFILES = {
    "WL-0021": {
        "type": "venous_leg", "abpi": 1.02, "factors": ["oedema", "previous_ulcer"], "allergies": ["latex"],
        "dressing_days": 4,
    },
    "WL-0034": {"type": "pressure", "category": "3", "factors": ["low_mobility", "smoking"], "dressing_days": 3},
    "WL-0042": {
        "type": "pressure", "category": "3", "factors": ["incontinence", "low_mobility", "poor_nutrition"],
        "allergies": ["adhesive"], "dressing_days": 3,
    },
    "WL-0057": {"type": "diabetic_foot", "factors": ["diabetes", "neuropathy"], "dressing_days": 3},
    "WL-0063": {"type": "unknown", "leg": True, "factors": ["smoking"], "dressing_days": 2},
}  # fmt: skip
CARE = {
    "WL-0021": {"dressings": ["low_adherent", "gelling_fibre"], "compression": "strong", "actions": ["advice"]},
    "WL-0034": {"dressings": ["foam"], "actions": ["advice"]},
    "WL-0042": {"dressings": ["foam_border"], "actions": ["pain_relief"]},
    "WL-0057": {"dressings": ["low_adherent"]},
    "WL-0063": {"dressings": ["foam"], "compression": "mild"},
}
SKIN = {"WL-0021": ["dry"], "WL-0034": ["callus"], "WL-0042": ["macerated"], "WL-0057": ["callus"]}


def seed(db) -> None:
    team = Workspace(name="WoundLens demo team")
    db.add(team)
    db.flush()
    users = [
        User(workspace_id=team.id, email=e, name=n, role=r, password_hash=hasher.hash(PASSWORD)) for e, n, r in USERS
    ]
    db.add_all(users)
    for code, name, born, site, tone, sd, ago, visits in CASES:
        p = Patient(workspace_id=team.id, code=code, name=name, birth_year=born)
        start = date.today() - timedelta(days=ago + visits[-1][0])
        e = Episode(patient=p, site=site, started_on=start, profile=ProfileIn(**PROFILES[code]).model_dump(mode="json"))
        db.add(p)
        db.flush()
        for i, (day, cm2, slough, exudate, pain, shot) in enumerate(visits):
            sh = photograph(
                make_scene(cm2, sd, tone, slough), **{**GOOD, "roll": (i * 37 % 11) - 5, "seed": sd * 10 + i, **shot}
            )
            a = store_assessment(db, e, users[0], sh.image, start + timedelta(days=day), exudate, pain, "")
            step = max(1, len(sh.wound_px) // 48)
            if a.quality.report["marker"]:
                apply_boundary(a, sh.wound_px[::step].tolist(), "manual")
            obs = OBS.get((code, i), {})
            a.signs, a.red_flags, a.vitals = obs.get("signs", []), obs.get("red_flags", []), obs.get("vitals", {})
            s = round(slough * 100)
            bed = BedIn(
                tissue={"slough": s, "granulation": 100 - s}, skin=SKIN.get(code, ["healthy"]), edges="attached"
            )
            a.bed, a.care = bed.model_dump(mode="json"), CareIn(**CARE[code]).model_dump(mode="json")
            a.ruler_length, a.ruler_width = obs.get("ruler", (None, None))
            db.flush()
    db.commit()


if __name__ == "__main__":
    # these accounts have a password that is printed in the README, so they must never reach a public server
    if SERVERLESS or engine.url.host not in (None, "", "localhost", "127.0.0.1", "db"):
        sys.exit("Refused: demo accounts have a public password. Only seed a database on your own computer.")
    if "--reset" in sys.argv:
        Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        if s.scalar(select(User)):
            print("Already seeded. Use --reset to start again.")
        else:
            seed(s)
            print(f"Seeded {len(CASES)} fictional patients. Sign in as {USERS[0][0]} / {PASSWORD}")
