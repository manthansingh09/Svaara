from svaara import synth
from svaara.analysis import analyze_session
from svaara.analysis.audio import write_wav_bytes as w
from svaara.scoring import score_questionnaire, score_screening
from svaara.scoring.engine import personal_baseline


def run(vk, sk, q=None, sex="male", history=None):
    a = analyze_session(w(synth.vowel(**vk)), w(synth.speech(duration=16, **sk)), sex)
    return score_screening(a, score_questionnaire(q), sex, history), a


def test_healthy_voice_is_low_everywhere():
    r, _ = run(dict(f0=120), dict(f0=120))
    assert r["overall_level"] == "low"
    assert all(d["level"] == "low" for d in r["domains"].values())


def test_anaemia_profile_flags_anaemia_first():
    r, _ = run(dict(f0=125, jitter=0.012, shimmer=0.07, noise=0.03),
               dict(f0=125, syllable_rate=3.0, jitter=0.012, shimmer=0.07, noise=0.03),
               {"symptoms": ["fatigue", "pallor"]})
    scores = {k: v["score"] for k, v in r["domains"].items()}
    assert r["domains"]["anaemia"]["level"] in ("moderate", "high")
    assert scores["anaemia"] == max(scores.values())
    assert any("shimmer" in e["finding"] for e in r["domains"]["anaemia"]["evidence"])


def test_depression_profile_flags_depression_and_offers_support_line():
    r, _ = run(dict(f0=200), dict(f0=200, syllable_rate=2.5, pitch_var_st=0.7, pause_every_s=1.8, pause_len_s=1.2),
               {"phq1": 2, "phq2": 2}, sex="female")
    assert r["domains"]["depression"]["level"] == "high"
    assert r["domains"]["anxiety"]["level"] == "low"
    assert r["support_line"] and "14416" in r["support_line"]["en"]


def test_anxiety_profile_flags_anxiety():
    r, _ = run(dict(f0=250), dict(f0=265, syllable_rate=6.0, pitch_var_st=4.5, pause_every_s=5, pause_len_s=0.25),
               {"gad1": 2, "gad2": 1}, sex="female")
    assert r["domains"]["anxiety"]["level"] in ("moderate", "high")
    assert r["domains"]["depression"]["level"] == "low"


def test_positive_phq2_is_at_least_moderate_even_with_normal_voice():
    r, _ = run(dict(f0=120), dict(f0=120), {"phq1": 2, "phq2": 2})
    assert r["domains"]["depression"]["level"] in ("moderate", "high")


def test_questionnaire_validation():
    assert score_questionnaire({"phq1": 1})["phq2"] is None  # incomplete instrument ignored
    assert score_questionnaire({"phq1": 3, "phq2": 0})["phq2"] == {"score": 3, "positive": True}
    assert score_questionnaire({"symptoms": ["fatigue", "made-up"]})["symptoms"] == ["fatigue"]
    try:
        score_questionnaire({"gad1": 7, "gad2": 0})
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


def test_missing_speech_task_gives_partial_but_honest_result():
    a = analyze_session(w(synth.vowel(f0=120)), None, "male")
    r = score_screening(a, None, "male")
    assert r["domains"]["depression"]["level"] == "insufficient_data"
    assert r["domains"]["anaemia"]["score"] is not None
    assert r["domains"]["anaemia"]["confidence"] in ("medium", "low")


def test_rejected_recordings_give_insufficient_data():
    import numpy as np
    silent = w(np.zeros(16000 * 5, np.float32))
    r = score_screening(analyze_session(silent, silent, None), None, None)
    assert r["overall_level"] == "insufficient_data"


def test_personal_baseline_escalates_worsening_patient():
    history = []
    for k in range(3):
        r, _ = run(dict(f0=120, seed=k), dict(f0=120, seed=k))
        history.append({"features": r["flat_features"],
                        "domain_scores": {d: v["score"] for d, v in r["domains"].items()}})
    assert personal_baseline(history)["n"] == 3
    r, _ = run(dict(f0=120, jitter=0.009, shimmer=0.055, noise=0.022), dict(f0=120, jitter=0.009, shimmer=0.055,
               noise=0.022, syllable_rate=3.4), history=history)
    an = r["domains"]["anaemia"]
    assert an["trend"] == "worsening" and an["change_from_baseline"] >= 15
    assert an["level"] in ("moderate", "high")
    assert r["drift"], "feature drift should be reported"
