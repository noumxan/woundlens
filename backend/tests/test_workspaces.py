"""One organisation must never see another's records, and the public demo must stay contained."""

import io
from datetime import UTC, date, datetime, timedelta

import cv2
import pytest
from alembic import command
from sqlalchemy import create_engine, select, text

from app import demo, storage
from app.config import settings
from app.db import SessionLocal
from app.migrate import config
from app.models import AuditLog, Blob, Image, Patient, User, Workspace

FORM = {"taken_on": date.today().isoformat(), "exudate": "light", "pain": 3}


def start(client, role="nurse"):
    r = client.post(f"/api/auth/demo?role={role}")
    assert r.status_code == 201, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture
def visit(client, auth, episode, shoot):
    img = shoot().image
    r = client.post(f"/api/episodes/{episode}/assessments", data=FORM, files={"photo": jpg(img)}, headers=auth())
    return r.json()["id"]


def jpg(img):
    return ("p.jpg", io.BytesIO(cv2.imencode(".jpg", img)[1].tobytes()), "image/jpeg")


def test_other_workspace_gets_404_everywhere(client, auth, episode, visit, shoot):
    pid = client.get("/api/patients", headers=auth()).json()[0]["id"]
    img = shoot().image
    for role in ("nurse", "specialist", "admin"):
        h = auth(role, "other")
        assert client.get("/api/patients", headers=h).json() == []
        for path in (
            f"/api/episodes/{episode}",
            f"/api/episodes/{episode}/summary.md",
            f"/api/assessments/{visit}/handover",
            f"/api/assessments/{visit}/patient-note",
            f"/api/compare/{visit}/{visit}",
        ):
            assert client.get(path, headers=h).status_code == 404, path
    h = auth("nurse", "other")
    boundary = {"polygon": [[1, 1], [50, 1], [50, 50]], "source": "manual"}
    for method, path, kw in [
        ("post", f"/api/patients/{pid}/episodes", {"json": {"site": "Left leg", "started_on": "2026-10-01"}}),
        ("post", f"/api/episodes/{episode}/assessments", {"data": FORM, "files": {"photo": jpg(img)}}),
        ("post", f"/api/assessments/{visit}/outline", {"json": {"x": 5, "y": 5}}),
        ("put", f"/api/assessments/{visit}/boundary", {"json": boundary}),
        ("put", f"/api/assessments/{visit}/observations", {"json": {"signs": [], "red_flags": []}}),
        ("put", f"/api/episodes/{episode}/profile", {"json": {}}),
        ("put", f"/api/assessments/{visit}/record", {"json": {}}),
        ("post", f"/api/glass/sessions?episode_id={episode}", {}),
    ]:
        r = client.request(method, path, headers=h, **kw)
        assert r.status_code == 404, (path, r.status_code, r.text)
    code = client.post(f"/api/glass/sessions?episode_id={episode}", headers=auth()).json()["code"]
    assert client.post(f"/api/glass/{code}/link/{visit}", headers=h).status_code == 403


def test_every_record_route_was_covered():
    """Fails when a new route takes a record id, as a reminder to add it to the test above."""
    from app.main import app

    paths = {p for p in app.openapi()["paths"] if any(x in p for x in ("{pid}", "{eid}", "{aid}", "{first}"))}
    assert len(paths) == KNOWN, sorted(paths)


KNOWN = 13


def test_same_patient_code_in_two_workspaces(client, auth, episode):
    body = {"code": "WL-0001", "name": "Someone else", "birth_year": 1960}
    assert client.post("/api/patients", json=body, headers=auth("nurse", "other")).status_code == 201
    assert client.post("/api/patients", json=body, headers=auth()).status_code == 409


def test_audit_chains_are_separate(client, auth, episode):
    other = auth("admin", "other")
    log = client.get("/api/audit", headers=other).json()
    assert log and all(r["user"].endswith("@other") for r in log)
    assert client.get("/api/audit/verify", headers=other).json()["intact"]
    with SessionLocal() as db:
        row = db.scalar(select(AuditLog).where(AuditLog.workspace_id == "main"))
        row.action = "tampered"
        db.commit()
    assert client.get("/api/audit/verify", headers=other).json()["intact"]
    assert not client.get("/api/audit/verify", headers=auth("admin")).json()["intact"]


def test_token_from_another_workspace_is_refused(client, auth):
    h = auth()
    with SessionLocal() as db:
        db.scalar(select(User).where(User.email == "nurse@t")).workspace_id = "other"
        db.commit()
    assert client.get("/api/auth/me", headers=h).status_code == 401


