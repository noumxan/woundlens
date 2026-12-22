from collections import Counter

from app import study


def test_design_is_counterbalanced():
    seen, first = Counter(), Counter()
    for n in range(1, 13):
        p = study.plan(f"P{n:02d}")
        assert len({t["id"] for t in p}) == 8
        traps = Counter(t["condition"] for t in p if next(x for x in study.T if x["id"] == t["id"])["trap"])
        assert traps == {"evidence": 2, "measurement": 2}
        seen.update((t["id"], t["condition"]) for t in p)
        first[p[0]["condition"]] += 1
    assert set(seen.values()) == {6} and first["evidence"] == first["measurement"] == 6


def test_measurement_view_hides_the_evidence_and_the_answer():
    for t in study.plan("P01"):
        assert "answer" not in t and "trap" not in t
        if t["condition"] == "measurement":
            assert t["why"] is None and set(t["points"][0]) == {"day", "area"}


def test_answers(client, auth):
    t = client.get("/api/study/P01").json()["tasks"][0]
    body = {
        "participant": "P01",
        "task": t["id"],
        "condition": t["condition"],
        "answer": "improving",
        "confidence": 4,
        "millis": 9000,
    }
    assert client.post("/api/study", json=body).status_code == 201
    assert client.post("/api/study", json=body).status_code == 409
    assert client.post("/api/study", json={**body, "task": "T2", "answer": "dunno"}).status_code == 422
    assert (
        client.post(
            "/api/study", json={**body, "condition": "measurement" if t["condition"] == "evidence" else "evidence"}
        ).status_code
        == 422
    )
    sus = {"participant": "P01", "task": "sus", "condition": "sus", "millis": 1}
    assert client.post("/api/study", json={**sus, "answer": "1,2"}).status_code == 422
    assert client.post("/api/study", json={**sus, "answer": ",".join("4" * 10)}).status_code == 201
    s = client.get("/api/study/P01").json()
    assert s["sus_done"] and sum(x["done"] for x in s["tasks"]) == 1
    assert client.get("/api/study/Bob").status_code == 422
    csv = client.get("/api/study-export.csv", headers=auth("admin")).text
    assert csv.count("P01") == 2
