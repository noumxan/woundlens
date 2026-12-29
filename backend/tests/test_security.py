"""Attacks that once worked, or that must never work. Each one runs on every push."""

import json
import struct
import time
import zlib
from datetime import date, timedelta

import jwt
import pytest
from sqlalchemy import func, select

from app.config import Settings, settings
from app.db import SessionLocal
from app.main import app
from app.models import RateHit, RevokedToken

from .test_workspaces import jpg, start

JSON = {"Content-Type": "application/json"}


@pytest.fixture(autouse=True)
def still_clock(monkeypatch):
    """Counters reset on the clock, so hold it still or a test can straddle a reset."""
    monkeypatch.setattr("app.limits.time.time", lambda now=time.time(): now)


def png(w, h):
    """A black picture: a few KB on disk, w × h pixels once opened."""

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    z = zlib.compressobj(9)
    rows = b"".join(z.compress(bytes(1 + (w + 7) // 8)) for _ in range(h)) + z.flush()
    head = struct.pack(">IIBBBBB", w, h, 1, 0, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head) + chunk(b"IDAT", rows) + chunk(b"IEND", b"")


@pytest.fixture
def safe(client):
    """A client that reports a crash as a 500, the way a visitor would see it."""
    client._transport.raise_server_exceptions = False
    return client


def test_an_image_bomb_is_refused_before_it_is_opened(client, auth, monkeypatch):
    def opened(*_):
        raise AssertionError("the picture was unpacked")

    monkeypatch.setattr("app.routers.records.cv2.imdecode", opened)
    bomb = png(12000, 12000)
    assert len(bomb) < 100_000
    for size in (bomb, png(9000, 9000)):
        r = client.post("/api/lab/analyse", files={"photo": ("a.png", size)}, headers=auth())
        assert r.status_code == 413, r.text


@pytest.mark.parametrize(
    "method,path,kw",
    [
        ("GET", "/api/episodes/99999999999999999999", {}),
        ("GET", "/api/episodes/-1", {}),
        ("GET", "/api/images/1?exp=9999999999&sig=%C3%A9", {}),
        ("GET", "/api/images/9999999999999?exp=1&sig=a", {}),
        ("POST", "/api/glass/%00/claim", {}),
        ("POST", "/api/glass/sessions?episode_id=99999999999999", {}),
        ("POST", "/api/auth/login", {"data": {"username": "a\x00b", "password": "x"}}),
        ("POST", "/api/patients", {"json": {"code": "WL-1000", "name": "a\x00b", "birth_year": 1950}}),
        ("POST", "/api/patients", {"json": {"code": "WL-1000", "name": "    ", "birth_year": 1950}}),
        ("POST", "/api/patients", {"json": {"code": "WL-1000", "name": "Ann", "birth_year": 10**30}}),
        ("POST", "/api/patients/1/episodes", {"json": {"site": "Leg", "started_on": "9999-12-31"}}),
        ("POST", "/api/assessments/1/outline", {"content": '{"x":NaN,"y":1}', "headers": JSON}),
        ("PUT", "/api/assessments/1/boundary", {"content": '{"polygon":[[Infinity,1],[2,2],[3,1]]}', "headers": JSON}),
        (
            "POST",
            "/api/lab/area",
            {
                "json": {
                    "polygon": [[1, 1], [90, 1], [90, 90]],
                    "corners": [[1e308, 1], [2, 1e308], [3, 1], [1, 1]],
                    "width": 100,
                    "height": 100,
                }
            },
        ),
        ("GET", "/api/audit?limit=-1", {}),
        ("POST", "/api/lab/analyse", {"files": {"photo": ("a.jpg", b"\xff\xd8\xff" + b"0" * 99)}}),
    ],
)
def test_bad_input_is_refused_and_never_crashes(safe, auth, episode, method, path, kw):
    role = "admin" if "audit" in path else "nurse"
    kw = {**kw, "headers": {**auth(role), **kw.get("headers", {})}}
    r = safe.request(method, path, **kw)
    assert 400 <= r.status_code < 500, (r.status_code, r.text)


def test_errors_never_repeat_what_was_sent(client):
    r = client.post("/api/auth/login", data={"password": "my-real-password"})
    assert r.status_code == 422 and "my-real-password" not in r.text


def test_guessing_one_password_is_stopped(client):
    codes = [
        client.post("/api/auth/login", data={"username": "nurse@t", "password": "no"}).status_code for _ in range(9)
    ]
    assert codes == [401] * 8 + [429]


def test_guessing_across_many_accounts_is_stopped(client):
    for i in range(60):
        client.post("/api/auth/login", data={"username": f"u{i}@t", "password": "no"})
    r = client.post("/api/auth/login", data={"username": "u99@t", "password": "no"})
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


def test_a_stranger_cannot_lock_a_nurse_out(client, monkeypatch):
    monkeypatch.setattr(settings, "ip_header", "x-real-ip")
    for _ in range(70):
        client.post("/api/auth/login", data={"username": "nurse@t", "password": "no"}, headers={"X-Real-IP": "9.9.9.9"})
    r = client.post("/api/auth/login", data={"username": "nurse@t", "password": "pw"}, headers={"X-Real-IP": "8.8.8.8"})
    assert r.status_code == 200


def test_a_forged_address_does_not_reset_a_limit(client):
    """With no trusted proxy, address headers from the caller are ignored."""
    for i in range(9):
        r = client.post(
            "/api/auth/login",
            data={"username": "nurse@t", "password": "no"},
            headers={"X-Real-IP": f"1.1.1.{i}", "X-Forwarded-For": f"1.1.1.{i}"},
        )
    assert r.status_code == 429


def test_one_visitor_cannot_use_up_the_demo(client, monkeypatch):
    monkeypatch.setattr(settings, "ip_header", "x-real-ip")
    monkeypatch.setattr(settings, "demo_per_visitor", 2)
    a, b = {"X-Real-IP": "9.9.9.9"}, {"X-Real-IP": "8.8.8.8"}
    assert [client.post("/api/auth/demo", headers=a).status_code for _ in range(3)] == [201, 201, 429]
    assert client.post("/api/auth/demo", headers=b).status_code == 201


def test_one_ipv6_home_counts_once(client, monkeypatch):
    monkeypatch.setattr(settings, "ip_header", "x-real-ip")
    monkeypatch.setattr(settings, "demo_per_visitor", 1)
    codes = [client.post("/api/auth/demo", headers={"X-Real-IP": f"2001:db8::{i}"}).status_code for i in (1, 2)]
    assert codes == [201, 429]


def test_model_runs_are_limited_for_a_visitor_with_many_demos(client, monkeypatch, shoot):
    monkeypatch.setattr(settings, "photos_per_visitor", 1)
    codes = [
        client.post("/api/lab/analyse", files={"photo": jpg(shoot().image)}, headers=start(client)).status_code
        for _ in range(2)
    ]
    assert codes == [200, 429]


def test_a_demo_cannot_fill_the_database(client, monkeypatch, shoot):
    monkeypatch.setattr(settings, "storage_backend", "database")
    h, img = start(client), jpg(shoot().image)[1].getvalue()
    eid = client.get("/api/patients", headers=h).json()[0]["episodes"][0]["id"]

    def send(day):
        return client.post(
            f"/api/episodes/{eid}/assessments",
            data={"taken_on": str(date(1990, 1, 1) + timedelta(day)), "exudate": "none", "pain": 0},
            files={"photo": ("a.jpg", img, "image/jpeg")},
            headers=h,
        )

    assert send(0).status_code == 201
    monkeypatch.setattr(settings, "demo_storage_mb", 0)
    assert send(1).status_code == 413
    monkeypatch.setattr(settings, "demo_storage_mb", 30)
    monkeypatch.setattr(settings, "storage_mb", 0)
    assert send(2).status_code == 503


def test_glasses_codes_cannot_be_guessed(client):
    codes = [client.post(f"/api/glass/AAAA{i}{i}/claim").status_code for i in "BCDEFGHJKLMNPQRSTUVWX2"]
    assert codes[-1] == 429 and 200 not in codes


def test_a_request_flood_from_one_account_is_slowed(client, auth, monkeypatch):
    h = auth()
    codes = {client.get("/api/auth/me", headers=h).status_code for _ in range(410)}
    assert codes <= {200, 429}
    with SessionLocal() as db:
        assert db.scalar(select(func.max(RateHit.count))) > 1


def test_signing_out_kills_a_copied_token(client, auth):
    h, other = auth(), auth()
    assert client.post("/api/auth/logout", headers=h).status_code == 204
    assert client.get("/api/auth/me", headers=h).status_code == 401
    assert client.get("/api/auth/me", headers=other).status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(RevokedToken)) == 1


def test_forged_tokens_are_refused(client, auth):
    real = auth()["Authorization"].split()[1]
    claims = jwt.decode(real, options={"verify_signature": False})
    head, body, sig = real.split(".")
    forged = [
        jwt.encode(claims, "", algorithm="none"),
        jwt.encode(claims, "x" * 40, algorithm="HS256"),
        jwt.encode({**claims, "exp": 1}, settings.secret, algorithm="HS256"),
        jwt.encode({"sub": "1"}, settings.secret, algorithm="HS256"),
        jwt.encode({**claims, "ws": "other"}, settings.secret, algorithm="HS256"),
        f"{head}.{body}.",
        "",
    ]
    for t in forged:
        assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401, t


OPEN = {
    ("GET", "/api/health"),
    ("GET", "/api/models"),
    ("GET", "/api/safety/options"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/demo"),
    ("GET", "/api/images/{iid}"),  # needs a signature
    ("POST", "/api/glass/{code}/claim"),  # needs a one-time code
    ("GET", "/api/glass/{code}/view"),  # these three need the glasses key
    ("POST", "/api/glass/{code}/command"),
    ("POST", "/api/glass/{code}/photo"),
    ("GET", "/api/study/{participant}"),  # off on the public site
    ("POST", "/api/study"),
}


def test_every_other_route_needs_a_sign_in(client):
    """A new route fails here until it asks for a sign-in or is added above on purpose."""
    for path, methods in app.openapi()["paths"].items():
        for m in methods:
            if (m.upper(), path) in OPEN:
                continue
            url = path.format(**dict.fromkeys(("pid", "eid", "aid", "first", "second"), 1), code="ABCDEF")
            assert client.request(m, url).status_code == 401, (m, path)


def test_records_are_never_cached(client, auth):
    r = client.get("/api/patients", headers=auth())
    assert r.headers["cache-control"] == "no-store" and r.headers["x-content-type-options"] == "nosniff"


def test_a_huge_body_is_refused_by_its_length(client):
    assert client.post("/api/study", content=b"{}", headers={"Content-Length": str(10**9)}).status_code == 413


def test_a_short_secret_is_refused():
    with pytest.raises(ValueError, match="32 characters"):
        Settings(secret="secret")


def test_page_headers_block_framing_and_foreign_scripts():
    from pathlib import Path

    rules = json.loads((Path(__file__).resolve().parents[2] / "vercel.json").read_text())["headers"][0]["headers"]
    h = {x["key"]: x["value"] for x in rules}
    csp = {d.split()[0]: d.split()[1:] for d in h["Content-Security-Policy"].split("; ")}
    assert csp["script-src"] == ["'self'"] and csp["frame-ancestors"] == ["'none'"] and csp["object-src"] == ["'none'"]
    assert h["X-Frame-Options"] == "DENY" and "Strict-Transport-Security" in h
