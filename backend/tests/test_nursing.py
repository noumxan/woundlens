from datetime import date, timedelta

import numpy as np
import pytest

from app import certainty
from app import nursing as N

TODAY = date(2026, 12, 22)


def visit(days_ago=0, exudate="light", pain=None, bed=None, **care):
    return {"on": TODAY - timedelta(days=days_ago), "exudate": exudate, "pain": pain, "bed": bed or {}, "care": care}


def ids(profile, age=5, visits=None, today=TODAY):
    rows = [visit()] if visits is None else visits
    return [p["id"] for p in N.prompts(profile, TODAY - timedelta(days=age), rows, today)]


@pytest.mark.parametrize(
    "area,score", [((0, 0), 0), ((0.5, 0.5), 1), ((1, 0.6), 2), ((1, 1), 3), ((2, 1), 4), ((3, 1), 5), ((2, 2), 6), ((4, 2), 7), ((4, 3), 8), ((6, 4), 9), ((7, 5), 10)]
)  # fmt: skip
def test_push_size_bands(area, score):
    assert N.push(*area, "none", {"epithelial": 100})["size"] == score


def test_push_uses_the_worst_tissue_and_needs_one():
    assert N.push(4, 3, "moderate", {"granulation": 60, "slough": 30, "necrotic": 10}) == {
        "score": 14, "size": 8, "exudate": 2, "tissue": 4,
    }  # fmt: skip
    assert N.push(4, 3, "moderate", {}) is None


def test_length_and_width_ignore_rotation():
    box = np.array([[0, 0], [40, 0], [40, 20], [0, 20]], float)
    t = np.radians(33)
    turned = box @ np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    assert N.length_width_cm(box) == pytest.approx(N.length_width_cm(turned), abs=0.02)
    assert N.length_width_cm(box)[0] == pytest.approx(4.47, abs=0.01)  # the diagonal is the longest line


def test_leg_ulcer_assessment_window():
    leg = {"type": "venous_leg"}
    assert N.prompts(leg, TODAY - timedelta(days=14), [], TODAY)[0]["level"] == "info"
    assert N.prompts(leg, TODAY - timedelta(days=15), [], TODAY)[0]["level"] == "review"
    assert "full_assessment" not in ids({**leg, "abpi": 1.0}, 30)
    assert ids({"type": "pressure"}, 30) == []


def test_circulation_checks():
    leg = {"type": "mixed_leg"}
    assert "compression_no_abpi" in ids(leg, visits=[visit(compression="strong")])
    assert "compression_no_abpi" not in ids(leg, visits=[visit(compression="mild")])
    low = ids({**leg, "abpi": 0.49}, visits=[visit(compression="mild")])
    assert low[:2] == ["vascular", "compression_low_abpi"]
    assert "vascular" not in ids({**leg, "abpi": 0.5})
    assert "vascular" not in ids({**leg, "abpi": 0.4}, visits=[visit(actions=["refer_vascular"])])
    assert "abpi_reliability" in ids({**leg, "abpi": 1.2, "factors": ["diabetes"]})


def test_diabetic_foot_stays_until_referred():
    foot = {"type": "diabetic_foot"}
    assert ids(foot) == ["foot_referral"]
    assert ids(foot, visits=[visit(9, actions=["refer_foot"]), visit()]) == []


def test_twelve_weeks_but_not_for_comfort_care():
    leg = {"type": "venous_leg", "abpi": 1.0}
    assert "twelve_weeks" not in ids(leg, 83) and "twelve_weeks" in ids(leg, 84)
    assert "twelve_weeks" not in ids({**leg, "goal": "comfort"}, 84)


def test_allergy_dressing_skin_and_pain():
    assert ids({"allergies": ["iodine"]}, visits=[visit(dressings=["foam", "iodine"])]) == ["allergy"]
    assert ids({"allergies": ["iodine"]}, visits=[visit(dressings=["foam"])]) == []
    assert ids({"dressing_days": 3}, visits=[visit(3)]) == [] and ids({"dressing_days": 3}, visits=[visit(4)]) == [
        "dressing"
    ]
    assert ids({}, visits=[visit(exudate="heavy", bed={"skin": ["macerated"]})]) == ["wet_skin"]
    assert ids({}, visits=[visit(7, pain=2), visit(pain=5)]) == ["pain_up"]
    assert ids({}, visits=[visit(7, pain=2), visit(pain=4)]) == []


