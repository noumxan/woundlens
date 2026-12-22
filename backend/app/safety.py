"""Infection signs, sepsis red flags and NEWS2.

None of this looks at the photo: infection of the blood cannot be seen in a
picture. It turns what the nurse observes and measures into a prompt, using
published criteria, and says which observations are missing. A missing value
is never treated as normal.

Sources
  IWII (2022) Wound Infection in Clinical Practice, wound infection continuum.
  NICE NG253 (2025), risk criteria for community and custodial settings, people
    aged 16 or over who are not and have not recently been pregnant.
  Royal College of Physicians (2017) NEWS2.
"""

from __future__ import annotations

SIGNS = {
    "covert": {
        "hypergranulation": "Hypergranulation",
        "friable": "Bleeding, friable granulation",
        "pocketing": "Bridging or pocketing",
        "more_exudate": "Increasing exudate",
        "delayed": "Healing slower than expected",
    },
    "overt": {
        "erythema": "Redness at the edge",
        "warmth": "Local warmth",
        "swelling": "Swelling",
        "pus": "Purulent discharge",
        "breakdown": "Breakdown or enlargement",
        "new_pain": "New or increasing pain",
        "malodour": "Increasing smell",
    },
    "spreading": {
        "spreading_redness": "Redness spreading over 2 cm from the edge",
        "induration": "Extending hardness",
        "lymphangitis": "Red streaks (lymphangitis)",
        "crepitus": "Crackling under the skin (crepitus)",
        "satellite": "Satellite lesions",
    },
    "systemic": {"malaise": "Generally unwell or lethargic", "fever": "Fever", "appetite": "Loss of appetite"},
}
RED_FLAGS = {
    "altered_mental_state": ("high", "Altered mental state seen on examination"),
    "mottled": ("high", "Mottled or ashen skin"),
    "cyanosis": ("high", "Blue skin, lips or tongue"),
    "non_blanching_rash": ("high", "Rash that does not fade when pressed"),
    "no_urine_18h": ("high", "No urine for 18 hours or more"),
    "oxygen_need": ("high", "New need for 40% oxygen or more to keep saturation above 92% (88% in known COPD)"),
    "reported_confusion": ("moderate", "Patient or family report new altered behaviour or a sudden drop in function"),
    "low_urine_12h": ("moderate", "No urine for 12 to 18 hours"),
    "immunosuppressed": ("moderate", "Weakened immune system, including oral steroids"),
    "recent_surgery": ("moderate", "Surgery, trauma or invasive procedure in the last 6 weeks"),
    "new_arrhythmia": ("moderate", "New irregular heart rhythm"),
}
VITALS = {"resp_rate": (4, 60), "spo2": (50, 100), "systolic": (50, 260), "pulse": (20, 220), "temp": (30.0, 43.0)}
VITAL_NAMES = {
    "resp_rate": "breathing rate",
    "spo2": "oxygen saturation",
    "systolic": "systolic blood pressure",
    "pulse": "pulse",
    "temp": "temperature",
    "acvpu": "alertness",
}
ALL_SIGNS = {k for group in SIGNS.values() for k in group}


def infection(signs: list[str]) -> dict:
    """Highest IWII stage with at least one sign. Two or more local signs count as suspected (engineering choice)."""
    found = {stage: [label for k, label in group.items() if k in signs] for stage, group in SIGNS.items()}
    if found["systemic"]:
        stage = "systemic"
    elif found["spreading"]:
        stage = "spreading"
    elif len(found["overt"]) + len(found["covert"]) >= 2:
        stage = "local"
    else:
        stage = "none"
    return {"stage": stage, "found": [x for g in found.values() for x in g]}


