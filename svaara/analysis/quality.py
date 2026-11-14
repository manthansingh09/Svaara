"""Recording-quality gate. A screening result is only as good as the
recording, so every task is checked before any feature is trusted."""
from __future__ import annotations

import numpy as np

from .audio import frame_rms_db
from .pitch import PitchTrack

MIN_DURATION = {"vowel": 2.0, "speech": 6.0}


def assess(y: np.ndarray, sr: int, track: PitchTrack, task: str) -> dict:
    duration = len(y) / sr
    db = frame_rms_db(y, sr)
    level = float(np.percentile(db, 95))
    # noise floor from frames that are not voice (needs >= 0.2 s of them)
    n = min(len(db), len(track.voiced))
    quiet = db[:n][~track.voiced[:n]]
    quiet = quiet[quiet < level - 10]
    snr = float(level - np.percentile(quiet, 50)) if quiet.size >= 20 else None
    clipping = float(np.mean(np.abs(y) >= 0.99))
    issues: list[str] = []
    status = "good"

    def problem(msg: str, severity: str) -> None:
        nonlocal status
        issues.append(msg)
        if severity == "reject" or (severity == "warn" and status == "good"):
            status = severity

    if duration < MIN_DURATION[task]:
        problem(f"Recording is too short ({duration:.1f}s); at least {MIN_DURATION[task]:.0f}s is needed.", "reject")
    if level < -50:
        problem("Almost no sound was captured. Check the microphone and speak closer to the device.", "reject")
    elif level < -38:
        problem("The voice is very quiet. Hold the device about 20-30 cm from the mouth.", "warn")
    if clipping > 0.05:
        problem("The recording is distorted (too loud). Move the device a little further away.", "reject")
    elif clipping > 0.01:
        problem("Some distortion detected (too loud).", "warn")
    if snr is not None and snr < 10 and level >= -50:
        problem("Background noise is too high. Please record in a quiet room.", "reject")
    elif snr is not None and snr < 18 and level >= -50:
        problem("Some background noise detected; results may be less reliable.", "warn")
    vf = track.voiced_fraction
    if task == "vowel" and vf < 0.35 and status != "reject":
        problem("A steady 'aaa' sound was not detected. Hold one comfortable note.", "reject")
    if task == "speech" and vf < 0.15 and status != "reject":
        problem("Very little voiced speech detected. Please read the passage aloud.", "reject")
    return {
        "status": status,
        "issues": issues,
        "duration_s": round(duration, 2),
        "level_dbfs": round(level, 1),
        "snr_db": round(snr, 1) if snr is not None else None,
        "clipping_ratio": round(clipping, 4),
        "voiced_fraction": round(vf, 3),
    }
