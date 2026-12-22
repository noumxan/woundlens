"""The phone test: sample cards of known size, measured without storing anything."""

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.evidence import segment
from app.evidence.marker import detect

WEB = Path(__file__).resolve().parents[2] / "frontend"
CARDS = json.loads((WEB / "src/samples.json").read_text())
needs_model = pytest.mark.skipif(not segment.available("seg"), reason="no boundary model")


def card(n):
    return (WEB / f"public/samples/{n}.jpg").read_bytes()


def send(client, headers, n, **tap):
    return client.post(
        "/api/lab/analyse", params=tap, files={"photo": ("p.jpg", card(n), "image/jpeg")}, headers=headers
    )


@pytest.fixture
def nurse(client):
    r = client.post("/api/auth/demo?role=nurse").json()
    return {"Authorization": f"Bearer {r['access_token']}"}


@needs_model
@pytest.mark.parametrize("c", [CARDS[0], CARDS[1], CARDS[5]], ids=lambda c: f"card{c['id']}")
def test_a_tap_measures_a_card_of_known_size(client, nurse, c):
    r = send(client, nurse, c["id"], x=400, y=360).json()
    assert r["area"]["area_cm2"] == pytest.approx(c["area"], rel=0.12)
    assert r["area"]["area_low"] < r["area"]["area_cm2"] < r["area"]["area_high"]


@needs_model
@pytest.mark.parametrize("c", [c for c in CARDS if c["area"] == 0], ids=lambda c: f"card{c['id']}")
def test_scars_and_bruises_are_not_called_wounds(client, nurse, c):
    r = send(client, nurse, c["id"], x=400, y=375).json()
    # a very tight photo of the bruise gets an outline, but never a trusted one
    assert not r["suggestion"]["trusted"]
    if "scar" in c["kind"]:
        assert r["suggestion"]["polygon"] is None and r["area"] is None


def test_a_tap_outside_the_photo_is_refused(client, nurse):
    assert send(client, nurse, 1, x=5000, y=10).status_code == 422
    assert send(client, {}, 1).status_code == 401


def test_a_corrected_outline_is_measured_again(client, nurse):
    img = cv2.imdecode(np.frombuffer(card(1), np.uint8), 1)
    corners = detect(img).corners.tolist()
    # the cards are drawn at 8 pixels per mm, so an 80 px square is 1 cm²
    body = {
        "polygon": [[200, 200], [280, 200], [280, 280], [200, 280]],
        "corners": corners,
        "width": 960,
        "height": 720,
    }
    assert client.post("/api/lab/area", json=body, headers=nurse).json()["area_cm2"] == pytest.approx(1, rel=0.04)
    for bad in ({"polygon": [[0, 0], [90, 90], [90, 0], [0, 90]]}, {"corners": [[5, 5]] * 4}):
        assert client.post("/api/lab/area", json=body | bad, headers=nurse).status_code == 422
    assert client.post("/api/lab/area", json=body).status_code == 401
