import json
import math

import numpy as np
import pytest

from conftest import encode
from svaara import synth
from svaara.analysis import AudioDecodeError, analyze_task, load_audio
from svaara.analysis.audio import write_wav_bytes


def _vowel(**kw):
    return analyze_task(write_wav_bytes(synth.vowel(**kw)), "vowel")


@pytest.mark.parametrize("fmt,codec", [("ipod", "aac"), ("webm", "libopus"), ("caf", "alac")])
def test_decodes_mobile_and_browser_formats(fmt, codec):
    y = synth.vowel(duration=3, f0=150)
    data = encode(fmt, codec, y)
    out, sr = load_audio(data)
    assert sr == 16000 and abs(len(out) / sr - 3.0) < 0.15
    r = analyze_task(data, "vowel")
    assert r["quality"]["status"] in ("good", "warn")
    assert abs(r["features"]["f0_mean_hz"] - 150) < 3


def test_rejects_garbage():
    with pytest.raises(AudioDecodeError):
        load_audio(b"this is not audio at all" * 50)
    with pytest.raises(AudioDecodeError):
        load_audio(b"")


def test_f0_accuracy_across_range():
    for f0 in (90, 120, 180, 240, 300):
        r = _vowel(f0=f0, seed=f0)
        assert abs(r["features"]["f0_mean_hz"] - f0) / f0 < 0.02, f0


def test_jitter_shimmer_hnr_track_ground_truth_ordering():
    clean = _vowel(jitter=0.002, shimmer=0.01, noise=0.002, seed=3)["features"]
    rough = _vowel(jitter=0.012, shimmer=0.07, noise=0.03, seed=3)["features"]
    assert rough["jitter_local_pct"] > 2 * clean["jitter_local_pct"]
    assert rough["shimmer_local_pct"] > 2 * clean["shimmer_local_pct"]
    assert rough["hnr_db"] < clean["hnr_db"] - 8
    assert rough["cpps_db"] < clean["cpps_db"]


def test_pathological_voice_is_measured_not_rejected():
    r = _vowel(jitter=0.02, shimmer=0.1, noise=0.06, f0=110, seed=9)
    assert r["quality"]["status"] != "reject"
    assert r["features"]["jitter_local_pct"] > 1.0


@pytest.mark.parametrize("signal,task,expect", [
    (np.zeros(16000 * 4, dtype=np.float32), "vowel", "Almost no sound"),
    (synth.vowel(duration=1.2), "vowel", "too short"),
    (np.clip(synth.vowel(duration=4) * 6, -1, 1), "vowel", "distorted"),
    (0.3 * np.random.default_rng(0).standard_normal(16000 * 8).astype(np.float32), "speech", "speech"),
])
def test_quality_gate_rejects_unusable_recordings(signal, task, expect):
    r = analyze_task(write_wav_bytes(signal), task)
    assert r["quality"]["status"] == "reject"
    assert any(expect.lower() in i.lower() for i in r["quality"]["issues"]), r["quality"]["issues"]


def test_speech_features_follow_speaking_style():
    typ = analyze_task(write_wav_bytes(synth.speech(duration=18, seed=2)), "speech")["features"]
    slow = analyze_task(write_wav_bytes(synth.speech(duration=18, seed=2, syllable_rate=2.5, pitch_var_st=0.7,
                                                      pause_every_s=1.8, pause_len_s=1.2)), "speech")["features"]
    fast = analyze_task(write_wav_bytes(synth.speech(duration=18, seed=2, syllable_rate=5.8, pause_every_s=4,
                                                      pause_len_s=0.3)), "speech")["features"]
    assert slow["articulation_rate_syl_s"] < typ["articulation_rate_syl_s"] < fast["articulation_rate_syl_s"]
    assert slow["pause_ratio"] > typ["pause_ratio"] > fast["pause_ratio"]
    assert slow["f0_sd_st"] < typ["f0_sd_st"]
    assert len(typ["mfcc_mean"]) == 13


def test_results_are_json_safe():
    for sig, task in [(np.zeros(16000 * 3, np.float32), "vowel"), (synth.vowel(), "vowel"), (synth.speech(), "speech")]:
        r = analyze_task(write_wav_bytes(sig), task)
        txt = json.dumps(r, allow_nan=False)  # raises on NaN/inf
        assert "NaN" not in txt

        def walk(o):
            if isinstance(o, float):
                assert math.isfinite(o)
            elif isinstance(o, dict):
                [walk(v) for v in o.values()]
            elif isinstance(o, list):
                [walk(v) for v in o]
        walk(r)


def test_long_upload_is_truncated_quickly():
    import time
    y = np.tile(synth.speech(duration=20), 8)  # 160 s
    t = time.perf_counter()
    r = analyze_task(write_wav_bytes(y), "speech")
    assert r["quality"]["duration_s"] <= 120.0
    assert time.perf_counter() - t < 20
