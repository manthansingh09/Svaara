"""On-device recording-quality features: the reference implementation.

The iOS app (ios/SvaaraKit, VoiceQualityFeatures.swift) computes exactly these
five numbers with Accelerate/vDSP right after a recording stops, feeds them to
the bundled Core ML model (SvaaraVoiceQuality.mlmodel) and tells the patient
"looks good" or "please record again" before anything is uploaded.

This module is the single source of truth for the definitions:
  * tools/make_coreml_model.py trains the model on these features, and
  * tests/test_ondevice.py writes fixtures that the Swift unit tests check
    against (ios/SvaaraKit/Tests/SvaaraKitTests/Fixtures/ondevice_fixtures.json).

Any change here must be mirrored in Swift, and the model retrained.

Definitions (16 kHz mono float signal x):
  duration_s        len(x) / 16000
  level_db          95th percentile of 25 ms frame power (dB re full scale, 10 ms hop)
  dynamic_range_db  level_db minus the 10th percentile of the same frame powers
  clip_ratio        fraction of samples with |x| >= 0.99
  voiced_fraction   fraction of 40 ms frames (10 ms hop) that are within 25 dB of
                    level_db AND whose normalised autocorrelation peaks >= 0.6 at a
                    lag between 2 ms and 16 ms (500 Hz down to 62.5 Hz)
  is_vowel          1 for the sustained-vowel task, 0 for the reading task
"""
from __future__ import annotations

import numpy as np

SR = 16_000
LEVEL_WIN = 400          # 25 ms
VOICE_WIN = 640          # 40 ms
HOP = 160                # 10 ms
LAG_MIN = 32             # 2 ms  -> 500 Hz
LAG_MAX = 256            # 16 ms -> 62.5 Hz
VOICING_THRESHOLD = 0.6
ACTIVE_RANGE_DB = 25.0
CLIP_LEVEL = 0.99
POWER_FLOOR = 1e-10      # -100 dB
FEATURE_NAMES = ["duration_s", "level_db", "dynamic_range_db", "clip_ratio", "voiced_fraction", "is_vowel"]


def _frames(x: np.ndarray, win: int, hop: int) -> np.ndarray:
    """Full frames only (no tail padding): shape (1 + (n - win) // hop, win)."""
    if len(x) < win:
        return np.zeros((0, win), dtype=x.dtype)
    n = 1 + (len(x) - win) // hop
    s = x.strides[0]
    return np.lib.stride_tricks.as_strided(x, shape=(n, win), strides=(hop * s, s), writeable=False)


def percentile(values: np.ndarray, q: float) -> float:
    """Linear-interpolation percentile (numpy's default), written out so the
    Swift port can copy it line for line."""
    v = np.sort(np.asarray(values, dtype=np.float64))
    if v.size == 0:
        return float("nan")
    pos = (v.size - 1) * q / 100.0
    lo = int(np.floor(pos))
    hi = min(lo + 1, v.size - 1)
    return float(v[lo] + (v[hi] - v[lo]) * (pos - lo))


def max_nccf(frame: np.ndarray) -> float:
    """Peak normalised cross-correlation of a frame with itself over LAG_MIN..LAG_MAX.

    nccf(t) = sum_{i<W-t} f[i] f[i+t] / sqrt(sum_{i<W-t} f[i]^2 * sum_{i>=t} f[i]^2)
    """
    f = frame.astype(np.float64)
    w = len(f)
    nfft = 1024  # >= W + LAG_MAX, so the FFT autocorrelation has no wrap-around
    spec = np.fft.rfft(f, nfft)
    r = np.fft.irfft(spec * np.conj(spec), nfft)[: LAG_MAX + 1]
    c = np.concatenate([[0.0], np.cumsum(f * f)])      # c[k] = sum_{i<k} f[i]^2
    lags = np.arange(LAG_MIN, LAG_MAX + 1)
    e0 = c[w - lags]
    e1 = c[w] - c[lags]
    nccf = r[lags] / np.sqrt(e0 * e1 + 1e-12)
    return float(np.max(nccf))


def features(x: np.ndarray, task: str) -> dict:
    """The six model inputs for one recording. `task` is "vowel" or "speech"."""
    raw = np.asarray(x, dtype=np.float32)
    out = {"duration_s": len(raw) / SR, "clip_ratio": float(np.mean(np.abs(raw) >= CLIP_LEVEL)) if raw.size else 0.0,
           "is_vowel": 1.0 if task == "vowel" else 0.0}
    y = (raw - np.float32(raw.mean())) if raw.size else raw
    lf = _frames(y, LEVEL_WIN, HOP)
    if lf.shape[0] == 0:
        out.update(level_db=-100.0, dynamic_range_db=0.0, voiced_fraction=0.0)
        return {k: out[k] for k in FEATURE_NAMES}
    power_db = 10 * np.log10(np.mean(lf.astype(np.float64) ** 2, axis=1) + POWER_FLOOR)
    level = percentile(power_db, 95)
    out["level_db"] = level
    out["dynamic_range_db"] = level - percentile(power_db, 10)

    vf = _frames(y, VOICE_WIN, HOP)
    voiced = 0
    for frame in vf:
        p = 10 * np.log10(np.mean(frame.astype(np.float64) ** 2) + POWER_FLOOR)
        if p >= level - ACTIVE_RANGE_DB and max_nccf(frame) >= VOICING_THRESHOLD:
            voiced += 1
    out["voiced_fraction"] = voiced / vf.shape[0] if vf.shape[0] else 0.0
    return {k: float(out[k]) for k in FEATURE_NAMES}


def rule_verdict(f: dict) -> tuple[bool, list[str]]:
    """Fallback used by the app when the Core ML model is not bundled: the same
    thresholds as the server's quality gate (svaara/analysis/quality.py),
    expressed in on-device features. Returns (likely_accepted, reasons)."""
    reasons = []
    min_dur = 2.0 if f["is_vowel"] else 6.0
    if f["duration_s"] < min_dur:
        reasons.append("too_short")
    if f["level_db"] < -50:
        reasons.append("too_quiet")
    if f["clip_ratio"] > 0.05:
        reasons.append("too_loud")
    if f["dynamic_range_db"] < 10 and not f["is_vowel"]:
        reasons.append("noisy")
    if f["voiced_fraction"] < (0.35 if f["is_vowel"] else 0.15):
        reasons.append("no_voice")
    return (not reasons, reasons)
