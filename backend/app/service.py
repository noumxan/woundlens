"""Glue between stored records, the evidence service and the rules."""

from __future__ import annotations

from datetime import date

from . import certainty, discrepancy, safety
from .evidence import segment
from .evidence.compare import compare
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

    return evaluate([visit(a) for a in rows], pair, today, ep.active and upto is None, certain)


def area_draws(a: Assessment):
    marker = a.quality.report["marker"]
    if not a.measurement or not marker:
        return None
    return certainty.draws(a.measurement.polygon, marker["corners"], (a.image.height, a.image.width))


def change_between(a: Assessment | None, b: Assessment) -> dict | None:
    """Certainty of the change, only for photos that can be compared."""
    if a is None or compare(a.quality.report, b.quality.report)["label"] == "not_comparable":
        return None
    da, db = area_draws(a), area_draws(b)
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
    return {**certainty.change(da, db), "edge_mm_per_week": speed}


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


def assessment_out(a: Assessment) -> dict:
    m = a.measurement
    return {
        "id": a.id,
        "episode_id": a.episode_id,
        "taken_on": a.taken_on,
        "exudate": a.exudate,
        "pain": a.pain,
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
        "safety": safety.review(a.signs, a.red_flags, a.vitals),
        "discrepancies": discrepancies(a),
        "measurement": m
        and {
            "polygon": m.polygon,
            "area_cm2": round(m.area_cm2, 2),
            "method": m.method,
            "source": m.source,
            **segment.area_range(m.area_cm2, m.source),
        },
    }


def reference(earlier: list[Assessment]) -> Assessment | None:
    """The visit to compare against: the latest one with a usable photo, or simply the latest if none is usable."""
    return next((a for a in reversed(earlier) if a.quality.grade != "C"), earlier[-1] if earlier else None)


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
        "assessments": items,
        "indicators": indicators(ep, today),
        # a certain increase breaks the trend, so there is nothing honest to carry forward
        "forecast": None
        if items and (items[-1]["change"] or {}).get("verdict") == "larger"
        else certainty.forecast([(a.taken_on, area_draws(a)) for a in usable]),
        "forecast_from": usable[-1].taken_on if usable else None,
    }
