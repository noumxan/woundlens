from datetime import date, timedelta

from app.rules import Visit, evaluate

D0 = date(2026, 10, 1)


def v(i, day, area, grade="A", ex="light"):
    return Visit(i, D0 + timedelta(days=day), area, grade, ex)


def ok(a, b):
    return {"label": "comparable", "reasons": []}


def bad(a, b):
    return {
        "label": "not_comparable",
        "reasons": [{"level": "not_comparable", "text": "Camera angle differs by 38 degrees."}],
    }


def run(visits, pair=ok, gap=1):
    return {e["rule"]: e for e in evaluate(visits, pair, visits[-1].taken_on + timedelta(days=gap))}


def test_nothing_to_say():
    assert evaluate([], ok, D0) == []
    assert run([v(1, 0, 8.0), v(2, 7, 7.0)]) == {}


def test_r1_needs_four_weeks_and_less_than_half():
    assert "R1" not in run([v(1, 0, 10), v(2, 27, 9.5)])
    assert run([v(1, 0, 10), v(2, 28, 5.1)])["R1"]["state"] == "raised"
    assert "R1" not in run([v(1, 0, 10), v(2, 28, 5.0)])


def test_r2_boundary():
    assert "R2" not in run([v(1, 0, 10), v(2, 7, 11.0)])
    e = run([v(1, 0, 10), v(2, 7, 11.2)])["R2"]
    assert e["state"] == "raised" and e["inputs"]["previous_cm2"] == 10


def test_r3_only_on_escalation():
    assert "R3" in run([v(1, 0, 8, ex="moderate"), v(2, 7, 7, ex="heavy")])
    assert "R3" not in run([v(1, 0, 8, ex="heavy"), v(2, 7, 7, ex="heavy")])


def test_r4_overdue():
    assert "R4" not in run([v(1, 0, 8)], gap=14)
    assert "R4" in run([v(1, 0, 8)], gap=15)
    assert evaluate([v(1, 0, 8)], ok, D0 + timedelta(days=60), active=False) == []


def test_r5_downgrades_area_rules_but_not_exudate():
    out = run([v(1, 0, 8), v(2, 30, 14, "C", "heavy")])
    assert out["R1"]["state"] == out["R2"]["state"] == "low_confidence" and out["R3"]["state"] == "raised"
    assert out["R2"]["evidence"] == ["Photo from 31 Oct is grade C."]
    out = run([v(1, 0, 8), v(2, 7, 14)], pair=bad)
    assert out["R2"]["state"] == "low_confidence" and "38 degrees" in out["R2"]["evidence"][0]


def test_unmeasured_latest_visit_raises_no_area_rule():
    assert run([v(1, 0, 8), v(2, 7, 14), v(3, 14, None, "C")]) == {}


def test_every_event_explains_itself():
    for e in run([v(1, 0, 8), v(2, 30, 14, ex="heavy")], gap=20).values():
        assert e["basis"] and e["explanation"] and e["inputs"] and "Not a diagnosis" in e["notice"]


def test_a_failed_photo_does_not_spoil_the_next_comparison():
    out = run([v(1, 0, 8), v(2, 7, 18, "C"), v(3, 14, 7.4)])
    assert out == {}
    e = run([v(1, 0, 8), v(2, 7, 18, "C"), v(3, 14, 9.5)])["R2"]
    assert e["state"] == "raised" and e["inputs"]["previous_cm2"] == 8
