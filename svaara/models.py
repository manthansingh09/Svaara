from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, TypeDecorator
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I confusion


class UTCDateTime(TypeDecorator):
    """Timezone-aware UTC datetimes on every backend (SQLite drops tzinfo)."""
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc) if value is not None else None

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_patient_code() -> str:
    return "SV-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))


class Doctor(Base):
    __tablename__ = "doctors"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class Patient(Base):
    __tablename__ = "patients"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("doctors.id", ondelete="SET NULL"), index=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True, default=new_patient_code)
    full_name: Mapped[str] = mapped_column(String(200))
    external_id: Mapped[str | None] = mapped_column(String(100))       # hospital MRN / ABHA etc.
    sex: Mapped[str | None] = mapped_column(String(10))                # male | female | other
    birth_year: Mapped[int | None] = mapped_column(Integer)
    phone: Mapped[str | None] = mapped_column(String(30))
    notes: Mapped[str | None] = mapped_column(Text)
    consent_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    last_screening_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_level: Mapped[str | None] = mapped_column(String(20))

    doctor: Mapped[Doctor | None] = relationship()
    screenings: Mapped[list[Screening]] = relationship(
        back_populates="patient", cascade="all, delete-orphan", order_by="Screening.created_at")
    results: Mapped[list[ClinicalResult]] = relationship(
        back_populates="patient", cascade="all, delete-orphan", order_by="ClinicalResult.measured_at")


class Screening(Base):
    __tablename__ = "screenings"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    source: Mapped[str] = mapped_column(String(20), default="web")     # web | ios | android | clinic
    engine: Mapped[str] = mapped_column(String(40))
    ruleset: Mapped[str] = mapped_column(String(40))
    overall_level: Mapped[str] = mapped_column(String(20), index=True)
    analysis: Mapped[dict] = mapped_column(JSONType)                   # per-task quality + features
    scores: Mapped[dict] = mapped_column(JSONType)                     # domain scores + evidence
    features: Mapped[dict] = mapped_column(JSONType)                   # flat numeric features (trends)
    questionnaire: Mapped[dict | None] = mapped_column(JSONType)
    status: Mapped[str] = mapped_column(String(20), default="new")     # new | reviewed | follow_up | referred
    review_note: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("doctors.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    audio_path: Mapped[str | None] = mapped_column(String(300))

    patient: Mapped[Patient] = relationship(back_populates="screenings")
    reviewer: Mapped[Doctor | None] = relationship()

    __table_args__ = (Index("ix_screenings_patient_created", "patient_id", "created_at"),)


# Reference-standard measurements recorded by clinicians (Hb, PHQ-9, ...).
# They power the analytics page (voice vs ground truth) and threshold calibration.
RESULT_KINDS: dict[str, dict] = {
    "hb_g_dl": {"label": "Haemoglobin", "unit": "g/dL", "domain": "anaemia", "positive_below": {"male": 13.0, "female": 12.0, None: 12.5}},
    "phq9": {"label": "PHQ-9", "unit": "/27", "domain": "depression", "positive_at_or_above": 10},
    "gad7": {"label": "GAD-7", "unit": "/21", "domain": "anxiety", "positive_at_or_above": 10},
    "spo2_pct": {"label": "SpO2", "unit": "%", "domain": "respiratory", "positive_below": {None: 94.0}},
    "fev1_pct": {"label": "FEV1 % predicted", "unit": "%", "domain": "respiratory", "positive_below": {None: 80.0}},
    "voice_dx": {"label": "Voice disorder (ENT)", "unit": "0/1", "domain": "voice", "positive_at_or_above": 1},
}


class ClinicalResult(Base):
    __tablename__ = "clinical_results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30), index=True)
    value: Mapped[float] = mapped_column(Float)
    measured_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    note: Mapped[str | None] = mapped_column(Text)
    recorded_by: Mapped[int | None] = mapped_column(ForeignKey("doctors.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)

    patient: Mapped[Patient] = relationship(back_populates="results")
