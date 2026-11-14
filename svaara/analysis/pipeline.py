"""End-to-end analysis of one screening session (sustained vowel + speech)."""
from __future__ import annotations

import math
import time

import numpy as np

from .audio import load_audio
from .pitch import yin
from .prosody import analyze_speech
from .quality import assess
from .voice import analyze_vowel

ENGINE_VERSION = "svaara-dsp/2.0.0"

# pitch search ranges per sex (Praat-style floor/ceiling)
PITCH_RANGE = {"male": (60.0, 300.0), "female": (100.0, 500.0), None: (70.0, 450.0)}


def _clean(obj):
    """Round floats and replace NaN/inf with None so results are JSON-safe."""
    if isinstance(obj, float):
        return None if not math.isfinite(obj) else round(obj, 4)
    if isinstance(obj, (np.floating, np.integer)):
        return _clean(obj.item())
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    return obj


def analyze_task(data: bytes, task: str, sex: str | None = None) -> dict:
    y, sr = load_audio(data)
    fmin, fmax = PITCH_RANGE.get(sex, PITCH_RANGE[None])
    track = yin(y, sr, fmin=fmin, fmax=fmax)
    quality = assess(y, sr, track, task)
    features: dict = {}
    if quality["status"] != "reject":
        features = analyze_vowel(y, sr, track, fmin, fmax) if task == "vowel" else analyze_speech(y, sr, track)
        if not features.get("usable", False):
            quality["status"] = "reject"
            quality["issues"].append(
                "Not enough steady voice to measure." if task == "vowel" else "Not enough speech to measure."
            )
    return _clean({"quality": quality, "features": features})


def analyze_session(vowel: bytes | None, speech: bytes | None, sex: str | None = None) -> dict:
    t0 = time.perf_counter()
    result: dict = {"engine": ENGINE_VERSION}
    if vowel:
        result["vowel"] = analyze_task(vowel, "vowel", sex)
    if speech:
        result["speech"] = analyze_task(speech, "speech", sex)
    result["processing_ms"] = int((time.perf_counter() - t0) * 1000)
    return result
