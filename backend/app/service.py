"""Glue between stored records, the evidence service and the rules."""

from __future__ import annotations

from datetime import date

import numpy as np

from . import certainty, discrepancy, nursing, safety
from .evidence import segment
from .evidence.compare import compare
from .evidence.measure import to_mm
from .models import Assessment, Episode
from .rules import Visit, evaluate
from .security import sign_image


def visit(a: Assessment) -> Visit:
    return Visit(a.id, a.taken_on, a.measurement.area_cm2 if a.measurement else None, a.quality.grade, a.exudate)


def indicators(ep: Episode, today: date, upto: Assessment | None = None) -> list[dict]:
    rows = [a for a in ep.assessments if upto is None or a.taken_on <= upto.taken_on]
    by_id = {a.id: a for a in rows}

    def pair(x: int, y: int) -> dict:
        return compare(by_id[x].quality.report, by_id[y].quality.report)

    def certain(x: int, y: int) -> bool:
        c = change_between(by_id[x], by_id[y])
        return c is None or c["verdict"] == "larger"

    flags = evaluate([visit(a) for a in rows], pair, today, ep.active and upto is None, certain)
    if (ep.profile or {}).get("goal") == "comfort":  # healing is not the aim, so slow healing is not a warning
        flags = [f for f in flags if f["rule"] != "R1"]
    return flags


def area_draws(a: Assessment, polygon: list | None = None, people: bool = False):
    marker = a.quality.report["marker"]
    polygon = polygon or (a.measurement and a.measurement.polygon)
    if not polygon or not marker:
        return None
    return certainty.draws(polygon, marker["corners"], (a.image.height, a.image.width), people=people)


def tracer(a: Assessment) -> str:
    """Whose outline this is. A model outline that a nurse corrected counts as the nurse's."""
    return "model" if a.measurement.source == "model" else f"user:{a.author_id}"


def _model_outline(a: Assessment) -> list | None:
    s = a.quality.suggestion or {}
    return s.get("polygon") if s.get("trusted") else None


def change_between(a: Assessment | None, b: Assessment) -> dict | None:
    """Certainty of the change, only for photos that can be compared.

    Two people outline the same wound differently, by more than 10% most of the
    time. So the two visits are compared through one pair of eyes when possible:
    the same person's outlines, or the model's outline of both photos. If neither
    is available, the measured difference between people is added.
    """
    if a is None or compare(a.quality.report, b.quality.report)["label"] == "not_comparable":
        return None
    if not a.measurement or not b.measurement:
        return None
    outlines = [a.measurement.polygon, b.measurement.polygon]
    basis = "same_person" if tracer(a) == tracer(b) else "different_people"
    if tracer(a) == tracer(b) == "model":
        basis = "same_model"
    elif basis == "different_people" and _model_outline(a) and _model_outline(b):
        outlines, basis = [_model_outline(a), _model_outline(b)], "same_model"
    da, db = (area_draws(x, p, basis == "different_people") for x, p in zip((a, b), outlines))
    if da is None or db is None:
        return None
    perims = [
        certainty.perimeter_mm(
            x.measurement.polygon, x.quality.report["marker"]["corners"], (x.image.height, x.image.width)
        )
        for x in (a, b)
    ]
    speed = certainty.edge_speed(
        a.measurement.area_cm2, perims[0], b.measurement.area_cm2, perims[1], (b.taken_on - a.taken_on).days
    )
    return {**certainty.change(da, db), "edge_mm_per_week": speed, "basis": basis}


def discrepancies(a: Assessment) -> list[dict]:
    earlier = [x for x in a.episode.assessments if x.taken_on < a.taken_on]
    measured = [x for x in earlier if x.measurement]
    measured = [x for x in measured if x.quality.grade != "C"] or measured
    m = a.measurement
    return discrepancy.check(
        taken_on=a.taken_on,
        polygon=m and m.polygon,
        area_cm2=m and m.area_cm2,
        suggestion=a.quality.suggestion,
        shape=(a.image.height, a.image.width),
        ruler=(a.ruler_length, a.ruler_width) if a.ruler_length and a.ruler_width else None,
        exif_date=a.image.exif_date,
        photo=a.image.dhash,
        others=[{"hash": x.image.dhash, "label": f"{x.taken_on:%d %b}"} for x in earlier],
        previous={"area": measured[-1].measurement.area_cm2, "date": measured[-1].taken_on} if measured else None,
        exudate=a.exudate,
        signs=a.signs,
    )


