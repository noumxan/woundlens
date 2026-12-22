import os
import tempfile

_tmp = tempfile.mkdtemp()
os.environ.setdefault("WOUNDLENS_DATABASE_URL", f"sqlite:///{_tmp}/test.db")
os.environ["WOUNDLENS_STORAGE"] = f"{_tmp}/images"
os.environ["WOUNDLENS_SECRET"] = "test-secret-that-is-long-enough-for-hs256"

os.environ["WOUNDLENS_AUTO_MIGRATE"] = "false"  # tests build the tables themselves

import cv2
import pytest
from fastapi.testclient import TestClient

from app.db import Base, SessionLocal, engine
from app.evidence.phantom import make_scene, photograph
from app.main import app
from app.models import User, Workspace
from app.security import hasher

HASH = hasher.hash("pw")


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        for w in (Workspace(id="main", name="Main"), Workspace(id="other", name="Other")):
            s.add(w)
            s.flush()
            mail = "t" if w.id == "main" else "other"
            for r in ("nurse", "specialist", "admin"):
                s.add(User(workspace_id=w.id, email=f"{r}@{mail}", name=r.title(), role=r, password_hash=HASH))
        s.commit()
    with TestClient(app) as c:
        yield c


@pytest.fixture
def auth(client):
    def login(role="nurse", org="t"):
        t = client.post("/api/auth/login", data={"username": f"{role}@{org}", "password": "pw"}).json()["access_token"]
        return {"Authorization": f"Bearer {t}"}

    return login


@pytest.fixture
def episode(client, auth):
    h = auth()
    pid = client.post(
        "/api/patients", json={"code": "WL-0001", "name": "Test P.", "birth_year": 1950}, headers=h
    ).json()["id"]
    return client.post(
        f"/api/patients/{pid}/episodes", json={"site": "Left leg", "started_on": "2026-10-01"}, headers=h
    ).json()["id"]


@pytest.fixture(scope="session")
def shoot():
    def make(cm2=8.0, seed=3, tone="medium", **kw):
        return photograph(make_scene(cm2, seed, tone), **{"distance_mm": 170.0, **kw})

    return make


def jpeg(img):
    return cv2.imencode(".jpg", img)[1].tobytes()


@pytest.fixture
def add_visit(client, auth, episode):
    def add(shot, day, exudate="light", trace=True):
        h = auth()
        r = client.post(
            f"/api/episodes/{episode}/assessments",
            headers=h,
            files={"photo": ("a.jpg", jpeg(shot.image), "image/jpeg")},
            data={"taken_on": day, "exudate": exudate, "pain": 3},
        )
        assert r.status_code == 201, r.text
        a = r.json()
        if trace:
            r = client.put(
                f"/api/assessments/{a['id']}/boundary", headers=h, json={"polygon": shot.wound_px[::3].tolist()}
            )
            assert r.status_code == 200, r.text
            return r.json()
        return a

    return add
