import json

import numpy as np

from conftest import encode
from svaara import synth
from svaara.analysis.audio import write_wav_bytes


def new_patient(client, auth, **kw):
    body = {"full_name": "Test Patient", "sex": "male", "birth_year": 1985, **kw}
    r = client.post("/api/v1/patients", json=body, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


def test_health_and_pages(client):
    assert client.get("/healthz").json()["status"] == "ok"
    for path in ("/", "/screen", "/portal", "/static/questionnaire.json", "/manifest.webmanifest", "/api/docs"):
        assert client.get(path).status_code == 200, path
    r = client.get("/portal")
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY"


def test_login_rejects_bad_credentials(client):
    r = client.post("/api/v1/auth/login", json={"email": "admin@test.clinic", "password": "wrong"})
    assert r.status_code == 401


def test_doctor_endpoints_require_token(client):
    assert client.get("/api/v1/patients").status_code == 401
    assert client.get("/api/v1/patients", headers={"Authorization": "Bearer nonsense"}).status_code == 401


def test_full_patient_screening_flow(client, auth, wavs):
    p = new_patient(client, auth)
    assert p["code"].startswith("SV-") and len(p["code"]) == 9
    q = {"phq1": 0, "phq2": 1, "gad1": 0, "gad2": 0, "symptoms": []}
    r = client.post("/api/v1/screenings", headers={"X-Patient-Code": p["code"].lower()},
                    files={"vowel": ("v.wav", wavs["vowel"], "audio/wav"), "speech": ("s.wav", wavs["speech"], "audio/wav")},
                    data={"consent": "true", "source": "ios", "questionnaire": json.dumps(q)})
    assert r.status_code == 201, r.text
    body = r.json()
    # the patient sees plain language, never raw risk scores
    assert set(body) >= {"screening_id", "overall_level", "message", "disclaimer", "recording_quality"}
    assert "scores" not in body and "domains" not in body
    assert body["overall_level"] == "low"

    detail = client.get(f"/api/v1/patients/{p['id']}", headers=auth).json()
    assert len(detail["screenings"]) == 1 and len(detail["trend"]) == 1
    sid = detail["screenings"][0]["id"]
    full = client.get(f"/api/v1/screenings/{sid}", headers=auth).json()
    assert set(full["scores"]["domains"]) == {"anaemia", "respiratory", "voice", "depression", "anxiety"}
    assert full["analysis"]["vowel"]["features"]["f0_mean_hz"] > 100
    assert full["source"] == "ios"

    rv = client.patch(f"/api/v1/screenings/{sid}", headers=auth, json={"status": "referred", "review_note": "ENT"})
    assert rv.status_code == 200 and rv.json()["status"] == "referred" and rv.json()["reviewed_by"]

    listing = client.get("/api/v1/patients", headers=auth).json()
    assert any(row["id"] == p["id"] and row["last_level"] == "low" for row in listing["patients"])
    assert listing["summary"]["patients"] >= 1


def test_ios_m4a_upload(client, auth):
    p = new_patient(client, auth, sex="female")
    m4a = encode("ipod", "aac", synth.vowel(f0=210, duration=5))
    r = client.post("/api/v1/screenings", headers={"X-Patient-Code": p["code"]},
                    files={"vowel": ("vowel.m4a", m4a, "audio/mp4")}, data={"consent": "true", "source": "ios"})
    assert r.status_code == 201, r.text
    assert r.json()["recording_quality"]["vowel"]["status"] in ("good", "warn")


def test_doctor_assisted_screening_returns_full_detail(client, auth, wavs):
    p = new_patient(client, auth)
    r = client.post("/api/v1/screenings", headers=auth, files={"vowel": ("v.wav", wavs["vowel"], "audio/wav")},
                    data={"consent": "true", "patient_id": str(p["id"]), "source": "clinic"})
    assert r.status_code == 201 and "scores" in r.json()


def test_screening_validation(client, auth, wavs):
    p = new_patient(client, auth)
    H = {"X-Patient-Code": p["code"]}
    assert client.post("/api/v1/screenings", headers=H, data={"consent": "true"}).status_code == 400
    assert client.post("/api/v1/screenings", headers=H, data={"consent": "false"},
                       files={"vowel": ("v.wav", wavs["vowel"])}).status_code == 400
    assert client.post("/api/v1/screenings", headers=H, data={"consent": "true", "questionnaire": "[1,2]"},
                       files={"vowel": ("v.wav", wavs["vowel"])}).status_code == 422
    assert client.post("/api/v1/screenings", headers=H, data={"consent": "true"},
                       files={"vowel": ("v.wav", b"not audio" * 100)}).status_code == 422
    assert client.post("/api/v1/screenings", headers={"X-Patient-Code": "SV-NOPE00"}, data={"consent": "true"},
                       files={"vowel": ("v.wav", wavs["vowel"])}).status_code == 401
    assert client.post("/api/v1/screenings", data={"consent": "true"},
                       files={"vowel": ("v.wav", wavs["vowel"])}).status_code == 401


def test_bad_recording_asks_for_retry(client, auth):
    p = new_patient(client, auth)
    silent = write_wav_bytes(np.zeros(16000 * 4, np.float32))
    r = client.post("/api/v1/screenings", headers={"X-Patient-Code": p["code"]},
                    files={"vowel": ("v.wav", silent)}, data={"consent": "true"})
    assert r.status_code == 201 and r.json()["retry_needed"] is True
    assert r.json()["recording_quality"]["vowel"]["issues"]


def test_upload_size_limit(client, auth, monkeypatch):
    from svaara.config import get_settings
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    p = new_patient(client, auth)
    r = client.post("/api/v1/screenings", headers={"X-Patient-Code": p["code"]},
                    files={"vowel": ("v.wav", b"x" * 2048)}, data={"consent": "true"})
    assert r.status_code == 413


def test_patient_visibility_assigned_mode(client, auth, monkeypatch):
    from svaara.config import get_settings
    from svaara.db import SessionLocal
    from svaara.models import Doctor
    from svaara.security import hash_password
    p = new_patient(client, auth, full_name="Admin Only Patient")
    with SessionLocal() as db:
        db.add(Doctor(email="other@test.clinic", full_name="Dr Other", password_hash=hash_password("other-password-123")))
        db.commit()
    tok = client.post("/api/v1/auth/login", json={"email": "other@test.clinic", "password": "other-password-123"}).json()
    other = {"Authorization": "Bearer " + tok["access_token"]}
    assert client.get(f"/api/v1/patients/{p['id']}", headers=other).status_code == 200  # default: clinic-wide
    monkeypatch.setattr(get_settings(), "patient_visibility", "assigned")
    assert client.get(f"/api/v1/patients/{p['id']}", headers=other).status_code == 404
    assert all(r["id"] != p["id"] for r in client.get("/api/v1/patients", headers=other).json()["patients"])


def test_search_and_filters(client, auth):
    new_patient(client, auth, full_name="Zara Unique-Name", external_id="ABHA-99")
    r = client.get("/api/v1/patients", params={"q": "abha-99"}, headers=auth).json()
    assert [p["full_name"] for p in r["patients"]] == ["Zara Unique-Name"]
