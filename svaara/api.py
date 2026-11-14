"""REST API (v1).

Patient / mobile apps need exactly ONE call:
    POST /api/v1/screenings            (X-Patient-Code header)

Doctor portal:
    POST  /api/v1/auth/login
    GET   /api/v1/patients             list + dashboard counts
    POST  /api/v1/patients             register patient -> access code
    GET   /api/v1/patients/{id}        profile, screening history, trends
    GET   /api/v1/screenings/{id}      full result with evidence
    PATCH /api/v1/screenings/{id}      clinician review / triage status
Infrastructure:
    GET   /healthz
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session, selectinload

from .analysis import AudioDecodeError
from .config import VERSION, get_settings
from .db import get_db
from .analytics import clinic_analytics, patient_analytics
from .models import RESULT_KINDS, ClinicalResult, Doctor, Patient, Screening
from .schemas import ClinicalResultIn, ClinicalResultOut, DoctorOut, LoginIn, PatientIn, PatientOut, ReviewIn, TokenOut
from .security import client_ip, create_token, current_doctor, limiter, optional_doctor, verify_password
from .service import patient_view, run_screening, screening_detail, screening_summary

router = APIRouter(prefix="/api/v1")
infra = APIRouter()

LEVEL_ORDER = {"high": 0, "moderate": 1, "low": 2, "insufficient_data": 3, None: 4}


@infra.get("/healthz", tags=["infra"])
def healthz(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "version": VERSION}


# ── auth ──────────────────────────────────────────────────────────────────────
@router.post("/auth/login", response_model=TokenOut, tags=["doctor"])
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    limiter.check(f"login:{client_ip(request)}", limit=10, window_s=60)
    doc = db.scalar(select(Doctor).where(func.lower(Doctor.email) == body.email.lower()))
    if not doc or not doc.is_active or not verify_password(body.password, doc.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    return TokenOut(access_token=create_token(doc), doctor=DoctorOut.model_validate(doc))


# ── patients ──────────────────────────────────────────────────────────────────
def _visible(stmt, doc: Doctor):
    if get_settings().patient_visibility == "assigned" and not doc.is_admin:
        return stmt.where(Patient.doctor_id == doc.id)
    return stmt


def _get_patient(db: Session, pid: int, doc: Doctor) -> Patient:
    p = db.scalar(_visible(select(Patient).where(Patient.id == pid), doc))
    if not p:
        raise HTTPException(404, "Patient not found")
    return p


@router.get("/patients", tags=["doctor"])
def list_patients(q: str | None = Query(None, max_length=100), level: str | None = None,
                  needs_review: bool = False, db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    stmt = _visible(select(Patient), doc)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Patient.full_name).like(like), func.lower(Patient.code).like(like),
                              func.lower(func.coalesce(Patient.external_id, "")).like(like)))
    if level:
        stmt = stmt.where(Patient.last_level == level)
    patients = db.scalars(stmt).all()
    ids = [p.id for p in patients]
    pending = dict(db.execute(select(Screening.patient_id, func.count()).where(
        Screening.patient_id.in_(ids), Screening.status == "new",
        Screening.overall_level.in_(["moderate", "high"])).group_by(Screening.patient_id)).all()) if ids else {}
    counts = dict(db.execute(select(Screening.patient_id, func.count()).where(
        Screening.patient_id.in_(ids)).group_by(Screening.patient_id)).all()) if ids else {}
    rows = []
    for p in patients:
        if needs_review and not pending.get(p.id):
            continue
        rows.append({**PatientOut.model_validate(p).model_dump(), "screenings": counts.get(p.id, 0),
                     "pending_review": pending.get(p.id, 0)})
    rows.sort(key=lambda r: (LEVEL_ORDER.get(r["last_level"], 4), -(r["pending_review"]),
                             -(r["last_screening_at"].timestamp() if r["last_screening_at"] else 0)))
    all_visible = db.scalars(_visible(select(Patient), doc)).all()
    summary = {"patients": len(all_visible),
               "high": sum(p.last_level == "high" for p in all_visible),
               "moderate": sum(p.last_level == "moderate" for p in all_visible),
               "low": sum(p.last_level == "low" for p in all_visible),
               "pending_review": sum(pending.values()) if not q and not level else None}
    if summary["pending_review"] is None:
        summary["pending_review"] = db.scalar(select(func.count()).select_from(Screening).join(Patient).where(
            Screening.status == "new", Screening.overall_level.in_(["moderate", "high"]),
            Patient.id.in_([p.id for p in all_visible])))
    return {"summary": summary, "patients": rows}


@router.post("/patients", status_code=201, tags=["doctor"])
def create_patient(body: PatientIn, db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    p = Patient(**body.model_dump(), doctor_id=doc.id)
    db.add(p)
    for _ in range(5):  # retry on the (astronomically rare) code collision
        try:
            db.commit()
            break
        except Exception:
            db.rollback()
            from .models import new_patient_code
            p.code = new_patient_code()
    db.refresh(p)
    return PatientOut.model_validate(p)


@router.get("/patients/{pid}", tags=["doctor"])
def get_patient(pid: int, db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    p = _get_patient(db, pid, doc)
    screenings = list(p.screenings)
    trend = [{"date": s.created_at, "overall_level": s.overall_level,
              **{d: v.get("score") for d, v in s.scores["domains"].items()}} for s in screenings]
    key_feats = ["vowel.jitter_local_pct", "vowel.shimmer_local_pct", "vowel.hnr_db", "vowel.cpps_db",
                 "speech.speech_rate_syl_s", "speech.pause_ratio", "speech.f0_sd_st", "speech.f0_mean_hz"]
    feature_trend = [{"date": s.created_at, **{k: s.features.get(k) for k in key_feats}} for s in screenings]
    return {"patient": PatientOut.model_validate(p),
            "assigned_doctor": p.doctor.full_name if p.doctor else None,
            "screenings": [screening_summary(s) for s in reversed(screenings)],
            "trend": trend, "feature_trend": feature_trend,
            "results": [ClinicalResultOut.model_validate(r) for r in reversed(p.results)],
            "result_kinds": RESULT_KINDS,
            "over_time": patient_analytics(db, p.id)}


# ── clinical results (reference standards) ────────────────────────────────────
@router.post("/patients/{pid}/results", status_code=201, tags=["doctor"])
def add_result(pid: int, body: ClinicalResultIn, db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    p = _get_patient(db, pid, doc)
    r = ClinicalResult(patient_id=p.id, kind=body.kind, value=body.value, note=body.note, recorded_by=doc.id,
                       measured_at=body.measured_at or datetime.now(timezone.utc))
    db.add(r)
    db.commit()
    db.refresh(r)
    return ClinicalResultOut.model_validate(r)


@router.delete("/patients/{pid}/results/{rid}", status_code=204, tags=["doctor"])
def delete_result(pid: int, rid: int, db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    _get_patient(db, pid, doc)
    r = db.get(ClinicalResult, rid)
    if not r or r.patient_id != pid:
        raise HTTPException(404, "Result not found")
    db.delete(r)
    db.commit()


# ── analytics ─────────────────────────────────────────────────────────────────
@router.get("/analytics", tags=["doctor"])
def analytics(db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    """Correlations between voice measures, clinical results and self-report across
    the patients this clinician can see."""
    ids = None
    if get_settings().patient_visibility == "assigned" and not doc.is_admin:
        ids = list(db.scalars(select(Patient.id).where(Patient.doctor_id == doc.id)))
    return clinic_analytics(db, ids)


# ── screenings ────────────────────────────────────────────────────────────────
async def _read_upload(f: UploadFile | None, limit: int) -> bytes | None:
    if f is None:
        return None
    data = await f.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"{f.filename or 'audio'} is larger than the upload limit.")
    return data or None


@router.post("/screenings", status_code=201, tags=["patient"])
async def create_screening(
    request: Request,
    vowel: UploadFile | None = File(None, description="Sustained 'aaa' for ~5 s (WAV/M4A/CAF/WEBM/OGG/FLAC)"),
    speech: UploadFile | None = File(None, description="Reading passage or free speech, 10-40 s"),
    questionnaire: str | None = Form(None, description="JSON: {phq1,phq2,gad1,gad2: 0-3, symptoms: [ids]}"),
    consent: bool = Form(..., description="Patient consent to voice screening"),
    source: str = Form("web", max_length=20),
    patient_id: int | None = Form(None, description="Doctor-assisted screening (Bearer token required)"),
    x_patient_code: str | None = Header(None),
    db: Session = Depends(get_db),
    doc: Doctor | None = Depends(optional_doctor),
):
    """Analyse a screening session and store it. Patients authenticate with the
    access code their clinic gave them (X-Patient-Code); clinicians may instead
    send a Bearer token plus patient_id. Returns a patient-safe summary, or the
    full clinical result when called by a clinician."""
    if not consent:
        raise HTTPException(400, "Consent is required before screening.")
    if x_patient_code:
        patient = db.scalar(select(Patient).where(Patient.code == x_patient_code.strip().upper()))
        if not patient:
            limiter.check(f"badcode:{client_ip(request)}", limit=10, window_s=300)
            raise HTTPException(401, "Unknown patient code")
    elif doc and patient_id:
        patient = _get_patient(db, patient_id, doc)
    else:
        raise HTTPException(401, "Provide X-Patient-Code, or a clinician token with patient_id.")
    limiter.check(f"screen:{patient.id}", limit=get_settings().screening_rate_per_hour, window_s=3600)

    limit = get_settings().max_upload_mb * 1024 * 1024
    v_bytes, s_bytes = await _read_upload(vowel, limit), await _read_upload(speech, limit)
    if not v_bytes and not s_bytes:
        raise HTTPException(400, "Send at least one recording: 'vowel' and/or 'speech'.")
    try:
        q = json.loads(questionnaire) if questionnaire else None
        if q is not None and not isinstance(q, dict):
            raise ValueError
    except ValueError:
        raise HTTPException(422, "questionnaire must be a JSON object")
    try:
        from starlette.concurrency import run_in_threadpool  # CPU-bound work off the event loop
        s = await run_in_threadpool(run_screening, db, patient, v_bytes, s_bytes, q, source[:20])
    except AudioDecodeError as e:
        raise HTTPException(422, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))
    return screening_detail(s) if doc else patient_view(s)


def _get_screening(db: Session, sid: str, doc: Doctor) -> Screening:
    s = db.scalar(select(Screening).options(selectinload(Screening.patient)).where(Screening.id == sid))
    if not s:
        raise HTTPException(404, "Screening not found")
    _get_patient(db, s.patient_id, doc)  # visibility check
    return s


@router.get("/screenings/{sid}", tags=["doctor"])
def get_screening(sid: str, db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    return screening_detail(_get_screening(db, sid, doc))


@router.patch("/screenings/{sid}", tags=["doctor"])
def review_screening(sid: str, body: ReviewIn, db: Session = Depends(get_db), doc: Doctor = Depends(current_doctor)):
    s = _get_screening(db, sid, doc)
    s.status = body.status
    if body.review_note is not None:
        s.review_note = body.review_note
    s.reviewed_by, s.reviewed_at = doc.id, datetime.now(timezone.utc)
    db.commit()
    db.refresh(s)
    return screening_detail(s)