def size_cm(a: Assessment) -> tuple[float, float] | None:
    marker = a.quality.report["marker"]
    if not a.measurement or not marker:
        return None
    mm = to_mm(np.asarray(a.measurement.polygon, float), marker["corners"], (a.image.height, a.image.width))
    return nursing.length_width_cm(mm)


def assessment_out(a: Assessment) -> dict:
    m = a.measurement
    size = size_cm(a)
    bed, care = a.bed or {}, a.care or {}
    pressure = (a.episode.profile or {}).get("type") == "pressure"
    return {
        "id": a.id,
        "episode_id": a.episode_id,
        "taken_on": a.taken_on,
        "exudate": a.exudate,
        "pain": a.pain,
        "pain_unable": a.pain_unable,
        "notes": a.notes,
        "author": a.author.name,
        "image": {"id": a.image.id, "url": sign_image(a.image.id), "width": a.image.width, "height": a.image.height},
        "quality": {k: a.quality.report[k] for k in ("grade", "checks", "marker")},
        "suggestion": a.quality.suggestion,
        "observations": {
            "signs": a.signs,
            "red_flags": a.red_flags,
            **a.vitals,
            "ruler_length": a.ruler_length,
            "ruler_width": a.ruler_width,
        },
        "bed": bed,
        "care": care,
        "push": nursing.push(*size, a.exudate, bed.get("tissue", {})) if size and pressure else None,
        "safety": safety.review(a.signs, a.red_flags, a.vitals),
        "discrepancies": discrepancies(a),
        "measurement": m
        and {
            "polygon": m.polygon,
            "area_cm2": round(m.area_cm2, 2),
            "length_cm": size and size[0],
            "width_cm": size and size[1],
            "method": m.method,
            "source": m.source,
            **segment.area_range(m.area_cm2, m.source),
        },
    }


def reference(earlier: list[Assessment]) -> Assessment | None:
    """The visit to compare against: the latest one with a usable photo, or simply the latest if none is usable."""
    return next((a for a in reversed(earlier) if a.quality.grade != "C"), earlier[-1] if earlier else None)


def care_prompts(ep: Episode, today: date) -> list[dict]:
    if not ep.active:
        return []
    rows = [
        {"on": a.taken_on, "exudate": a.exudate, "pain": a.pain, "bed": a.bed or {}, "care": a.care or {}}
        for a in ep.assessments
    ]
    return nursing.prompts(ep.profile or {}, ep.started_on, rows, today)


def episode_out(ep: Episode, today: date) -> dict:
    rows = ep.assessments
    items = [assessment_out(a) for a in rows]
    for i, item in enumerate(items):
        prev = reference(rows[:i])
        item["comparability"] = compare(prev.quality.report, rows[i].quality.report) if prev else None
        item["compared_with"] = prev.id if prev else None
        item["change"] = change_between(prev, rows[i])
        d = area_draws(rows[i])
        if d is not None and rows[i].quality.grade != "C":
            item["measurement"]["range90"] = certainty.interval(d)
    usable = [a for a in rows if a.quality.grade != "C" and a.measurement]
    return {
        "id": ep.id,
        "site": ep.site,
        "started_on": ep.started_on,
        "active": ep.active,
        "patient": {
            "id": ep.patient.id,
            "code": ep.patient.code,
            "name": ep.patient.name,
            "birth_year": ep.patient.birth_year,
        },
        "profile": ep.profile or {},
        "prompts": care_prompts(ep, today),
        "next_dressing": nursing.next_dressing(rows[-1].taken_on, ep.profile or {}) if rows else None,
        "assessments": items,
        "indicators": indicators(ep, today),
        # a certain increase breaks the trend, so there is nothing honest to carry forward
        "forecast": None
        if items and (items[-1]["change"] or {}).get("verdict") == "larger"
        else certainty.forecast([(a.taken_on, area_draws(a)) for a in usable]),
        "forecast_from": usable[-1].taken_on if usable else None,
    }