def test_every_prompt_names_a_source():
    got = N.prompts(
        {"type": "venous_leg", "abpi": 0.3, "factors": ["diabetes"], "allergies": ["adhesive"], "dressing_days": 1},
        TODAY - timedelta(days=100),
        [visit(20, pain=1), visit(9, "heavy", 6, {"skin": ["macerated"]}, compression="strong", dressings=["film"])],
        TODAY,
    )
    assert len(got) >= 7 and all(p["source"] and p["text"] for p in got)
    levels = [p["level"] for p in got]
    assert levels == sorted(levels, key=["urgent", "review", "info"].index)


def test_patient_note_is_honest_and_always_has_the_safety_net():
    for verdict, words in (("smaller", "getting smaller"), ("larger", "larger"), ("uncertain", "about the same")):
        t = N.patient_note("Joan", "Left leg", {"verdict": verdict}, (3, 2), None, "none")
        assert words in t and "999" in t and "111" in t
    t = N.patient_note("Joan", "Left leg", None, None, TODAY, "urgent")
    assert "smaller" not in t and "seen quickly" in t and "Tuesday 22 December" in t


def test_two_people_need_a_bigger_change(shoot):
    from app.evidence import quality

    s = shoot(8.0)
    _, m = quality.assess(s.image)
    args = (s.wound_px[::3].tolist(), m.corners.tolist(), s.image.shape[:2])
    one, two = certainty.draws(*args), certainty.draws(*args, people=True)
    assert np.ptp(np.quantile(two, [0.05, 0.95])) > 1.5 * np.ptp(np.quantile(one, [0.05, 0.95]))
    assert np.median(two) == pytest.approx(np.median(one), rel=0.05)


def test_profile_and_record_through_the_api(client, auth, add_visit, episode, shoot):
    h = auth()
    aid = add_visit(shoot(), "2026-10-01")["assessment"]["id"]
    put = lambda path, body: client.put(path, json=body, headers=h)  # noqa: E731
    e = put(
        f"/api/episodes/{episode}/profile",
        {"type": "pressure", "category": "3", "allergies": ["silver"], "dressing_days": 2},
    ).json()
    assert e["profile"]["category"] == "3" and e["next_dressing"] == "2026-10-03"
    assert put(f"/api/episodes/{episode}/profile", {"type": "pressure", "category": "2"}).status_code == 422, (
        "never downgraded"
    )
    assert put(f"/api/episodes/{episode}/profile", {"type": "venous_leg", "category": "2"}).status_code == 422
    body = {
        "bed": {"tissue": {"slough": 30, "granulation": 70}, "skin": ["healthy"], "depth_mm": 4},
        "care": {"dressings": ["silver"], "actions": ["swab"]},
    }
    a = put(f"/api/assessments/{aid}/record", body).json()
    assert a["push"]["tissue"] == 3 and a["measurement"]["length_cm"] >= a["measurement"]["width_cm"] > 0
    for bad in ({"tissue": {"slough": 30}}, {"tissue": {"gold": 100}}, {"skin": ["green"]}, {"depth_mm": 900}):
        assert put(f"/api/assessments/{aid}/record", {"bed": bad}).status_code == 422, bad
    sbar = client.get(f"/api/assessments/{aid}/handover", headers=h).json()["text"]
    assert "Pressure ulcer category 3" in sbar and "silver" in sbar and "Swab taken" in sbar.replace("swab", "Swab")
    assert "Allergy: silver" in sbar
    note = client.get(f"/api/assessments/{aid}/patient-note", headers=h).json()["text"]
    assert "Test" in note and "999" in note
    row = client.get("/api/patients", headers=h).json()[0]["episodes"][0]
    assert row["care"][0]["id"] == "allergy" and row["type"] == "pressure"


def test_model_and_nurse_are_compared_through_one_tracer(client, auth, episode, add_visit, shoot):
    from app.db import SessionLocal
    from app.models import Assessment

    first = add_visit(shoot(9.0), "2026-10-01")["assessment"]["id"]
    second = add_visit(shoot(6.0), "2026-10-08")["assessment"]["id"]
    read = lambda: client.get(f"/api/episodes/{episode}", headers=auth()).json()["assessments"][-1]["change"]  # noqa: E731
    assert read()["basis"] == "same_person"
    with SessionLocal() as db:
        for i in (first, second):
            q = db.get(Assessment, i).quality
            q.suggestion = {**(q.suggestion or {}), "trusted": False, "polygon": None}
        db.get(Assessment, second).measurement.source = "model"
        db.commit()
    apart = read()
    assert apart["basis"] == "different_people"
    with SessionLocal() as db:
        for i in (first, second):
            a = db.get(Assessment, i)
            a.quality.suggestion = {**a.quality.suggestion, "trusted": True, "polygon": a.measurement.polygon}
        db.commit()
    together = read()
    assert together["basis"] == "same_model" and together["high"] - together["low"] < apart["high"] - apart["low"]