def news2(v: dict) -> dict:
    """Aggregate NEWS2 score, or None with the list of what is missing."""
    need = ["resp_rate", "spo2", "systolic", "pulse", "temp", "acvpu"]
    missing = [VITAL_NAMES[k] for k in need if v.get(k) is None]
    oxygen = bool(v.get("on_oxygen"))

    def band(x, steps):  # steps: (upper limit inclusive, score)
        return next(s for limit, s in steps if x <= limit)

    parts = {}
    if v.get("resp_rate") is not None:
        parts["resp_rate"] = band(v["resp_rate"], [(8, 3), (11, 1), (20, 0), (24, 2), (999, 3)])
    if v.get("spo2") is not None:
        x = v["spo2"]
        if v.get("spo2_scale2"):  # only when a clinician has set a target of 88 to 92%
            parts["spo2"] = (
                band(x, [(83, 3), (85, 2), (87, 1), (92, 0), (94, 1), (96, 2), (100, 3)]) if oxygen or x <= 92 else 0
            )
        else:
            parts["spo2"] = band(x, [(91, 3), (93, 2), (95, 1), (100, 0)])
        parts["oxygen"] = 2 if oxygen else 0
    if v.get("systolic") is not None:
        parts["systolic"] = band(v["systolic"], [(90, 3), (100, 2), (110, 1), (219, 0), (999, 3)])
    if v.get("pulse") is not None:
        parts["pulse"] = band(v["pulse"], [(40, 3), (50, 1), (90, 0), (110, 1), (130, 2), (999, 3)])
    if v.get("temp") is not None:
        parts["temp"] = band(round(v["temp"], 1), [(35.0, 3), (36.0, 1), (38.0, 0), (39.0, 1), (99, 2)])
    if v.get("acvpu") is not None:
        parts["acvpu"] = 0 if v["acvpu"] == "A" else 3
    total = None if missing else sum(parts.values())
    return {
        "score": total,
        "parts": parts,
        "missing": missing,
        "single_red": any(p == 3 for p in parts.values()),
        "band": None if total is None else "high" if total >= 7 else "medium" if total >= 5 else "low",
    }


def sepsis_risk(v: dict, flags: list[str], signs: list[str]) -> dict:
    """NICE NG253 community criteria. Returns the level, what met it and what was not checked."""
    high, moderate = [], []
    for f in flags:
        level, label = RED_FLAGS[f]
        (high if level == "high" else moderate).append(label)
    if v.get("acvpu") not in (None, "A") and "altered_mental_state" not in flags:
        high.append("Not fully alert, or newly confused")
    p, r, s, t = (v.get(k) for k in ("pulse", "resp_rate", "systolic", "temp"))
    if p is not None:
        if p > 130:
            high.append(f"Pulse {p}, over 130")
        elif p >= 91:
            moderate.append(f"Pulse {p}, between 91 and 130")
    if r is not None:
        if r >= 25:
            high.append(f"Breathing rate {r}, 25 or more")
        elif r >= 21:
            moderate.append(f"Breathing rate {r}, between 21 and 24")
    if s is not None:
        usual = v.get("usual_systolic")
        if s <= 90:
            high.append(f"Systolic {s}, 90 or less")
        elif usual is not None and usual - s > 40:
            high.append(f"Systolic {s}, more than 40 below the usual {usual}")
        elif s <= 100:
            moderate.append(f"Systolic {s}, between 91 and 100")
    if t is not None and t < 36:
        moderate.append(f"Temperature {t:.1f}, under 36")
    if {"breakdown", "pus"} & set(signs):
        moderate.append("Wound breakdown or discharge")
    missing = [VITAL_NAMES[k] for k in ("resp_rate", "pulse", "systolic", "temp", "acvpu") if v.get(k) is None]
    level = "high" if high else "moderate" if moderate else "incomplete" if missing else "low"
    return {"level": level, "high": high, "moderate": moderate, "missing": missing}


def review(signs: list[str], flags: list[str], vitals: dict) -> dict:
    """Everything the visit screen needs, including whether infection is suspected at all."""
    inf = infection(signs)
    risk = sepsis_risk(vitals, flags, signs)
    score = news2(vitals)
    suspected = inf["stage"] != "none"
    if risk["level"] == "high":
        action, text = (
            "emergency",
            "Meets a NICE high-risk criterion. If sepsis is suspected, arrange emergency care now, usually by 999 ambulance.",
        )
    elif score["band"] in ("medium", "high") or (score["single_red"] and suspected):
        action, text = (
            "urgent",
            "Vital signs are in the NEWS2 urgent range. Get an urgent clinical review and follow your local deterioration pathway.",
        )
    elif suspected and risk["level"] == "moderate":
        action, text = (
            "urgent",
            "Possible infection with a NICE moderate to high-risk criterion. Needs a clinician today. If it cannot be diagnosed and treated safely at home, refer as an emergency.",
        )
    elif suspected and risk["missing"]:
        action, text = "complete", f"Possible infection. Record {', '.join(risk['missing'])} before you leave."
    elif suspected:
        action, text = "review", "Possible wound infection. Ask for a wound review and give safety-netting advice."
    elif inf["found"]:
        action, text = "none", "One possible sign recorded. Not enough on its own, so look again next visit."
    else:
        action, text = "none", "No infection signs recorded."
    return {
        "action": action,
        "text": text,
        "infection": inf,
        "sepsis": risk,
        "news2": score,
        "notice": "A prompt, not a diagnosis. It never rules sepsis out. If you are worried, escalate.",
    }
