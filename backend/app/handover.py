"""SBAR handover (situation, background, assessment, recommendation) built only from recorded facts. No language model."""

from __future__ import annotations

from . import nursing
from .models import Assessment


def _low(s: str) -> str:
    return s[0].lower() + s[1:]


def build(a: Assessment, out: dict, flags: list[dict], care_prompts: list[dict] = ()) -> dict:
    profile, bed, care = a.episode.profile or {}, a.bed or {}, a.care or {}
    kind = nursing.WOUND_TYPES[profile.get("type", "unknown")]
    kind = "Wound, type not yet known" if profile.get("type", "unknown") == "unknown" else kind
    if profile.get("category"):
        kind += f" category {profile['category']}"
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
        "background": " ".join(
            x
            for x in (
                f"{kind}, recorded since {a.episode.started_on:%d %b %Y}, {len(a.episode.assessments)} assessments.",
                f"ABPI {profile['abpi']:.2f}." if profile.get("abpi") else "",
                f"Relevant: {', '.join(nursing.FACTORS[k] for k in profile['factors']).lower()}."
                if profile.get("factors")
                else "",
                f"Allergies: {', '.join(nursing.ALLERGIES[k] for k in profile['allergies']).lower()}."
                if profile.get("allergies")
                else "",
            )
            if x
        ),
        "assessment": " ".join(
            x
            for x in (
                f"Area {size}.{trend}",
                f"Exudate {a.exudate}.",
                f"Pain {a.pain}/10."
                if a.pain is not None
                else "Patient could not give a pain score."
                if a.pain_unable
                else "Pain not recorded.",
                f"Wound bed: {', '.join(f'{v}% {k}' for k, v in bed['tissue'].items())}." if bed.get("tissue") else "",
                f"Surrounding skin: {', '.join(nursing.SKIN[k] for k in bed['skin']).lower()}."
                if bed.get("skin")
                else "",
                f"Dressing: {', '.join(nursing.DRESSINGS[k][0] for k in care['dressings']).lower()}."
                if care.get("dressings")
                else "",
                f"Compression: {_low(nursing.COMPRESSION[care['compression']])}."
                if care.get("compression") not in (None, "none")
                else "",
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
            [
                s["text"] if s["action"] != "none" else "",
                *[x["title"] + "." for x in care_prompts if x["level"] != "info"],
                *[f["title"] + "." for f in flags if f["state"] == "raised"],
                f"Done today: {', '.join(nursing.ACTIONS[k] for k in care['actions']).lower()}."
                if care.get("actions")
                else "",
            ]
        ).strip()
        or "Continue the current plan.",
    }
    lines["text"] = "\n".join(f"{k[0].upper()}: {v}" for k, v in lines.items())
    return lines
