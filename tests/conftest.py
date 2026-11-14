import io
import os
import sys
import tempfile

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_tmp = tempfile.mkdtemp(prefix="svaara-test-")
if not os.environ.get("SVAARA_DATABASE_URL"):
    os.environ["SVAARA_DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["SVAARA_SECRET_KEY"] = "test-secret-key-not-for-production-0123456789"
os.environ["SVAARA_ADMIN_EMAIL"] = "admin@test.clinic"
os.environ["SVAARA_ADMIN_PASSWORD"] = "correct-horse-battery"
os.environ["SVAARA_SCREENING_RATE_PER_HOUR"] = "1000"

from svaara import synth  # noqa: E402
from svaara.analysis.audio import write_wav_bytes  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient
    from svaara.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def auth(client):
    r = client.post("/api/v1/auth/login", json={"email": "admin@test.clinic", "password": "correct-horse-battery"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


@pytest.fixture(scope="session")
def wavs():
    return {
        "vowel": write_wav_bytes(synth.vowel(f0=130, seed=1)),
        "speech": write_wav_bytes(synth.speech(f0=130, duration=14, seed=1)),
    }


def encode(fmt: str, codec: str, y: np.ndarray, rate: int = 16000) -> bytes:
    """Encode a signal with PyAV (used to simulate iOS m4a / browser webm uploads)."""
    import av
    from scipy.signal import resample_poly
    y48 = resample_poly(y, 3, 1).astype(np.float32)
    buf = io.BytesIO()
    c = av.open(buf, "w", format=fmt)
    st = c.add_stream(codec, rate=48000)
    st.layout = "mono"
    fr = av.AudioFrame.from_ndarray(y48.reshape(1, -1), format="flt", layout="mono")
    fr.sample_rate = 48000
    for p in st.encode(fr):
        c.mux(p)
    for p in st.encode(None):
        c.mux(p)
    c.close()
    return buf.getvalue()
