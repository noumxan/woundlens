"""Review indicators R1-R5 (Table 5.1 of the interim report).

Pure functions over plain data: same input, same output, no database. Each
result names its rule, its inputs and why it was, or was not, raised.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

RULES_VERSION = "2026.12-2"
CONFIG = {
    "R1": {"weeks": 4, "min_reduction": 0.50, "basis": "Sheehan et al. (2003)"},
    "R2": {"max_increase": 0.10, "basis": "Exploratory engineering threshold"},
    "R3": {"basis": "Structured observation"},
    "R4": {"days": 14, "basis": "Service-design rule"},
    "R5": {"basis": "Goddard, Roudsari and Wyatt (2012); NWCSP (2021)"},
}
NOTICE = "Prompt for review only. Not a diagnosis. Thresholds are not clinically validated."


@dataclass(frozen=True)
class Visit:
    id: int
    taken_on: date
    area_cm2: float | None
    grade: str
    exudate: str


def _event(rule: str, state: str, title: str, text: str, inputs: dict, evidence: list[str]) -> dict:
    return {
        "rule": rule,
        "state": state,
        "title": title,
        "explanation": text,
        "inputs": inputs,
        "evidence": evidence,
        "basis": CONFIG[rule]["basis"],
        "rules_version": RULES_VERSION,
        "notice": NOTICE,
    }


def _problems(visits: list[Visit], pairs: list[dict]) -> list[str]:
    """R5: anything here downgrades an area rule to low confidence."""
    out = [f"Photo from {v.taken_on:%d %b} is grade C." for v in visits if v.grade == "C"]
    for p in pairs:
        if p["label"] == "not_comparable":
            out += [r["text"] for r in p["reasons"] if r["level"] == "not_comparable" and "grade C" not in r["text"]]
    return list(dict.fromkeys(out))


def evaluate(
    visits: list[Visit],
    pair: Callable[[int, int], dict],
    today: date,
    active: bool = True,
    grew: Callable[[int, int], bool] | None = None,
) -> list[dict]:
    """Indicators for the latest visit.

    `pair(a, b)` returns the comparability of two visits. `grew(a, b)` says
    whether growth is larger than measurement error; without it, it is assumed.
    """
    visits = sorted(visits, key=lambda v: v.taken_on)
    if not visits:
        return []
    out: list[dict] = []
    last = visits[-1]
    measured = [v for v in visits if v.area_cm2]
    # Compare with visits that can be trusted. A failed photo must not spoil the next one too.
    earlier = [v for v in measured if v is not last]
    earlier = [v for v in earlier if v.grade != "C"] or earlier

    if earlier and last.area_cm2:
        base = earlier[0]
        days = (last.taken_on - base.taken_on).days
        change = round(last.area_cm2 / base.area_cm2 - 1, 6)
        c = CONFIG["R1"]
        if days >= c["weeks"] * 7 and -change < c["min_reduction"]:
            bad = _problems([base, last], [pair(base.id, last.id)])
            out.append(
                _event(
                    "R1",
                    "low_confidence" if bad else "raised",
                    "Healing slower than expected",
                    f"Area went from {base.area_cm2:.1f} to {last.area_cm2:.1f} cm² in {days // 7} weeks ({change:+.0%}). A reduction of at least {c['min_reduction']:.0%} is expected by week {c['weeks']}.",
                    {
                        "baseline_cm2": round(base.area_cm2, 2),
                        "current_cm2": round(last.area_cm2, 2),
                        "change": round(change, 3),
                        "days": days,
                        "expected_reduction": c["min_reduction"],
                    },
                    bad,
                )
            )
    if earlier and last.area_cm2:
        prev = earlier[-1]
        change = round(last.area_cm2 / prev.area_cm2 - 1, 6)  # rounding stops 10% exactly reading as over 10%
        if change > CONFIG["R2"]["max_increase"]:
            bad = _problems([prev, last], [pair(prev.id, last.id)])
            if not bad and grew and not grew(prev.id, last.id):
                bad = ["The increase is within measurement error."]
            out.append(
                _event(
                    "R2",
                    "low_confidence" if bad else "raised",
                    "Wound area is up since the last visit",
                    f"Area went from {prev.area_cm2:.1f} cm² on {prev.taken_on:%d %b} (grade {prev.grade}) to {last.area_cm2:.1f} cm² on {last.taken_on:%d %b} (grade {last.grade}), {change:+.0%}.",
                    {
                        "previous_cm2": round(prev.area_cm2, 2),
                        "current_cm2": round(last.area_cm2, 2),
                        "change": round(change, 3),
                        "previous_grade": prev.grade,
                        "current_grade": last.grade,
                    },
                    bad,
                )
            )
    if len(visits) >= 2 and last.exudate == "heavy" and visits[-2].exudate != "heavy":
        out.append(
            _event(
                "R3",
                "raised",
                "Exudate is now heavy",
                f"Recorded as {visits[-2].exudate} on {visits[-2].taken_on:%d %b} and heavy on {last.taken_on:%d %b}.",
                {"previous": visits[-2].exudate, "current": "heavy"},
                [],
            )
        )
    gap = (today - last.taken_on).days
    if active and gap > CONFIG["R4"]["days"]:
        out.append(
            _event(
                "R4",
                "raised",
                "Assessment overdue",
                f"The last assessment was {gap} days ago. The limit is {CONFIG['R4']['days']} days.",
                {"days_since": gap, "limit": CONFIG["R4"]["days"]},
                [],
            )
        )
    return out
