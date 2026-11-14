from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class DoctorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    is_admin: bool


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    doctor: DoctorOut


class PatientIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    sex: Literal["male", "female", "other"] | None = None
    birth_year: int | None = Field(default=None, ge=1900, le=2100)
    external_id: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=5000)


class PatientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    code: str
    full_name: str
    sex: str | None
    birth_year: int | None
    external_id: str | None
    phone: str | None
    notes: str | None
    doctor_id: int | None
    created_at: datetime
    last_screening_at: datetime | None
    last_level: str | None


class ReviewIn(BaseModel):
    status: Literal["new", "reviewed", "follow_up", "referred"]
    review_note: str | None = Field(default=None, max_length=5000)


class ClinicalResultIn(BaseModel):
    kind: Literal["hb_g_dl", "phq9", "gad7", "spo2_pct", "fev1_pct", "voice_dx"]
    value: float = Field(ge=0, le=1000)
    measured_at: datetime | None = None
    note: str | None = Field(default=None, max_length=2000)


class ClinicalResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    value: float
    measured_at: datetime
    note: str | None
