import io

import cv2
import numpy as np
import pytest
from PIL import Image

from tests.conftest import jpeg


def test_observations_and_handover(client, auth, add_visit, shoot):
    h = auth()
    aid = add_visit(shoot(), "2026-10-01")["assessment"]["id"]
    r = client.put(
        f"/api/assessments/{aid}/observations",
        headers=h,
        json={"signs": ["pus", "fever"], "resp_rate": 26, "pulse": 118, "ruler_length": 30, "ruler_width": 3},
    ).json()
    assert r["safety"]["action"] == "emergency" and [d["code"] for d in r["discrepancies"]] == ["D2"]
    s = client.get(f"/api/assessments/{aid}/handover", headers=h).json()
    assert (
        s["situation"].startswith("Possible sepsis")
        and "NEWS2 not available" in s["assessment"]
        and "999" in s["recommendation"]
    )
    assert client.put(f"/api/assessments/{aid}/observations", headers=h, json={"signs": ["magic"]}).status_code == 422
    assert client.put(f"/api/assessments/{aid}/observations", headers=h, json={"pulse": 900}).status_code == 422
    assert client.put(f"/api/assessments/{aid}/observations", headers=h, json={"red_flags": ["x"]}).status_code == 422
    assert "mottled" in client.get("/api/safety/options").json()["red_flags"]


def test_camera_date_and_reused_photo(client, auth, episode, shoot):
    h = auth()
    img = Image.open(io.BytesIO(jpeg(shoot().image)))
    ex = Image.Exif()
    ex[306] = "2026:09:20 10:00:00"
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=ex, quality=95)
    got = [
        client.post(
            f"/api/episodes/{episode}/assessments",
            headers=h,
            files={"photo": ("a.jpg", buf.getvalue())},
            data={"taken_on": d, "exudate": "light", "pain": 3},
        ).json()
        for d in ("2026-10-01", "2026-10-08")
    ]
    assert [d["code"] for d in got[0]["discrepancies"]] == ["D4"]
    assert [d["code"] for d in got[1]["discrepancies"]] == ["D3", "D4"]
    assert b"2026:09:20" not in client.get(got[0]["image"]["url"]).content  # EXIF is stripped


def test_glasses(client, auth, episode, add_visit, shoot):
    add_visit(shoot(9.0, seed=8), "2026-10-01")
    h = auth()
    code = client.post(f"/api/glass/sessions?episode_id={episode}", headers=h).json()["code"]
    assert client.get(f"/api/glass/{code}/view", headers={"X-Glass-Key": "guess"}).status_code == 401
    key = {"X-Glass-Key": client.post(f"/api/glass/{code}/claim").json()["key"]}
    assert client.post(f"/api/glass/{code}/claim").status_code == 409
    v = client.get(f"/api/glass/{code}/view", headers=key).json()
    assert v["code"] == "WL-0001" and v["last"]["area_cm2"] > 8 and v["current"] is None and "Test P." not in str(v)
    assert client.post(f"/api/glass/{code}/command?name=capture", headers=key).json()["ok"]
    assert client.post(f"/api/glass/{code}/command?name=rm", headers=key).status_code == 422
    p = client.get(f"/api/glass/{code}/phone", headers=h).json()
    assert p["paired"] and p["command"] == "capture"
    assert client.get(f"/api/glass/{code}/phone", headers=auth("specialist")).status_code == 403
    bad = client.post(
        f"/api/glass/{code}/photo", headers=key, files={"photo": ("a.jpg", jpeg(shoot(gain=0.05).image))}
    ).json()
    assert bad["stored"] is False and bad["problems"]
    good = client.post(
        f"/api/glass/{code}/photo", headers=key, files={"photo": ("a.jpg", jpeg(shoot(7.5).image))}
    ).json()
    assert good["stored"] and client.get(f"/api/glass/{code}/view", headers=key).json()["current"]["grade"] == "A"
    assert (
        client.post(
            f"/api/glass/{code}/photo", headers=key, files={"photo": ("a.jpg", jpeg(shoot(7.5).image))}
        ).status_code
        == 409
    )
    aid = client.get(f"/api/glass/{code}/phone", headers=h).json()["assessment_id"]
    assert client.post(f"/api/glass/{code}/link/{aid}", headers=h).json()["ok"]
    assert client.post(f"/api/glass/{code}/link/999", headers=h).status_code == 403
    assert client.post("/api/glass/ZZZZZZ/claim").status_code == 404
    assert client.post("/api/glass/sessions?episode_id=99", headers=h).status_code == 404


def test_emergency_reaches_the_glasses_and_stops_the_forecast(client, auth, episode, add_visit, shoot):
    h = auth()
    for cm2, day in ((9.0, "2026-10-01"), (8.0, "2026-10-08"), (7.0, "2026-10-15")):
        add_visit(shoot(cm2), day)
    assert client.get(f"/api/episodes/{episode}", headers=h).json()["forecast"]
    code = client.post(f"/api/glass/sessions?episode_id={episode}", headers=h).json()["code"]
    key = {"X-Glass-Key": client.post(f"/api/glass/{code}/claim").json()["key"]}
    aid = add_visit(shoot(12.0), "2026-10-22")["assessment"]["id"]
    client.post(f"/api/glass/{code}/link/{aid}", headers=h)
    client.put(f"/api/assessments/{aid}/observations", headers=h, json={"signs": ["fever"], "resp_rate": 26})
    assert client.get(f"/api/glass/{code}/view", headers=key).json()["current"]["action"] == "emergency"
    assert client.get(f"/api/episodes/{episode}", headers=h).json()["forecast"] is None


def test_tapping_the_wound_outlines_it(client, auth, add_visit, shoot):
    from app.evidence import segment

    if not segment.available("seg"):
        pytest.skip("no model installed")
    shot = shoot(10.0)
    a = add_visit(shot, "2026-11-01", trace=False)
    url = f"/api/assessments/{a['id']}/outline"
    x, y = shot.wound_px.mean(0)
    out = client.post(url, json={"x": float(x), "y": float(y)}, headers=auth()).json()
    truth, got = (np.zeros(shot.image.shape[:2], np.uint8) for _ in range(2))
    cv2.fillPoly(truth, [shot.wound_px.astype(np.int32)], 1)
    cv2.fillPoly(got, [np.array(out["polygon"], np.int32)], 1)
    assert segment._dice(truth > 0, got > 0) > 0.8
    mx, my = np.mean(a["quality"]["marker"]["corners"], axis=0)
    assert client.post(url, json={"x": mx, "y": my}, headers=auth()).json()["polygon"] is None, "tapped the marker"
    assert client.post(url, json={"x": 19000, "y": 1}, headers=auth()).status_code == 422


def test_a_visit_needs_a_pain_score_or_a_reason(client, auth, episode, shoot):
    """Found in user testing: two of five people sent a visit without one, and the app let them."""
    h, img = auth(), jpeg(shoot().image)

    def send(day, **d):
        return client.post(
            f"/api/episodes/{episode}/assessments",
            headers=h,
            data={"taken_on": day, "exudate": "light", **d},
            files={"photo": ("a.jpg", img, "image/jpeg")},
        )

    assert send("2026-10-02").status_code == 422
    assert send("2026-10-02", pain=4, pain_unable=True).status_code == 422
    for day, d, words in (
        ("2026-10-02", {"pain": 0}, "Pain 0/10."),
        ("2026-10-03", {"pain_unable": True}, "Patient could not give a pain score."),
    ):
        r = send(day, **d)
        assert r.status_code == 201, r.text
        assert words in client.get(f"/api/assessments/{r.json()['id']}/handover", headers=h).json()["assessment"]
