"""SBAR handover (situation, background, assessment, recommendation) built only from recorded facts. No language model."""

from __future__ import annotations

from .models import Assessment


def build(a: Assessment, out: dict, flags: list[dict]) -> dict:
    p, s = a.episode.patient, out["safety"]
    first = next((x for x in a.episode.assessments if x.measurement), None)
    m = a.measurement
    size = (
        f"{m.area_cm2:.1f} cm² (photo grade {a.quality.grade})"
        if m
        else f"not measured (photo grade {a.quality.grade})"
    )
    trend = ""
    if m and first and first.id != a.id:
        change = m.area_cm2 / first.measurement.area_cm2 - 1
        trend = f" {change:+.0%} since {first.taken_on:%d %b}."
        if a.quality.grade == "C":
            trend += " Do not rely on this change: the photo failed the quality check."
    v = a.vitals
    given = [
        f"{n} {v[k]}{u}"
        for k, n, u in (
            ("resp_rate", "RR", ""),
            ("spo2", "SpO2", "%"),
            ("systolic", "systolic", ""),
            ("pulse", "pulse", ""),
            ("temp", "temp", "°C"),
            ("acvpu", "ACVPU", ""),
        )
        if v.get(k) is not None
    ]
    score = s["news2"]["score"]
    lines = {
        "situation": {
            "emergency": "Possible sepsis. ",
            "urgent": "Patient needs urgent review. ",
            "complete": "Possible wound infection, observations incomplete. ",
            "review": "Possible wound infection. ",
            "none": "Routine wound update. ",
        }[s["action"]]
        + f"{p.code}, {p.name}, {a.episode.site}, seen {a.taken_on:%d %b %Y}.",
        "background": f"Wound recorded since {a.episode.started_on:%d %b %Y}, {len(a.episode.assessments)} assessments.",
        "assessment": " ".join(
            x
            for x in (
                f"Area {size}.{trend}",
                f"Exudate {a.exudate}.",
                f"Pain {a.pain}/10." if a.pain is not None else "",
                f"Signs: {', '.join(s['infection']['found']).lower()}."
                if s["infection"]["found"]
                else "No infection signs recorded.",
                f"Red flags: {'; '.join(s['sepsis']['high'] + s['sepsis']['moderate'])}."
                if s["sepsis"]["high"] or s["sepsis"]["moderate"]
                else "",
                f"Observations: {', '.join(given)}." if given else "No vital signs recorded.",
                f"NEWS2 {score}." if score is not None else "NEWS2 not available, observations incomplete.",
            )
            if x
        ),
        "recommendation": " ".join(
            [s["text"] if s["action"] != "none" else "", *[f["title"] + "." for f in flags if f["state"] == "raised"]]
        ).strip()
        or "Continue the current plan.",
    }
    lines["text"] = "\n".join(f"{k[0].upper()}: {v}" for k, v in lines.items())
    return lines
