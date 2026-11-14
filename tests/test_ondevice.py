"""On-device quality features (reference for the Swift/vDSP port) and the Core ML model.

Run this file directly to regenerate the Swift parity fixtures:
    PYTHONPATH=. python tests/test_ondevice.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pytest

from svaara import synth
from svaara.analysis.audio import write_wav_bytes
from svaara.analysis.ondevice import FEATURE_NAMES, features, percentile, rule_verdict
from svaara.analysis.pipeline import analyze_task

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "ios" / "SvaaraKit" / "Tests" / "SvaaraKitTests" / "Fixtures" / "ondevice_fixtures.json"
MODEL = ROOT / "ios" / "SvaaraApp" / "Resources" / "SvaaraVoiceQuality.mlmodel"
METRICS = MODEL.with_suffix(".metrics.json")
SR = 16_000

# Deterministic signals that Swift can rebuild exactly (no numpy RNG).
RECIPES = [
    {"name": "steady_vowel", "task": "vowel", "seconds": 3.0, "f0": 150, "amp": 0.3},
    {"name": "low_male_vowel", "task": "vowel", "seconds": 3.0, "f0": 90, "amp": 0.3},
    {"name": "high_vowel", "task": "vowel", "seconds": 3.0, "f0": 320, "amp": 0.3},
    {"name": "quiet_vowel", "task": "vowel", "seconds": 3.0, "f0": 150, "amp": 0.003},
    {"name": "clipped_vowel", "task": "vowel", "seconds": 3.0, "f0": 150, "amp": 3.0},
    {"name": "short_vowel", "task": "vowel", "seconds": 0.6, "f0": 150, "amp": 0.3},
    {"name": "noise_only", "task": "vowel", "seconds": 3.0, "f0": 0, "amp": 0.0, "noise": 0.1},
    {"name": "noisy_vowel", "task": "vowel", "seconds": 3.0, "f0": 150, "amp": 0.3, "noise": 0.1},
    {"name": "gated_speech", "task": "speech", "seconds": 8.0, "f0": 140, "amp": 0.3, "noise": 0.001,
     "gate_on": 0.25, "gate_off": 0.15},
    {"name": "tiny", "task": "speech", "seconds": 0.0125, "f0": 150, "amp": 0.3},
]


def lcg_noise(n: int, seed: int = 12345) -> np.ndarray:
    """Uniform noise in [-1, 1) from a 31-bit LCG; identical in Swift."""
    out = np.empty(n)
    state = seed
    for i in range(n):
        state = (1103515245 * state + 12345) % 2147483648
        out[i] = state / 1073741824.0 - 1.0
    return out


def recipe_signal(r: dict) -> np.ndarray:
    """x[i] = amp * (sin(w i) + 0.5 sin(2 w i) + 0.25 sin(3 w i)) / 1.75, gated, + noise, clipped to [-1, 1], as float32."""
    n = int(round(r["seconds"] * SR))
    i = np.arange(n, dtype=np.float64)
    w = 2 * math.pi * r["f0"] / SR
    x = r["amp"] * (np.sin(w * i) + 0.5 * np.sin(2 * w * i) + 0.25 * np.sin(3 * w * i)) / 1.75
    if "gate_on" in r:
        period = r["gate_on"] + r["gate_off"]
        x = np.where((i / SR) % period < r["gate_on"], x, 0.0)
    if r.get("noise"):
        x = x + r["noise"] * lcg_noise(n)
    return np.clip(x, -1.0, 1.0).astype(np.float32)


def build_fixtures() -> dict:
    cases = []
    for r in RECIPES:
        f = features(recipe_signal(r), r["task"])
        cases.append({"recipe": r, "expected": {k: round(v, 6) for k, v in f.items()},
                      "rule_issues": rule_verdict(f)[1]})
    return {"generated_by": "tests/test_ondevice.py", "feature_names": FEATURE_NAMES,
            "tolerance": {"duration_s": 1e-6, "level_db": 0.05, "dynamic_range_db": 0.1, "clip_ratio": 1e-4,
                          "voiced_fraction": 0.02, "is_vowel": 0},
            "cases": cases}


def test_fixtures_up_to_date():
    """The Swift tests compare against this file; it must match the Python code."""
    assert FIXTURES.exists(), "run: PYTHONPATH=. python tests/test_ondevice.py"
    committed = json.loads(FIXTURES.read_text())
    fresh = build_fixtures()
    assert [c["recipe"] for c in committed["cases"]] == [c["recipe"] for c in fresh["cases"]]
    for old, new in zip(committed["cases"], fresh["cases"]):
        for k in FEATURE_NAMES:
            assert old["expected"][k] == pytest.approx(new["expected"][k], abs=1e-5), (old["recipe"]["name"], k)


def test_percentile_matches_numpy():
    rng = np.random.default_rng(1)
    for n in (1, 2, 7, 100):
        v = rng.normal(size=n)
        for q in (0, 10, 50, 95, 100):
            assert percentile(v, q) == pytest.approx(float(np.percentile(v, q)))


def test_features_detect_common_problems():
    good = features(synth.vowel(4, f0=140), "vowel")
    assert good["voiced_fraction"] > 0.9 and good["level_db"] > -30 and good["clip_ratio"] == 0
    assert rule_verdict(good) == (True, [])
    assert "too_quiet" in rule_verdict(features(synth.vowel(4) * 0.001, "vowel"))[1]
    assert "too_loud" in rule_verdict(features(np.clip(synth.vowel(4) * 5, -1, 1), "vowel"))[1]
    assert "too_short" in rule_verdict(features(synth.vowel(1.0), "vowel"))[1]
    noise = (0.05 * np.random.default_rng(0).standard_normal(4 * SR)).astype(np.float32)
    assert "no_voice" in rule_verdict(features(noise, "vowel"))[1]
    speech = features(synth.speech(12), "speech")
    assert speech["dynamic_range_db"] > 25 and speech["voiced_fraction"] > 0.3


def test_rules_agree_with_server_on_clear_cases():
    cases = [(synth.vowel(4, f0=160), "vowel"), (synth.speech(14), "speech"),
             (synth.vowel(1.0), "vowel"), (synth.vowel(4) * 0.0005, "vowel")]
    for x, task in cases:
        server_ok = analyze_task(write_wav_bytes(x), task)["quality"]["status"] != "reject"
        assert rule_verdict(features(x, task))[0] == server_ok


def test_coreml_model_shipped_and_validated():
    assert MODEL.exists() and MODEL.stat().st_size > 1000
    m = json.loads(METRICS.read_text())
    assert m["coreml_vs_sklearn_max_abs_diff"] < 1e-6
    assert m["model"]["accuracy"] >= 0.9 and m["model"]["auc"] >= 0.95


def test_coreml_spec_inputs_match_feature_names():
    ct = pytest.importorskip("coremltools")
    spec = ct.utils.load_spec(str(MODEL))
    assert [f.name for f in spec.description.input] == FEATURE_NAMES
    assert {f.name for f in spec.description.output} == {"verdict", "verdictProbability"}
    labels = list(spec.treeEnsembleClassifier.stringClassLabels.vector)
    assert labels == ["retake", "accept"]


if __name__ == "__main__":
    FIXTURES.parent.mkdir(parents=True, exist_ok=True)
    FIXTURES.write_text(json.dumps(build_fixtures(), indent=2) + "\n")
    print(f"wrote {FIXTURES}")
