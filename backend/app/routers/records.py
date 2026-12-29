from __future__ import annotations

import io
from datetime import date, datetime

import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse, Response
from PIL import Image as PILImage
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import discrepancy, handover, nursing, safety, storage
from ..config import settings
from ..db import get_db
from ..evidence import measure, quality, segment
from ..evidence.compare import compare
from ..limits import hit, visitor
from ..models import (
    Assessment,
    Blob,
    Episode,
    GlassSession,
    Image,
    IndicatorEvent,
    Measurement,
    Patient,
    QualityReport,
    User,
)
from ..rules import RULES_VERSION
from ..schemas import (
    BoundaryIn,
    EpisodeIn,
    Exudate,
    Id,
    Notes,
    ObservationsIn,
    PastDate,
    PatientIn,
    ProfileIn,
    RecordIn,
    TapIn,
)
from ..security import audit, check_image_signature, current_user, require
from ..service import assessment_out, care_prompts, change_between, episode_out, indicators, reference

router = APIRouter(prefix="/api", tags=["records"])


def owned(db: Session, model, pk: int, user: User):
    """Fetches a record only if it belongs to the caller's workspace. Anything else looks like it does not exist."""
    row = db.get(model, pk)
    patient = {Patient: lambda r: r, Episode: lambda r: r.patient, Assessment: lambda r: r.episode.patient}[model]
    if row is None or patient(row).workspace_id != user.workspace_id:
        raise HTTPException(404, f"{model.__name__} not found.")
    return row


