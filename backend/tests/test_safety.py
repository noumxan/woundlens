from datetime import date

import pytest

from app import discrepancy, safety

OK = {"resp_rate": 16, "spo2": 97, "systolic": 125, "pulse": 75, "temp": 36.8, "acvpu": "A"}


@pytest.mark.parametrize(
    "key,cases",
    [
        ("resp_rate", {8: 3, 9: 1, 11: 1, 12: 0, 20: 0, 21: 2, 24: 2, 25: 3}),
        ("spo2", {91: 3, 92: 2, 93: 2, 94: 1, 95: 1, 96: 0}),
        ("systolic", {90: 3, 91: 2, 100: 2, 101: 1, 110: 1, 111: 0, 219: 0, 220: 3}),
        ("pulse", {40: 3, 41: 1, 50: 1, 51: 0, 90: 0, 91: 1, 110: 1, 111: 2, 130: 2, 131: 3}),
        ("temp", {35.0: 3, 35.1: 1, 36.0: 1, 36.1: 0, 38.0: 0, 38.1: 1, 39.0: 1, 39.1: 2}),
        ("acvpu", {"A": 0, "C": 3, "V": 3, "P": 3, "U": 3}),
    ],
)
def test_news2_every_band_edge(key, cases):
    for value, score in cases.items():
        assert safety.news2({**OK, key: value})["score"] == score, (key, value)


@pytest.mark.parametrize(
    "spo2,oxygen,score",
    [
        (83, False, 3),
        (85, False, 2),
        (87, False, 1),
        (90, False, 0),
        (96, False, 0),
        (92, True, 2),
        (93, True, 3),
        (95, True, 4),
        (97, True, 5),
    ],
)
def test_news2_scale_two(spo2, oxygen, score):
    assert safety.news2({**OK, "spo2": spo2, "on_oxygen": oxygen, "spo2_scale2": True})["score"] == score


def test_missing_observations_are_never_normal():
    n = safety.news2({"pulse": 70})
    assert n["score"] is None and n["band"] is None and "temperature" in n["missing"]
    assert safety.sepsis_risk({"pulse": 70}, [], [])["level"] == "incomplete"
    r = safety.review(["erythema", "warmth"], [], {"pulse": 70})
    assert r["action"] == "complete" and "breathing rate" in r["text"]


@pytest.mark.parametrize(
    "change,level",
    [
        ({"pulse": 130}, "moderate"),
        ({"pulse": 131}, "high"),
        ({"pulse": 90}, "low"),
        ({"resp_rate": 24}, "moderate"),
        ({"resp_rate": 25}, "high"),
        ({"systolic": 90}, "high"),
        ({"systolic": 91}, "moderate"),
        ({"systolic": 101}, "low"),
        ({"systolic": 110, "usual_systolic": 151}, "high"),
        ({"systolic": 110, "usual_systolic": 150}, "low"),
        ({"temp": 35.9}, "moderate"),
        ({"temp": 36.0}, "low"),
        ({"acvpu": "C"}, "high"),
    ],
)
def test_nice_community_thresholds(change, level):
    assert safety.sepsis_risk({**OK, **change}, [], [])["level"] == level


def test_every_red_flag_sets_its_level():
    for k, (level, label) in safety.RED_FLAGS.items():
        r = safety.sepsis_risk(OK, [k], [])
        assert r["level"] == level and label in r[level]


def test_infection_stages():
    assert safety.infection(["erythema"])["stage"] == "none"
    assert safety.infection(["erythema", "friable"])["stage"] == "local"
    assert safety.infection(["crepitus"])["stage"] == "spreading"
    assert safety.infection(["erythema", "crepitus", "fever"])["stage"] == "systemic"


def test_actions():
    act = lambda *a: safety.review(*a)["action"]  # noqa: E731
    assert act([], [], {}) == "none"
    assert act(["erythema", "warmth"], [], OK) == "review"
    assert act(["erythema", "warmth"], [], {**OK, "pulse": 95}) == "urgent"
    assert act([], ["mottled"], {}) == "emergency"  # fires even with no wound signs and nothing else recorded
    assert act([], [], {**OK, "resp_rate": 22, "pulse": 112, "temp": 38.5}) == "urgent"  # NEWS2 of 5
    assert "never rules sepsis out" in safety.review([], [], OK)["notice"]


SQ = [[10, 10], [60, 10], [60, 60], [10, 60]]


def codes(**kw):
    base = {
        "taken_on": date(2026, 12, 1),
        "polygon": SQ,
        "area_cm2": 8.0,
        "suggestion": None,
        "shape": (100, 100),
        "ruler": None,
        "exif_date": None,
        "photo": "0" * 64,
        "others": [],
        "previous": None,
        "exudate": "light",
        "signs": [],
    }
    return [d["code"] for d in discrepancy.check(**{**base, **kw})]


def test_discrepancies():
    assert codes() == []
    far = [[50, 50], [95, 50], [95, 95], [50, 95]]
    assert codes(suggestion={"polygon": far, "trusted": True}) == ["D1"]
    assert codes(suggestion={"polygon": far, "trusted": False}) == []  # an unsure model does not get to argue
    assert codes(ruler=(3.6, 2.9)) == [] and codes(ruler=(36, 2.9)) == ["D2"]
    assert (
        codes(others=[{"hash": "0" * 63 + "1", "label": "24 Nov"}]) == ["D3"]
        and codes(others=[{"hash": "f" * 64, "label": "x"}]) == []
    )
    assert codes(exif_date=date(2026, 11, 24)) == ["D4"] and codes(exif_date=date(2026, 12, 1)) == []
    assert (
        codes(previous={"area": 5.0, "date": date(2026, 11, 24)}) == ["D5"]
        and codes(previous={"area": 5.0, "date": date(2026, 11, 10)}) == []
    )
    assert codes(exudate="none", signs=["pus"]) == ["D6"]
