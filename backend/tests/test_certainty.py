from datetime import date, timedelta

import numpy as np
import pytest
from sqlalchemy import text

from app import certainty
from app.db import SessionLocal
from app.evidence.coach import advise
from app.evidence.marker import detect
from tests.conftest import jpeg


def area(shot):
    return certainty.draws(shot.wound_px[::3].tolist(), detect(shot.image).corners.tolist(), shot.image.shape[:2])


def test_range_holds_the_true_area_and_is_repeatable(shoot):
    s = shoot(8.0)
    lo, hi = certainty.interval(area(s))
    assert lo < 8 < hi and hi - lo < 2.5
    assert np.array_equal(area(s), area(s))


def test_small_wounds_are_less_certain_in_relative_terms(shoot):
    width = lambda c: np.subtract(*certainty.interval(area(shoot(c)))[::-1]) / c
    assert width(2.0) > width(16.0)


def test_change_verdicts(shoot):
    before = area(shoot(8.0))
    assert certainty.change(before, area(shoot(5.0)))["verdict"] == "smaller"
    assert certainty.change(before, area(shoot(12.0)))["verdict"] == "larger"
    assert certainty.change(before, area(shoot(7.8, seed=4)))["verdict"] == "uncertain"


def test_edge_speed():
    r1, r2 = 20.0, 18.0  # a circle whose edge moves in 2 mm over two weeks
    a = lambda r: np.pi * r * r / 100
    assert certainty.edge_speed(a(r1), 2 * np.pi * r1, a(r2), 2 * np.pi * r2, 14) == pytest.approx(1.0, abs=0.01)
    assert certainty.edge_speed(1, 1, 1, 1, 0) is None


def test_forecast_needs_enough_history_and_recovers_the_trend():
    d0, rng = date(2026, 10, 1), np.random.default_rng(0)
    rows = [(d0 + timedelta(days=7 * i), 10 * 0.5**i * rng.normal(1, 0.03, 400)) for i in range(4)]
    assert certainty.forecast(rows[:2]) is None
    f = certainty.forecast(rows)
    assert f["halving_days"] == pytest.approx(7, abs=1) and f["p_shrinking"] > 0.99
    assert all(a <= b <= c for a, b, c in zip(f["low"], f["mid"], f["high"]))


def test_growth_within_error_is_not_raised(add_visit, shoot):
    add_visit(shoot(2.0), "2026-10-01")
    out = add_visit(shoot(2.24, seed=5), "2026-10-08")["indicators"]
    assert [(f["rule"], f["state"], f["evidence"]) for f in out] == [
        ("R2", "low_confidence", ["The increase is within measurement error."])
    ]


@pytest.mark.parametrize(
    "shot,tip",
    [
        ({}, "Good, hold it there"),
        ({"distance_mm": 340}, "Move closer"),
        ({"tilt": (26, 0)}, "Level the phone"),
        ({"gain": 0.12}, "Turn on more light"),
        ({"gain": 5.0}, "Too bright, block the glare"),
        ({"blur_mm": 0.4}, "Hold still"),
    ],
)
def test_coach(shoot, shot, tip):
    a = advise(shoot(**shot).image)
    assert a["tip"] == tip and a["ready"] == (not shot)


def test_coach_endpoint(client, auth, shoot):
    r = client.post("/api/lab/coach?scale=1", headers=auth(), files={"photo": ("f.jpg", jpeg(shoot().image))}).json()
    assert r["ready"] and len(r["marker"]) == 4
    blank = advise(np.zeros((300, 300, 3), np.uint8))
    assert blank["tip"] == "Turn on more light" and blank["marker"] is None


def test_audit_chain_catches_tampering(client, auth, episode):
    admin = auth("admin")
    ok = client.get("/api/audit/verify", headers=admin).json()
    assert ok["intact"] and ok["checked"] >= 4 and len(ok["head"]) == 64
    with SessionLocal() as s:
        s.execute(text("UPDATE audit_log SET target = 'WL-9999' WHERE id = 2"))
        s.commit()
    assert client.get("/api/audit/verify", headers=admin).json()["broken_at"] == 2
    with SessionLocal() as s:
        s.execute(text("UPDATE audit_log SET target = 'auth' WHERE id = 2"))
        s.execute(text("DELETE FROM audit_log WHERE id = 1"))
        s.commit()
    assert client.get("/api/audit/verify", headers=admin).json()["intact"] is False