def decode_image(raw: bytes) -> np.ndarray:
    if len(raw) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"Photo is over {settings.max_upload_mb} MB.")
    if not (raw[:3] == b"\xff\xd8\xff" or raw[:8] == b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(415, "Upload a JPEG or PNG photo.")
    # a tiny file can unpack to gigabytes, so read the size from its header before opening it
    try:
        w, h = PILImage.open(io.BytesIO(raw), formats=("JPEG", "PNG")).size
    except PILImage.DecompressionBombError:
        w = h = 10**6
    except (OSError, ValueError, SyntaxError):
        raise HTTPException(422, "This photo cannot be read, or is too small.") from None
    if w * h > settings.max_megapixels * 1e6:
        raise HTTPException(413, f"Photo is over {settings.max_megapixels:.0f} megapixels. Use a smaller one.")
    try:
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:
        img = None
    if img is None or min(img.shape[:2]) < 200 or max(img.shape[:2]) > 12000:
        raise HTTPException(422, "This photo cannot be read, or is too small.")
    return img


def model_run(request: Request, db: Session = Depends(get_db)) -> None:
    """Running the models is the most expensive thing a caller can ask for, so it is limited by address."""
    hit(db, f"model:{visitor(request)}", settings.photos_per_visitor, 600)


def room_for(db: Session, user: User, size: int) -> None:
    """Keeps the public demo from filling the database."""
    if not user.workspace.demo:
        return
    stored = select(func.coalesce(func.sum(func.length(Blob.data)), 0))
    mine = (
        select(Image.sha256)
        .join(Assessment, Image.assessment_id == Assessment.id)
        .join(Episode)
        .join(Patient)
        .where(Patient.workspace_id == user.workspace_id)
    )
    mb = 1024 * 1024
    if db.scalar(stored.where(Blob.key.in_(mine))) + size > settings.demo_storage_mb * mb:
        raise HTTPException(413, "This demo workspace is full. Start a new one.")
    if db.scalar(stored) + size > settings.storage_mb * mb:
        raise HTTPException(503, "The demo is short of space. Try again tomorrow.")


def exif_date(raw: bytes) -> date | None:
    """Day the camera says the photo was taken. Read before the EXIF block is thrown away."""
    try:
        exif = PILImage.open(io.BytesIO(raw), formats=("JPEG", "PNG")).getexif()
        text = exif.get_ifd(0x8769).get(36867) or exif.get(306)
        return datetime.strptime(str(text)[:10], "%Y:%m:%d").date() if text else None
    except (OSError, ValueError, SyntaxError):
        return None


@router.get("/patients")
def patients(db: Session = Depends(get_db), user: User = Depends(current_user)):
    out = []
    for p in db.scalars(select(Patient).where(Patient.workspace_id == user.workspace_id).order_by(Patient.code)):
        eps = []
        for e in p.episodes:
            last = e.assessments[-1] if e.assessments else None
            flags = indicators(e, date.today())
            todo = care_prompts(e, date.today())
            eps.append(
                {
                    "id": e.id,
                    "site": e.site,
                    "active": e.active,
                    "visits": len(e.assessments),
                    "last_on": last and last.taken_on,
                    "last_grade": last and last.quality.grade,
                    "areas": [a.measurement and round(a.measurement.area_cm2, 2) for a in e.assessments],
                    "grades": [a.quality.grade for a in e.assessments],
                    "safety": safety.review(last.signs, last.red_flags, last.vitals)["action"] if last else "none",
                    "type": (e.profile or {}).get("type", "unknown"),
                    "care": [{k: x[k] for k in ("id", "level", "title")} for x in todo if x["level"] != "info"],
                    "next_dressing": last and nursing.next_dressing(last.taken_on, e.profile or {}),
                    "raised": sum(f["state"] == "raised" for f in flags),
                    "low_confidence": sum(f["state"] == "low_confidence" for f in flags),
                }
            )
        out.append({"id": p.id, "code": p.code, "name": p.name, "birth_year": p.birth_year, "episodes": eps})
    return out


@router.post("/patients", status_code=201)
def add_patient(body: PatientIn, db: Session = Depends(get_db), user: User = Depends(require("nurse", "specialist"))):
    p = Patient(workspace_id=user.workspace_id, **body.model_dump())
    db.add(p)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That patient code is already used.") from None
    audit(db, user, "patient_created", p.code)
    db.commit()
    return {"id": p.id, "code": p.code}


@router.post("/patients/{pid}/episodes", status_code=201)
def add_episode(
    pid: Id, body: EpisodeIn, db: Session = Depends(get_db), user: User = Depends(require("nurse", "specialist"))
):
    p = owned(db, Patient, pid, user)
    e = Episode(patient_id=p.id, **body.model_dump())
    db.add(e)
    db.flush()
    audit(db, user, "episode_created", f"episode:{e.id}", patient=p.code)
    db.commit()
    return {"id": e.id}


@router.get("/episodes/{eid}")
def episode(eid: Id, db: Session = Depends(get_db), user: User = Depends(current_user)):
    e = owned(db, Episode, eid, user)
    audit(db, user, "episode_viewed", f"episode:{eid}")
    db.commit()
    return episode_out(e, date.today())


@router.post("/episodes/{eid}/assessments", status_code=201, dependencies=[Depends(model_run)])
def add_assessment(
    eid: Id,
    photo: UploadFile = File(),
    taken_on: PastDate = Form(),
    camera_date: PastDate | None = Form(None),
    exudate: Exudate = Form(),
    pain: int | None = Form(None, ge=0, le=10),
    pain_unable: bool = Form(False),
    notes: Notes = Form(""),
    db: Session = Depends(get_db),
    user: User = Depends(require("nurse", "specialist")),
):
    e = owned(db, Episode, eid, user)
    if taken_on > date.today():
        raise HTTPException(422, "The assessment date is in the future.")
    # in user testing two of five people sent a visit with no pain score and never noticed
    if (pain is None) != pain_unable:
        raise HTTPException(422, "Record a pain score, or say the patient cannot give one.")
    raw = photo.file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    img = decode_image(raw)
    replace_failed(db, e, user, taken_on)
    a = store_assessment(db, e, user, img, taken_on, exudate, pain, notes, camera_date or exif_date(raw))
    a.pain_unable = pain_unable
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "There is already an assessment on that date.") from None
    audit(db, user, "assessment_created", f"assessment:{a.id}", grade=a.quality.grade, sha256=a.image.sha256)
    db.commit()
    return assessment_out(a)


def replace_failed(db: Session, e: Episode, user: User, taken_on: date) -> None:
    """A grade C photo nobody has measured can be retaken the same day. The audit log keeps its fingerprint."""
    old = next((a for a in e.assessments if a.taken_on == taken_on), None)
    if old is None or old.quality.grade != "C" or old.measurement or old.signs or old.red_flags or old.vitals:
        return
    audit(db, user, "failed_photo_replaced", f"assessment:{old.id}", sha256=old.image.sha256)
    db.execute(update(GlassSession).where(GlassSession.assessment_id == old.id).values(assessment_id=None))
    e.assessments.remove(old)
    db.flush()


def store_assessment(
    db: Session,
    e: Episode,
    user: User,
    img: np.ndarray,
    taken_on: date,
    exudate: str,
    pain: int | None,
    notes: str,
    camera_date: date | None = None,
) -> Assessment:
    """Re-encodes the photo, which also strips GPS and other EXIF data, then runs the evidence pipeline."""
    buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()
    room_for(db, user, len(buf))
    key = storage.put(db, buf)
    report, marker = quality.assess(img)
    hint = segment.suggest(img, marker.corners if marker else None, report["grade"] != "C")
    a = Assessment(
        episode=e,
        taken_on=taken_on,
        exudate=exudate,
        pain=pain,
        notes=notes,
        author=user,
        signs=[],
        red_flags=[],
        vitals={},
    )
    a.image = Image(
        sha256=key,
        width=img.shape[1],
        height=img.shape[0],
        dhash=discrepancy.photo_hash(img),
        exif_date=camera_date,
    )
    a.quality = QualityReport(grade=report["grade"], report=report, suggestion=hint)
    db.add(a)
    return a


