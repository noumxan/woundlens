import pytest

from tests.conftest import jpeg


def test_health(client):
    assert client.get("/api/health").json()["ok"] is True


def test_login_rejects_wrong_password_and_unknown_user(client):
    for u in ("nurse@t", "ghost@t"):
        r = client.post("/api/auth/login", data={"username": u, "password": "no"})
        assert r.status_code == 401 and r.json()["detail"] == "Email or password is wrong."


@pytest.mark.parametrize(
    "path",
    [
        "/api/patients",
        "/api/episodes/1",
        "/api/audit",
        "/api/auth/me",
        "/api/compare/1/2",
        "/api/study-export.csv",
        "/api/episodes/1/summary.md",
    ],
)
def test_needs_sign_in(client, path):
    assert client.get(path).status_code == 401
    assert client.get(path, headers={"Authorization": "Bearer junk"}).status_code == 401


def test_roles(client, auth):
    assert client.get("/api/auth/me", headers=auth()).json()["role"] == "nurse"
    assert client.get("/api/audit", headers=auth("nurse")).status_code == 403
    assert (
        client.post(
            "/api/patients", json={"code": "WL-0009", "name": "Xx", "birth_year": 1950}, headers=auth("admin")
        ).status_code
        == 403
    )


def test_patient_rules(client, auth, episode):
    h = auth()
    assert (
        client.post("/api/patients", json={"code": "WL-0001", "name": "Dup", "birth_year": 1950}, headers=h).status_code
        == 409
    )
    assert (
        client.post("/api/patients", json={"code": "NHS123", "name": "Bad", "birth_year": 1950}, headers=h).status_code
        == 422
    )
    assert (
        client.post(
            "/api/patients/99/episodes", json={"site": "Leg", "started_on": "2026-10-01"}, headers=h
        ).status_code
        == 404
    )


def test_full_pathway(client, auth, add_visit, shoot, episode):
    """Improving wound, then a curled marker that fakes a big increase. It must not be raised."""
    h = auth()
    first = add_visit(shoot(8.0), "2026-10-01")
    assert first["assessment"]["measurement"]["area_cm2"] == pytest.approx(8, rel=0.05) and first["indicators"] == []
    add_visit(shoot(7.0), "2026-10-08")
    fake = add_visit(shoot(6.4, marker_curl=38), "2026-10-15")
    assert fake["assessment"]["measurement"]["area_cm2"] > 9
    assert [(f["rule"], f["state"]) for f in fake["indicators"]] == [("R2", "low_confidence")]
    ep = client.get(f"/api/episodes/{episode}", headers=h).json()
    assert [a["comparability"] and a["comparability"]["label"] for a in ep["assessments"]] == [
        None,
        "comparable",
        "not_comparable",
    ]
    ids = [a["id"] for a in ep["assessments"]]
    retake = add_visit(shoot(6.4), "2026-10-16")
    assert retake["indicators"] == []
    again = client.get(f"/api/episodes/{episode}", headers=h).json()["assessments"][-1]
    assert again["compared_with"] == ids[1] and again["comparability"]["label"] == "comparable"
    c = client.get(f"/api/compare/{ids[1]}/{ids[0]}", headers=h).json()
    assert c["earlier"]["id"] == ids[0] and c["change"] < 0
    row = client.get("/api/patients", headers=h).json()[0]["episodes"][0]
    assert row["visits"] == 4 and row["low_confidence"] == 0
    md = client.get(f"/api/episodes/{episode}/summary.md", headers=h).text
    assert "not comparable" in md and "## Review indicators" in md
    actions = {x["action"] for x in client.get("/api/audit", headers=auth("admin")).json()}
    assert {
        "login",
        "assessment_created",
        "boundary_saved",
        "photos_compared",
        "summary_exported",
        "episode_viewed",
    } <= actions


def test_image_links_are_signed(client, add_visit, shoot):
    url = add_visit(shoot(), "2026-10-01")["assessment"]["image"]["url"]
    r = client.get(url)
    assert r.status_code == 200 and r.content[:2] == b"\xff\xd8"
    assert client.get(url[:-4] + "0000").status_code == 403
    assert client.get("/api/images/1?exp=1&sig=x").status_code == 403


def test_upload_checks(client, auth, add_visit, shoot, episode):
    h, img = auth(), jpeg(shoot().image)
    post = lambda raw, day="2026-10-02", **d: (
        client.post(
            f"/api/episodes/{episode}/assessments",
            headers=h,
            files={"photo": ("a.jpg", raw)},
            data={"taken_on": day, "exudate": "light", "pain": 3, **d},
        ).status_code
    )  # noqa: E731
    assert post(b"<svg onload=alert(1)>") == 415
    assert post(b"\xff\xd8\xff" + b"0" * 50) == 422
    assert post(b"\xff\xd8\xff" + b"0" * (16 * 1024 * 1024)) == 413
    assert post(img, "2099-01-01") == 422
    assert post(img, pain=11) == 422
    assert post(img) == 201
    assert post(img) == 409


def test_boundary_errors(client, auth, add_visit, shoot):
    h = auth()
    a = add_visit(shoot(), "2026-10-01", trace=False)
    put = lambda i, p: client.put(f"/api/assessments/{i}/boundary", headers=h, json={"polygon": p})  # noqa: E731
    assert "crosses itself" in put(a["id"], [[0, 0], [100, 100], [100, 0], [0, 100]]).json()["detail"]
    assert put(999, [[0, 0], [100, 0], [0, 100]]).status_code == 404
    b = add_visit(shoot(blur_mm=1.6), "2026-10-02", trace=False)
    assert b["quality"]["grade"] == "C" and "Retake" in put(b["id"], [[0, 0], [100, 0], [0, 100]]).json()["detail"]


def test_compare_needs_the_same_wound(client, auth, add_visit, shoot, episode):
    h = auth()
    a = add_visit(shoot(), "2026-10-01", trace=False)
    e2 = client.post("/api/patients/1/episodes", json={"site": "Other", "started_on": "2026-10-01"}, headers=h).json()[
        "id"
    ]
    b = client.post(
        f"/api/episodes/{e2}/assessments",
        headers=h,
        files={"photo": ("a.jpg", jpeg(shoot().image))},
        data={"taken_on": "2026-10-02", "exudate": "none", "pain": 0},
    ).json()
    assert client.get(f"/api/compare/{a['id']}/{b['id']}", headers=h).status_code == 422


def test_lab_does_not_store_the_photo(client, auth, shoot):
    r = client.post("/api/lab/analyse", headers=auth(), files={"photo": ("a.jpg", jpeg(shoot().image))}).json()
    assert r["quality"]["grade"] == "A"
    assert client.get("/api/patients", headers=auth()).json() == []
    assert set(client.get("/api/models").json()) == {
        "seg",
        "boundary",
        "tap",
        "tissue",
        "quality",
        "phantom",
        "certainty",
        "expert",
    }
