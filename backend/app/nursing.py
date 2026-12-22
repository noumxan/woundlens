"""What a nurse records beside the photo, and the checks that follow from it.

Nothing here is guessed from the picture, and nothing chooses a treatment. Each
prompt names its source or says it is exploratory.

Sources
  NWCSP (2024) Leg Ulcer Recommendations: full assessment within 14 days, vascular
    reading before strong compression, urgent vascular referral below ABPI 0.5,
    full reassessment at 12 weeks.
  NICE NG19: refer an active diabetic foot problem within 1 working day.
  NPIAP PUSH Tool 3.0: pressure ulcers only.
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

WOUND_TYPES = {
    "unknown": "Not yet known",
    "venous_leg": "Venous leg ulcer",
    "arterial_leg": "Arterial leg ulcer",
    "mixed_leg": "Mixed leg ulcer",
    "diabetic_foot": "Diabetic foot ulcer",
    "pressure": "Pressure ulcer",
    "surgical": "Surgical wound",
    "trauma": "Injury",
    "skin_tear": "Skin tear",
    "moisture": "Moisture damage",
    "other": "Other",
}
LEG = {"venous_leg", "arterial_leg", "mixed_leg"}
FACTORS = {
    "diabetes": "Diabetes",
    "arterial_disease": "Poor circulation",
    "kidney_disease": "Kidney disease",
    "smoking": "Smoking",
    "low_mobility": "Limited mobility",
    "poor_nutrition": "Poor nutrition",
    "oedema": "Swollen legs",
    "steroids": "Steroids or weak immunity",
    "anaemia": "Anaemia",
    "neuropathy": "Loss of feeling",
    "incontinence": "Incontinence",
    "previous_ulcer": "Had an ulcer before",
}
ALLERGIES = {
    "adhesive": "Adhesive",
    "latex": "Latex",
    "iodine": "Iodine",
    "silver": "Silver",
    "honey": "Honey or bee products",
    "lanolin": "Lanolin",
}
DRESSINGS = {  # name, what it contains that people react to
    "low_adherent": ("Low-adherent", ()),
    "foam": ("Foam", ()),
    "foam_border": ("Foam with adhesive border", ("adhesive",)),
    "alginate": ("Alginate", ()),
    "gelling_fibre": ("Gelling fibre", ()),
    "hydrocolloid": ("Hydrocolloid", ("adhesive",)),
    "hydrogel": ("Hydrogel", ()),
    "superabsorbent": ("Superabsorbent", ()),
    "film": ("Film", ("adhesive",)),
    "silver": ("Silver", ("silver",)),
    "iodine": ("Iodine", ("iodine",)),
    "honey": ("Honey", ("honey",)),
    "negative_pressure": ("Negative pressure", ("adhesive",)),
}
COMPRESSION = {"none": "None", "mild": "Mild, up to 20 mmHg", "strong": "Strong, over 20 mmHg"}
TISSUES = {
    "necrotic": "Black or brown, dead",
    "slough": "Yellow, slough",
    "granulation": "Red, granulating",
    "epithelial": "Pink, new skin",
}
SKIN = {
    "healthy": "Healthy",
    "macerated": "White and soggy",
    "dry": "Dry or scaly",
    "excoriated": "Raw or scratched",
    "discoloured": "Darker or redder than usual",
    "callus": "Hard skin",
    "fragile": "Thin and fragile",
}
EDGES = {"attached": "Flat and attached", "rolled": "Rolled", "undermined": "Undermined", "callused": "Hard rim"}
ODOUR = {"none": "None", "slight": "Slight", "strong": "Strong"}
FLUID = {"clear": "Clear or straw", "bloody": "Bloody", "cloudy": "Cloudy", "pus": "Thick, like pus"}
ACTIONS = {
    "swab": "Swab taken",
    "refer_tvn": "Referred to tissue viability",
    "refer_vascular": "Referred to vascular",
    "refer_foot": "Referred to foot team",
    "refer_gp": "Told the GP",
    "refer_dietitian": "Referred to dietitian",
    "pain_relief": "Pain relief discussed",
    "advice": "Self-care advice given",
}
CATEGORIES = {"1": 1, "2": 2, "3": 3, "4": 4, "mucosal": 0}


def options() -> dict:
    return {
        "types": WOUND_TYPES,
        "factors": FACTORS,
        "allergies": ALLERGIES,
        "dressings": {k: v[0] for k, v in DRESSINGS.items()},
        "compression": COMPRESSION,
        "tissue": TISSUES,
        "skin": SKIN,
        "edges": EDGES,
        "odour": ODOUR,
        "fluid": FLUID,
        "actions": ACTIONS,
        "categories": list(CATEGORIES),
    }


def length_width_cm(outline_mm: np.ndarray) -> tuple[float, float]:
    """Longest line across the wound, then the widest line at a right angle to it."""
    p = np.asarray(outline_mm, float)
    d = p[:, None] - p[None]
    dist = np.hypot(d[..., 0], d[..., 1])
    i, j = np.unravel_index(dist.argmax(), dist.shape)
    axis = (p[j] - p[i]) / dist[i, j]
    across = p @ np.array([-axis[1], axis[0]])
    return round(float(dist[i, j]) / 10, 2), round(float(np.ptp(across)) / 10, 2)


def push(length: float, width: float, exudate: str, tissue: dict) -> dict | None:
    """PUSH 3.0, 0 (closed) to 17 (worst). Needs the tissue to have been recorded."""
    if not tissue:
        return None
    area = round(length * width, 1)
    size = next(i for i, limit in enumerate((0, 0.29, 0.6, 1.0, 2.0, 3.0, 4.0, 8.0, 12.0, 24.0, 1e9)) if area <= limit)
    fluid = ("none", "light", "moderate", "heavy").index(exudate)
    bed = next(
        (s for k, s in (("necrotic", 4), ("slough", 3), ("granulation", 2), ("epithelial", 1)) if tissue.get(k)), 0
    )
    return {"score": size + fluid + bed, "size": size, "exudate": fluid, "tissue": bed}


def _prompt(id: str, level: str, title: str, text: str, source: str) -> dict:
    return {"id": id, "level": level, "title": title, "text": text, "source": source}


def next_dressing(last_visit: date, plan: dict) -> date | None:
    days = plan.get("dressing_days")
    return last_visit + timedelta(days=days) if days else None


def prompts(profile: dict, started: date, visits: list[dict], today: date) -> list[dict]:
    """`visits` are oldest first: {on, exudate, pain, bed, care}. Most urgent first."""
    out: list[dict] = []
    kind, abpi = profile.get("type", "unknown"), profile.get("abpi")
    age = (today - started).days
    last = visits[-1] if visits else None
    care = (last or {}).get("care", {})
    done = {a for v in visits for a in v["care"].get("actions", [])}
    nwcsp, ng19 = "NWCSP (2024) leg ulcer recommendations", "NICE NG19"

    if kind == "diabetic_foot" and "refer_foot" not in done:
        out.append(
            _prompt(
                "foot_referral", "urgent", "Foot team referral not recorded",
                "An active diabetic foot problem should be referred within 1 working day.", ng19,
            )
        )  # fmt: skip
    if kind in LEG or (kind == "unknown" and profile.get("leg")):
        if abpi is not None and abpi < 0.5 and "refer_vascular" not in done:
            out.append(
                _prompt(
                    "vascular", "urgent", "Urgent vascular referral not recorded",
                    f"ABPI is {abpi:.2f}. Below 0.5 needs urgent referral to vascular services.", nwcsp,
                )
            )  # fmt: skip
        if care.get("compression") == "strong" and abpi is None:
            out.append(
                _prompt(
                    "compression_no_abpi", "urgent", "Strong compression, but no ABPI on record",
                    "Check the circulation reading before strong compression goes on.", nwcsp,
                )
            )  # fmt: skip
        if care.get("compression") in ("mild", "strong") and abpi is not None and abpi < 0.5:
            out.append(
                _prompt(
                    "compression_low_abpi", "urgent", "Compression recorded with a very low ABPI",
                    f"ABPI is {abpi:.2f}. Check this with a specialist today.", nwcsp,
                )
            )  # fmt: skip
        if abpi is None and age > 14:
            out.append(
                _prompt(
                    "full_assessment", "review", "Full assessment is overdue",
                    f"Day {age}. A leg ulcer should have a full assessment, with ABPI, within 14 days.", nwcsp,
                )
            )  # fmt: skip
        elif abpi is None:
            out.append(
                _prompt(
                    "full_assessment", "info", f"Full assessment due in {14 - age} days",
                    "No ABPI recorded yet.", nwcsp,
                )
            )  # fmt: skip
        if abpi is not None and {"diabetes", "kidney_disease"} & set(profile.get("factors", [])):
            out.append(
                _prompt(
                    "abpi_reliability", "info", "ABPI may read too high",
                    "Diabetes and kidney disease can stiffen arteries. Consider toe pressures.", nwcsp,
                )
            )  # fmt: skip
        if age >= 84 and profile.get("goal") != "comfort":
            out.append(
                _prompt(
                    "twelve_weeks", "review", "Open for 12 weeks or more",
                    f"Week {age // 7}. A full reassessment is due.", nwcsp,
                )
            )  # fmt: skip
    clash = [
        ALLERGIES[a] for d in care.get("dressings", []) for a in DRESSINGS[d][1] if a in profile.get("allergies", [])
    ]
    if clash:
        out.append(
            _prompt(
                "allergy", "urgent", f"Allergy: {', '.join(sorted(set(clash))).lower()}",
                "The dressing recorded at the last visit may contain it. Check before you reuse it.",
                "Record check",
            )
        )  # fmt: skip
    due = last and next_dressing(last["on"], profile)
    if due and due < today:
        out.append(
            _prompt(
                "dressing", "review", f"Dressing change {(today - due).days} days late",
                f"Planned every {profile['dressing_days']} days. It was due on {due:%d %b}.", "Care plan",
            )
        )  # fmt: skip
    if last and "macerated" in last["bed"].get("skin", []) and last["exudate"] in ("moderate", "heavy"):
        out.append(
            _prompt(
                "wet_skin", "review", "Skin is soggy and the wound is wet",
                "Review whether the dressing holds enough fluid and is changed often enough.", "Exploratory",
            )
        )  # fmt: skip
    pains = [v["pain"] for v in visits if v["pain"] is not None]
    if len(pains) > 1 and pains[-1] - pains[-2] >= 3:
        out.append(
            _prompt(
                "pain_up", "review", f"Pain went from {pains[-2]} to {pains[-1]}",
                "A clear rise can be an early sign of infection.", "Exploratory. New pain is an IWII sign",
            )
        )  # fmt: skip
    order = {"urgent": 0, "review": 1, "info": 2}
    return sorted(out, key=lambda x: order[x["level"]])


def patient_note(
    first_name: str, site: str, change: dict | None, size: tuple | None, due: date | None, action: str
) -> str:
    """A page for the patient in plain words. It never says more than the evidence does."""
    if change is None:
        progress = "We took a clear photo today so we can compare it next time."
        if size:
            progress += f" Your wound is about {size[0]:.1f} cm long and {size[1]:.1f} cm wide."
    else:
        progress = {
            "smaller": "Your wound is getting smaller. That is a good sign.",
            "larger": "Your wound is larger than last time. Your nurse will explain what happens next.",
            "uncertain": "Your wound is about the same as last time. Healing is often slow, and we will keep checking.",
        }[change["verdict"]]
    if action in ("emergency", "urgent"):
        progress += " Your nurse wants you to be seen quickly. Please follow their instructions today."
    return "\n\n".join(
        [
            f"Your wound today\n{first_name}, {site.lower()}",
            progress,
            f"Your next dressing change is planned for {due:%A %d %B}." if due else "Your nurse will tell you when your next visit is.",
            "Call your nurse or NHS 111 if you notice:\n"
            "- the skin around it getting hotter, more swollen, or a different colour\n"
            "- more pain, a bad smell, or thick fluid\n"
            "- the dressing leaking or coming off",
            "Call 999 or go to A&E if you:\n"
            "- feel confused, or your speech is slurred\n"
            "- have blue, grey, pale or blotchy skin, lips or tongue\n"
            "- find it hard to breathe\n"
            "- have a rash that does not fade when you press a glass on it",
            "This note comes from a research prototype and does not replace advice from your nurse.",
        ]
    )  # fmt: skip
