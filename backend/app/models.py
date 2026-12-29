"""Patient -> Episode -> Assessment -> {Image, Measurement, QualityReport, IndicatorEvent}."""

import secrets
from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now() -> datetime:
    return datetime.now(UTC)


class AppSecret(Base):
    """The signing key, when none is configured. One row, shared by every server."""

    __tablename__ = "app_secret"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[str] = mapped_column(String(64))


class RateHit(Base):
    """How often one caller did one thing in the current window. Keys are hashed, so no address is kept."""

    __tablename__ = "rate_hits"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    start: Mapped[int] = mapped_column(BigInteger)
    ends: Mapped[int] = mapped_column(BigInteger, index=True)
    count: Mapped[int] = mapped_column(BigInteger)


class RevokedToken(Base):
    """A session that was signed out before it ran out."""

    __tablename__ = "revoked_tokens"
    jti: Mapped[str] = mapped_column(String(32), primary_key=True)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Blob(Base):
    """A photo kept in the database, named by its own SHA-256."""

    __tablename__ = "blobs"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)


class Workspace(Base):
    """One organisation. Nothing in one workspace can be reached from another."""

    __tablename__ = "workspaces"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: secrets.token_hex(16))
    name: Mapped[str] = mapped_column(String(80))
    demo: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(20))  # nurse | specialist | admin
    password_hash: Mapped[str] = mapped_column(String(200))
    workspace: Mapped[Workspace] = relationship()


class Patient(Base):
    __tablename__ = "patients"
    __table_args__ = (UniqueConstraint("workspace_id", "code"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(80))
    birth_year: Mapped[int] = mapped_column(Integer)
    episodes: Mapped[list["Episode"]] = relationship(back_populates="patient", cascade="all, delete-orphan")


class Episode(Base):
    __tablename__ = "episodes"
    id: Mapped[int] = mapped_column(primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"), index=True)
    site: Mapped[str] = mapped_column(String(80))
    started_on: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(default=True)
    profile: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")  # wound type, risks, plan
    patient: Mapped[Patient] = relationship(back_populates="episodes")
    assessments: Mapped[list["Assessment"]] = relationship(
        back_populates="episode", cascade="all, delete-orphan", order_by="Assessment.taken_on"
    )


class Assessment(Base):
    __tablename__ = "assessments"
    __table_args__ = (UniqueConstraint("episode_id", "taken_on"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id"), index=True)
    taken_on: Mapped[date] = mapped_column(Date)
    exudate: Mapped[str] = mapped_column(String(12))  # none | light | moderate | heavy
    pain: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pain_unable: Mapped[bool] = mapped_column(default=False, server_default=false())
    notes: Mapped[str] = mapped_column(Text, default="")
    signs: Mapped[list] = mapped_column(JSON, default=list)
    red_flags: Mapped[list] = mapped_column(JSON, default=list)
    vitals: Mapped[dict] = mapped_column(JSON, default=dict)
    bed: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")  # tissue, edge, skin, depth, smell
    care: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")  # dressings, compression, actions
    ruler_length: Mapped[float | None] = mapped_column(Float, nullable=True)
    ruler_width: Mapped[float | None] = mapped_column(Float, nullable=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    episode: Mapped[Episode] = relationship(back_populates="assessments")
    author: Mapped[User] = relationship()
    image: Mapped["Image"] = relationship(back_populates="assessment", cascade="all, delete-orphan", uselist=False)
    quality: Mapped["QualityReport"] = relationship(cascade="all, delete-orphan", uselist=False)
    measurement: Mapped["Measurement | None"] = relationship(cascade="all, delete-orphan", uselist=False)
    events: Mapped[list["IndicatorEvent"]] = relationship(cascade="all, delete-orphan")


class Image(Base):
    __tablename__ = "images"
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id"), unique=True)
    sha256: Mapped[str] = mapped_column(String(64), index=True)  # also the key in app/storage.py
    dhash: Mapped[str] = mapped_column(String(64), default="")
    exif_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    assessment: Mapped[Assessment] = relationship(back_populates="image")


class QualityReport(Base):
    __tablename__ = "quality_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id"), unique=True)
    grade: Mapped[str] = mapped_column(String(1))
    report: Mapped[dict] = mapped_column(JSON)
    suggestion: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Measurement(Base):
    __tablename__ = "measurements"
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id"), unique=True)
    polygon: Mapped[list] = mapped_column(JSON)
    area_cm2: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(20))  # manual | model | model_edited


class IndicatorEvent(Base):
    __tablename__ = "indicator_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("assessments.id"), index=True)
    rule: Mapped[str] = mapped_column(String(4))
    state: Mapped[str] = mapped_column(String(16))
    rules_version: Mapped[str] = mapped_column(String(20))
    payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[str | None] = mapped_column(ForeignKey("workspaces.id"), nullable=True, index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    user: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(40))
    target: Mapped[str] = mapped_column(String(80))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    stamp: Mapped[str] = mapped_column(String(40))  # the exact time text that was hashed
    chain: Mapped[str] = mapped_column(String(64))  # SHA-256 of this entry and the one before it


class GlassSession(Base):
    """Links a pair of glasses to one visit for a short time. The glasses never get the nurse's token."""

    __tablename__ = "glass_sessions"
    code: Mapped[str] = mapped_column(String(6), primary_key=True)
    key_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    episode_id: Mapped[int] = mapped_column(ForeignKey("episodes.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    assessment_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    command: Mapped[str | None] = mapped_column(String(20), nullable=True)
    command_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class StudyResponse(Base):
    """One answer in the O5 task study. Holds a participant code, never a name."""

    __tablename__ = "study_responses"
    __table_args__ = (UniqueConstraint("participant", "task"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    participant: Mapped[str] = mapped_column(String(12), index=True)
    task: Mapped[str] = mapped_column(String(20))
    condition: Mapped[str] = mapped_column(String(12))  # evidence | measurement | sus
    answer: Mapped[str] = mapped_column(String(40))
    correct: Mapped[bool | None] = mapped_column(nullable=True)
    confidence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    millis: Mapped[int] = mapped_column(Integer)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
