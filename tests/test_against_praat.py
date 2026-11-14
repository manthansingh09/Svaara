"""Agreement of Svaara's NumPy implementation with Praat (via parselmouth).

Praat is the reference tool behind most published voice norms. Svaara does not
depend on it at runtime (GPL licence, and the algorithms must be portable to
iOS), so this test documents how closely the two agree. Skipped automatically
when parselmouth is not installed: pip install praat-parselmouth
"""
import numpy as np
import pytest

parselmouth = pytest.importorskip("parselmouth")
from parselmouth.praat import call  # noqa: E402

from svaara import synth  # noqa: E402
from svaara.analysis import analyze_task  # noqa: E402
from svaara.analysis.audio import write_wav_bytes  # noqa: E402

CASES = [dict(f0=f0, jitter=j, shimmer=s, noise=n)
         for f0 in (110, 210)
         for (j, s, n) in [(0.002, 0.01, 0.002), (0.005, 0.03, 0.01), (0.01, 0.06, 0.03)]]


def praat(y, fmin=75, fmax=500):
    snd = parselmouth.Sound(y.astype(np.float64), 16000)
    pp = call(snd, "To PointProcess (periodic, cc)", fmin, fmax)
    return {
        "jitter_local_pct": call(pp, "Get jitter (local)", 0, 0, 0.0001, 0.02, 1.3) * 100,
        "shimmer_local_pct": call([snd, pp], "Get shimmer (local)", 0, 0, 0.0001, 0.02, 1.3, 1.6) * 100,
        "hnr_db": call(call(snd, "To Harmonicity (cc)", 0.01, fmin, 0.1, 1.0), "Get mean", 0, 0),
        "cpps_db": call(call(snd, "To PowerCepstrogram", 60, 0.002, 5000, 50), "Get CPPS", "no", 0.02, 0.0005,
                        60, 330, 0.05, "Parabolic", 0.001, 0, "Straight", "Robust"),
    }


@pytest.fixture(scope="module")
def pairs():
    out = []
    for i, c in enumerate(CASES):
        y = synth.vowel(duration=4, seed=100 + i, **c)
        out.append((analyze_task(write_wav_bytes(y), "vowel")["features"], praat(y)))
    return out


def test_jitter_matches_praat(pairs):
    for ours, ref in pairs:
        assert abs(ours["jitter_local_pct"] - ref["jitter_local_pct"]) <= max(0.12, 0.3 * ref["jitter_local_pct"])


def test_shimmer_matches_praat(pairs):
    for ours, ref in pairs:
        assert abs(ours["shimmer_local_pct"] - ref["shimmer_local_pct"]) <= max(0.6, 0.25 * ref["shimmer_local_pct"])


def test_hnr_matches_praat(pairs):
    for ours, ref in pairs:
        assert abs(ours["hnr_db"] - ref["hnr_db"]) <= 2.0


def test_cpps_calibrated_to_praat_scale(pairs):
    ours = np.array([o["cpps_db"] for o, _ in pairs])
    ref = np.array([r["cpps_db"] for _, r in pairs])
    assert np.corrcoef(ours, ref)[0, 1] > 0.9
    assert np.mean(np.abs(ours - ref)) < 2.5
