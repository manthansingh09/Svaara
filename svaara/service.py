"""Screening workflow shared by the API, the CLI and the demo seeder."""
from __future__ import annotations

import os
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .analysis import analyze_session
from .config import get_settings
from .models import Patient, Screening
from .scoring import score_questionnaire, score_screening


def run_screening(db: Session, patient: Patient, vowel: bytes | None, speech: bytes | None,
                  questionnaire: dict | None, source: str = "web",
                  created_at: datetime | None = None) -> Screening:
    sex = patient.sex if patient.sex in ("male", "female") else None
    analysis = analyze_session(vowel, speech, sex)
    q_scored = score_questionnaire(questionnaire)
    prior = db.scalars(
        select(Screening).where(Screening.patient_id == patient.id,
                                Screening.overall_level != "insufficient_data")
        .order_by(Screening.created_at)
    ).all()
    history = [{"features": s.features, "domain_scores": {d: v["score"] for d, v in s.scores["domains"].items()
                                                         if v.get("score") is not None}} for s in prior]
    age = (datetime.now(timezone.utc).year - patient.birth_year) if patient.birth_year else None
    scores = score_screening(analysis, q_scored, sex, history, age=age)
    flat = scores.pop("flat_features")

    s = Screening(patient_id=patient.id, source=source, engine=analysis["engine"], ruleset=scores["ruleset"],
                  overall_level=scores["overall_level"], analysis=analysis, scores=scores, features=flat,
                  questionnaire={"answers": questionnaire or {}, "scored": q_scored})
    if created_at:
        s.created_at = created_at
    db.add(s)
    db.flush()
    settings = get_settings()
    if settings.store_audio and (vowel or speech):
        folder = os.path.join(settings.audio_dir, s.id)
        os.makedirs(folder, exist_ok=True)
        for name, blob in (("vowel", vowel), ("speech", speech)):
            if blob:
                with open(os.path.join(folder, f"{name}.bin"), "wb") as fh:
                    fh.write(blob)
        s.audio_path = folder
    if s.overall_level != "insufficient_data":
        patient.last_level = s.overall_level
    patient.last_screening_at = s.created_at or datetime.now(timezone.utc)
    if patient.consent_at is None:
        patient.consent_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(s)
    return s


def patient_view(s: Screening) -> dict:
    """What the person being screened sees: plain language, no raw scores."""
    sc = s.scores
    tasks = {t: {"status": a["quality"]["status"], "issues": a["quality"]["issues"]}
             for t, a in s.analysis.items() if isinstance(a, dict) and "quality" in a}
    return {
        "screening_id": s.id,
        "created_at": s.created_at,
        "overall_level": s.overall_level,
        "message": sc["patient_message"],
        "support_line": sc.get("support_line"),
        "recording_quality": tasks,
        "retry_needed": s.overall_level == "insufficient_data",
        "disclaimer": sc["disclaimer"],
    }


def screening_summary(s: Screening) -> dict:
    return {
        "id": s.id, "created_at": s.created_at, "source": s.source, "overall_level": s.overall_level,
        "status": s.status,
        "domains": {d: {"score": v.get("score"), "level": v["level"]} for d, v in s.scores["domains"].items()},
    }


def screening_detail(s: Screening) -> dict:
    return {
        **screening_summary(s),
        "engine": s.engine, "ruleset": s.ruleset,
        "scores": s.scores, "analysis": s.analysis, "questionnaire": s.questionnaire,
        "review_note": s.review_note, "reviewed_at": s.reviewed_at,
        "reviewed_by": s.reviewer.full_name if s.reviewer else None,
        "patient": {"id": s.patient.id, "full_name": s.patient.full_name, "code": s.patient.code,
                    "sex": s.patient.sex, "birth_year": s.patient.birth_year},
        "audio_stored": bool(s.audio_path),
    }
