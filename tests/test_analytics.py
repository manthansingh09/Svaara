from datetime import datetime, timedelta, timezone

import numpy as np

from svaara.analytics import correlate, roc_auc


def test_correlate_recovers_known_relationship():
    rng = np.random.default_rng(0)
    x = rng.normal(size=60)
    y = 2 * x + rng.normal(scale=0.5, size=60)
    c = correlate(list(x), list(y))
    assert c["available"] and c["pearson_r"] > 0.9 and c["spearman_p"] < 0.001 and c["strength"] == "strong"
    assert c["ci95"][0] < c["pearson_r"] < c["ci95"][1]


def test_correlate_refuses_small_or_constant_samples():
    assert correlate([1, 2, 3], [1, 2, 3])["available"] is False
    assert correlate([1.0] * 20, list(range(20)))["available"] is False


def test_partial_correlation_exposes_confounding():
    rng = np.random.default_rng(1)
    sex = rng.integers(0, 2, 80)
    x = 100 + 80 * sex + rng.normal(scale=10, size=80)      # e.g. pitch, driven by sex
    y = 14 - 2 * sex + rng.normal(scale=0.5, size=80)       # e.g. Hb, also driven by sex
    cov = [[float(s), 40.0 + rng.normal(scale=5)] for s in sex]
    c = correlate(list(x), list(y), cov)
    assert abs(c["spearman_rho"]) > 0.6
    assert abs(c["adjusted"]["spearman_rho"]) < 0.3
    assert c["confounded"] is True


def test_roc_auc_and_best_threshold():
    scores = [10, 20, 30, 40, 50, 60, 70, 80, 90, 95]
    labels = [0, 0, 0, 0, 0, 1, 1, 1, 1, 1]
    a = roc_auc(scores, labels)
    assert a["available"] and a["auc"] == 1.0
    assert a["best"]["threshold"] == 60 and a["best"]["sensitivity"] == 1.0 and a["best"]["specificity"] == 1.0
    assert roc_auc([1, 2, 3], [0, 1, 1])["available"] is False


def _screen(client, code, wavs, q=None, days_ago=0):
    import json
    r = client.post("/api/v1/screenings", headers={"X-Patient-Code": code},
                    files={"vowel": ("v.wav", wavs["vowel"], "audio/wav"), "speech": ("s.wav", wavs["speech"], "audio/wav")},
                    data={"consent": "true", **({"questionnaire": json.dumps(q)} if q else {})})
    assert r.status_code == 201, r.text
    return r.json()


def test_clinical_results_and_analytics_endpoint(client, auth, wavs):
    p = client.post("/api/v1/patients", json={"full_name": "Analytics Patient", "sex": "female", "birth_year": 1980}, headers=auth).json()
    _screen(client, p["code"], wavs, {"phq1": 1, "phq2": 1})
    r = client.post(f"/api/v1/patients/{p['id']}/results", json={"kind": "hb_g_dl", "value": 11.2, "note": "lab"}, headers=auth)
    assert r.status_code == 201 and r.json()["kind"] == "hb_g_dl"
    assert client.post(f"/api/v1/patients/{p['id']}/results", json={"kind": "nonsense", "value": 1}, headers=auth).status_code == 422
    detail = client.get(f"/api/v1/patients/{p['id']}", headers=auth).json()
    assert len(detail["results"]) == 1 and "hb_g_dl" in detail["result_kinds"]
    assert detail["over_time"]["available"] is False

    a = client.get("/api/v1/analytics", headers=auth).json()
    assert a["n_screenings"] >= 1 and {"clinical", "self_report", "matrix", "note"} <= set(a)
    hb = next(c for c in a["clinical"] if c["kind"] == "hb_g_dl")
    assert hb["n_paired"] >= 1 and hb["positive_rule"].startswith("below")
    assert len(a["matrix"]["keys"]) == len(a["matrix"]["spearman"])
    assert client.get("/api/v1/analytics").status_code == 401

    rid = detail["results"][0]["id"]
    assert client.delete(f"/api/v1/patients/{p['id']}/results/{rid}", headers=auth).status_code == 204
    assert client.get(f"/api/v1/patients/{p['id']}", headers=auth).json()["results"] == []


def test_calibration_overrides_thresholds(tmp_path):
    import json

    from svaara import synth
    from svaara.analysis import analyze_session
    from svaara.analysis.audio import write_wav_bytes as w
    from svaara.scoring import score_screening
    from svaara.scoring.engine import load_calibration

    a = analyze_session(w(synth.vowel(f0=120, jitter=0.006, shimmer=0.035)), w(synth.speech(f0=120)), "male")
    before = score_screening(a, None, "male")["domains"]["anaemia"]["score"]
    cal = tmp_path / "cal.json"
    cal.write_text(json.dumps({"version": "test", "domains": {"anaemia": {
        "vowel.jitter_local_pct": {"normal": 0.2, "abnormal": 0.5, "weight": 0.4},
        "vowel.shimmer_local_pct": {"normal": 1.0, "abnormal": 3.0, "weight": 0.4}}}}))
    assert load_calibration(str(cal))
    try:
        r = score_screening(a, None, "male")
        assert r["ruleset"].endswith("+cal.test")
        assert r["domains"]["anaemia"]["score"] > before
    finally:
        load_calibration(None)
    assert not score_screening(a, None, "male")["ruleset"].endswith("+cal.test")