@router.post("/assessments/{aid}/outline", dependencies=[Depends(model_run)])
def outline(aid: Id, tap: TapIn, db: Session = Depends(get_db), user: User = Depends(require("nurse", "specialist"))):
    """Outlines the wound under a tap. It is only a suggestion: nothing is measured until the nurse saves it."""
    a = owned(db, Assessment, aid, user)
    if tap.x > a.image.width or tap.y > a.image.height:
        raise HTTPException(422, "That point is outside the photo.")
    data = storage.get(db, a.image.sha256)
    if data is None:
        raise HTTPException(404, "Photo not found.")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    marker = a.quality.report["marker"]
    hide = np.float32(marker["corners"]) if marker else None
    out = segment.outline_at(img, tap.x, tap.y, hide, a.quality.grade != "C")
    if out is None:
        raise HTTPException(503, "The boundary model is not installed.")
    if out["trusted"] and not (a.quality.suggestion or {}).get("trusted"):
        a.quality.suggestion = out  # kept so later visits can be compared through the same model
    audit(db, user, "outline_suggested", f"assessment:{aid}", agreement=out["agreement"], trusted=out["trusted"])
    db.commit()
    return out


@router.put("/assessments/{aid}/boundary")
def set_boundary(
    aid: Id, body: BoundaryIn, db: Session = Depends(get_db), user: User = Depends(require("nurse", "specialist"))
):
    a = owned(db, Assessment, aid, user)
    apply_boundary(a, body.polygon, body.source)
    db.flush()
    db.expire(a.episode, ["assessments"])
    flags = indicators(a.episode, date.today(), upto=a)
    a.events = [IndicatorEvent(rule=f["rule"], state=f["state"], rules_version=RULES_VERSION, payload=f) for f in flags]
    audit(
        db,
        user,
        "boundary_saved",
        f"assessment:{aid}",
        area_cm2=round(a.measurement.area_cm2, 2),
        source=body.source,
        flags=[f"{f['rule']}:{f['state']}" for f in flags],
    )
    db.commit()
    return {"assessment": assessment_out(a), "indicators": flags}


def apply_boundary(a: Assessment, polygon: list, source: str) -> None:
    marker = a.quality.report["marker"]
    if marker is None:
        raise HTTPException(
            422, "No scale marker in this photo, so an area cannot be calculated. Retake it with the marker in view."
        )
    shape = (a.image.height, a.image.width)
    try:
        p = measure.validate(polygon, shape)
    except ValueError as err:
        raise HTTPException(422, str(err)) from None
    area = measure.area_cm2(p, np.array(marker["corners"]), shape)
    if a.measurement is None:
        a.measurement = Measurement(polygon=[], area_cm2=0, method="", source="")
    a.measurement.polygon, a.measurement.area_cm2 = p.round(1).tolist(), area
    a.measurement.method, a.measurement.source = measure.DEFAULT_METHOD, source


@router.put("/assessments/{aid}/observations")
def set_observations(
    aid: Id, body: ObservationsIn, db: Session = Depends(get_db), user: User = Depends(require("nurse", "specialist"))
):
    a = owned(db, Assessment, aid, user)
    a.signs, a.red_flags, a.vitals = body.signs, body.red_flags, body.vitals()
    a.ruler_length, a.ruler_width = body.ruler_length, body.ruler_width
    out = assessment_out(a)
    audit(
        db,
        user,
        "observations_saved",
        f"assessment:{aid}",
        prompt=out["safety"]["action"],
        news2=out["safety"]["news2"]["score"],
        discrepancies=[d["code"] for d in out["discrepancies"]],
    )
    db.commit()
    return out


@router.get("/nursing/options")
def nursing_options(_: User = Depends(current_user)):
    return nursing.options()


@router.put("/episodes/{eid}/profile")
def set_profile(
    eid: Id, body: ProfileIn, db: Session = Depends(get_db), user: User = Depends(require("nurse", "specialist"))
):
    e = owned(db, Episode, eid, user)
    before, after = (e.profile or {}).get("category"), body.category
    rank = nursing.CATEGORIES
    if before and after and 0 < rank[after] < rank[before]:
        raise HTTPException(422, f"A category {before} pressure ulcer stays category {before} as it heals.")
    e.profile = body.model_dump(mode="json")
    audit(db, user, "profile_saved", f"episode:{eid}", type=body.type)
    db.commit()
    return episode_out(e, date.today())