def test_demo_workspaces_are_private_copies(client, shoot):
    a, b = start(client), start(client)
    pa, pb = (client.get("/api/patients", headers=h).json() for h in (a, b))
    assert len(pa) == len(pb) == 5 and {p["id"] for p in pa}.isdisjoint(p["id"] for p in pb)
    eid = pa[0]["episodes"][0]["id"]
    e = client.get(f"/api/episodes/{eid}", headers=a).json()
    assert client.get(e["assessments"][0]["image"]["url"]).content[:2] == b"\xff\xd8"
    assert client.get(f"/api/episodes/{eid}", headers=b).status_code == 404
    img = shoot().image
    r = client.post(f"/api/episodes/{eid}/assessments", data=FORM, files={"photo": jpg(img)}, headers=a)
    assert r.status_code == 201, r.text
    assert client.get("/api/study-export.csv", headers=start(client, "admin")).status_code == 403


def test_demo_accounts_have_no_password(client):
    mail = client.get("/api/auth/me", headers=start(client)).json()["email"]
    for pw in ("", "woundlens-demo", "!"):
        assert client.post("/api/auth/login", data={"username": mail, "password": pw or " "}).status_code == 401


def test_expired_demo_is_locked_then_deleted(client, auth, episode, shoot, monkeypatch):
    monkeypatch.setattr(settings, "storage_backend", "database")
    h = start(client)
    eid = client.get("/api/patients", headers=h).json()[0]["episodes"][0]["id"]
    img = shoot(seed=9).image
    client.post(f"/api/episodes/{eid}/assessments", data=FORM, files={"photo": jpg(img)}, headers=h)
    assert client.post(f"/api/glass/sessions?episode_id={eid}", headers=h).status_code < 300
    with SessionLocal() as db:
        assert db.scalars(select(Blob)).all()
        db.scalar(select(Workspace).where(Workspace.demo)).expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
    assert client.get("/api/patients", headers=h).status_code == 401
    with SessionLocal() as db:
        assert demo.purge(db) == 1
        db.commit()
        assert not db.scalars(select(Blob)).all()
        assert not db.scalars(select(Workspace).where(Workspace.demo)).all()
        assert [p.workspace_id for p in db.scalars(select(Patient))] == ["main"]


def test_purge_keeps_photos_someone_else_uses(client, monkeypatch):
    monkeypatch.setattr(settings, "storage_backend", "database")
    start(client), start(client)
    with SessionLocal() as db:
        key = storage.put(db, b"shared photo")
        spaces = db.scalars(select(Workspace).where(Workspace.demo)).all()
        for w in spaces:
            p = db.scalar(select(Patient).where(Patient.workspace_id == w.id))
            p.episodes[0].assessments[0].image.sha256 = key
        spaces[0].expires_at = datetime.now(UTC) - timedelta(minutes=1)
        db.commit()
        demo.purge(db)
        db.commit()
        assert db.scalar(select(Image).where(Image.sha256 == key)) and storage.get(db, key) == b"shared photo"


def test_demo_limits(client, monkeypatch):
    monkeypatch.setattr(settings, "demo_per_hour", 1)
    start(client)
    assert client.post("/api/auth/demo").status_code == 429
    monkeypatch.setattr(settings, "demo_enabled", False)
    assert client.post("/api/auth/demo").status_code == 404


def test_login_lockout(client):
    bad = {"username": "nurse@t", "password": "wrong"}
    codes = [client.post("/api/auth/login", data=bad).status_code for _ in range(9)]
    assert codes == [401] * 8 + [429]
    assert client.post("/api/auth/login", data={"username": "admin@t", "password": "pw"}).status_code == 200


def test_study_can_be_closed(client, monkeypatch):
    monkeypatch.setattr(settings, "study_enabled", False)
    assert client.get("/api/study/P01").status_code == 404


def test_failed_photo_can_be_retaken_same_day(client, auth, episode, shoot):
    img = shoot().image
    blank = img * 0 + 128
    url = f"/api/episodes/{episode}/assessments"
    first = client.post(url, data=FORM, files={"photo": jpg(blank)}, headers=auth()).json()
    assert first["quality"]["grade"] == "C"
    assert client.post(url, data=FORM, files={"photo": jpg(img)}, headers=auth()).status_code == 201
    e = client.get(f"/api/episodes/{episode}", headers=auth()).json()
    assert [a["quality"]["grade"] for a in e["assessments"]] == ["A"]
    log = client.get("/api/audit", headers=auth("admin")).json()
    assert any(r["action"] == "failed_photo_replaced" and r["detail"]["sha256"] for r in log)
    assert client.post(url, data=FORM, files={"photo": jpg(img)}, headers=auth()).status_code == 409


def test_migrations_match_the_models(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path}/m.db")
    with engine.begin() as c:
        command.upgrade(config(c), "head")
        command.check(config(c))
        command.downgrade(config(c), "base")
        assert {r[0] for r in c.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))} <= {
            "alembic_version"
        }


def test_signing_key_is_made_once(client, monkeypatch):
    from app import security

    monkeypatch.setattr(settings, "secret", "")
    security.signing_key.cache_clear()
    one = security.signing_key()
    security.signing_key.cache_clear()
    assert len(one) == 64 and security.signing_key() == one
    security.signing_key.cache_clear()