@router.put("/assessments/{aid}/record")
def set_record(
    aid: Id, body: RecordIn, db: Session = Depends(get_db), user: User = Depends(require("nurse", "specialist"))
):
    a = owned(db, Assessment, aid, user)
    a.bed, a.care = body.bed.model_dump(mode="json"), body.care.model_dump(mode="json")
    audit(db, user, "record_saved", f"assessment:{aid}", dressings=body.care.dressings, actions=body.care.actions)
    db.commit()
    return assessment_out(a)


@router.get("/assessments/{aid}/patient-note")
def patient_note(aid: Id, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """A page to hand to the patient, built only from what was recorded."""
    a = owned(db, Assessment, aid, user)
    e = a.episode
    prev = reference([x for x in e.assessments if x.taken_on < a.taken_on])
    out = assessment_out(a)
    m = out["measurement"]
    text = nursing.patient_note(
        e.patient.name.split()[0],
        e.site,
        change_between(prev, a),
        (m["length_cm"], m["width_cm"]) if m and a.quality.grade != "C" else None,
        nursing.next_dressing(a.taken_on, e.profile or {}),
        out["safety"]["action"],
    )
    audit(db, user, "patient_note_created", f"assessment:{aid}")
    db.commit()
    return {"text": text}


@router.get("/safety/options")
def safety_options():
    return {
        "signs": safety.SIGNS,
        "red_flags": {k: {"level": lv, "label": t} for k, (lv, t) in safety.RED_FLAGS.items()},
    }


@router.get("/assessments/{aid}/handover")
def sbar(aid: Id, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a = owned(db, Assessment, aid, user)
    audit(db, user, "handover_created", f"assessment:{aid}")
    db.commit()
    return handover.build(
        a, assessment_out(a), indicators(a.episode, date.today(), upto=a), care_prompts(a.episode, date.today())
    )


@router.get("/compare/{first}/{second}")
def compare_two(first: Id, second: Id, db: Session = Depends(get_db), user: User = Depends(current_user)):
    a, b = sorted((owned(db, Assessment, first, user), owned(db, Assessment, second, user)), key=lambda x: x.taken_on)
    if a.episode_id != b.episode_id:
        raise HTTPException(422, "Both photos must be of the same wound.")
    verdict = compare(a.quality.report, b.quality.report)
    change = b.measurement.area_cm2 / a.measurement.area_cm2 - 1 if a.measurement and b.measurement else None
    audit(db, user, "photos_compared", f"assessment:{a.id},{b.id}", label=verdict["label"])
    db.commit()
    return {"earlier": assessment_out(a), "later": assessment_out(b), "comparability": verdict, "change": change}


@router.get("/images/{iid}")
def image(iid: Id, exp: int, sig: str, db: Session = Depends(get_db)):
    check_image_signature(iid, exp, sig)
    row = db.get(Image, iid)
    data = storage.get(db, row.sha256) if row else None
    if data is None:
        raise HTTPException(404, "Photo not found.")
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=600"})


@router.get("/episodes/{eid}/summary.md", response_class=PlainTextResponse)
def summary(eid: Id, db: Session = Depends(get_db), user: User = Depends(current_user)):
    e = owned(db, Episode, eid, user)
    d = episode_out(e, date.today())
    lines = [
        f"# {d['patient']['code']} · {d['site']}",
        "",
        "Fictional record. Research prototype, not for clinical use.",
        "",
        "| Date | Area cm² | Photo grade | Compared with previous | Exudate | Pain |",
        "|---|---|---|---|---|---|",
    ]
    for a in d["assessments"]:
        m, c = a["measurement"], a["comparability"]
        lines.append(
            f"| {a['taken_on']} | {m['area_cm2'] if m else 'not measured'} | {a['quality']['grade']} | {c['label'].replace('_', ' ') if c else 'first visit'} | {a['exudate']} | {'' if a['pain'] is None else a['pain']} |"
        )
    lines += ["", "## Review indicators", ""]
    for f in d["indicators"] or []:
        lines.append(
            f"- **{f['rule']} {f['title']}** ({f['state'].replace('_', ' ')}). {f['explanation']} Basis: {f['basis']}. {' '.join(f['evidence'])}".rstrip()
        )
    if not d["indicators"]:
        lines.append("None.")
    audit(db, user, "summary_exported", f"episode:{eid}")
    db.commit()
    return "\n".join(lines) + "\n"
