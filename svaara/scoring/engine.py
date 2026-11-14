"""Transparent, rule-based risk scoring for voice screening.

Design principles
-----------------
* Assistive, not diagnostic: every output is a *risk indicator* with the
  evidence that produced it and a recommended next clinical step.
* Explainable: each domain score is a weighted average of indicator
  deviations from published adult reference ranges; nothing is hidden.
* Personalised: once a patient has 3+ usable screenings, each new result is
  also compared with their own baseline, which is the most sensitive way to
  catch early change (people differ far more from each other than from
  themselves over time).
* Honest about data: reference ranges come from the voice literature and
  Praat/MDVP conventions, not from a model trained on this population.
  Thresholds must be re-calibrated on locally collected, labelled data
  before any clinical claim is made (see docs/CLINICAL_VALIDATION.md).
"""
from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, replace

RULESET_VERSION = "svaara-rules/2.1.0"

# Speaking-F0 reference by sex (Hz): mean and SD for adult speakers.
# Age adjustment (per decade over 60): male F0 drifts up, female F0 drifts down.
F0_NORMS = {"male": (120.0, 20.0), "female": (210.0, 28.0), None: (165.0, 45.0)}
F0_AGE_DRIFT_PER_DECADE = {"male": +6.0, "female": -8.0, None: 0.0}
# Speaking rate slows with age: ~0.15 syl/s per decade over 60 (applied to rate thresholds)
RATE_AGE_DRIFT_PER_DECADE = 0.15


@dataclass(frozen=True)
class Indicator:
    key: str          # "vowel.jitter_local_pct", "speech.f0_sd_st", "q.phq2", "sym.fatigue", "derived.f0_z"
    direction: str    # "high" (bad when above) or "low" (bad when below)
    normal: float
    abnormal: float
    weight: float
    label: str        # plain-language description of the abnormal direction


DOMAINS: dict[str, dict] = {
    "anaemia": {
        "title": "Anaemia / low-haemoglobin risk",
        "indicators": [
            Indicator("vowel.jitter_local_pct", "high", 0.6, 1.6, 0.20, "increased pitch instability (jitter)"),
            Indicator("vowel.shimmer_local_pct", "high", 3.5, 8.0, 0.20, "increased loudness instability (shimmer)"),
            Indicator("vowel.hnr_db", "low", 20.0, 12.0, 0.20, "reduced voice clarity (low HNR)"),
            Indicator("vowel.cpps_db", "low", 16.0, 11.0, 0.15, "weaker voice periodicity (low CPPS)"),
            Indicator("speech.articulation_rate_syl_s", "low", 4.0, 2.8, 0.10, "slowed articulation"),
            Indicator("sym.fatigue", "high", 0, 1, 0.08, "reports unusual tiredness"),
            Indicator("sym.dizziness", "high", 0, 1, 0.06, "reports dizziness"),
            Indicator("sym.pallor", "high", 0, 1, 0.08, "reports pallor"),
            Indicator("sym.breathless", "high", 0, 1, 0.06, "reports breathlessness"),
        ],
        "actions": {
            "moderate": "Consider a haemoglobin (Hb) / CBC test at the next visit.",
            "high": "Recommend a haemoglobin / complete blood count test soon.",
        },
    },
    "respiratory": {
        "title": "Respiratory risk",
        "indicators": [
            Indicator("vowel.hnr_db", "low", 20.0, 12.0, 0.20, "breathy, noisy voice (low HNR)"),
            Indicator("vowel.cpps_db", "low", 16.0, 11.0, 0.20, "breathy voice (low CPPS)"),
            Indicator("vowel.voice_break_ratio", "high", 0.02, 0.15, 0.15, "voice breaks during a steady vowel"),
            Indicator("speech.pauses_per_min", "high", 14.0, 26.0, 0.15, "frequent breath pauses while speaking"),
            Indicator("vowel.shimmer_local_pct", "high", 3.5, 8.0, 0.10, "unstable loudness"),
            Indicator("sym.cough", "high", 0, 1, 0.10, "reports persistent cough"),
            Indicator("sym.wheeze", "high", 0, 1, 0.08, "reports wheeze / chest tightness"),
            Indicator("sym.breathless", "high", 0, 1, 0.08, "reports breathlessness"),
        ],
        "actions": {
            "moderate": "Ask about cough and breathlessness; consider chest examination and SpO2.",
            "high": "Recommend clinical respiratory assessment (auscultation, SpO2, spirometry / chest X-ray as indicated).",
        },
    },
    "voice": {
        "title": "Voice disorder / neuromotor signs",
        "indicators": [
            Indicator("vowel.jitter_local_pct", "high", 0.6, 1.6, 0.18, "pitch instability (jitter)"),
            Indicator("vowel.shimmer_local_pct", "high", 3.5, 8.0, 0.15, "amplitude instability (shimmer)"),
            Indicator("vowel.hnr_db", "low", 20.0, 12.0, 0.15, "hoarse / noisy voice (low HNR)"),
            Indicator("vowel.cpps_db", "low", 16.0, 11.0, 0.15, "dysphonic voice quality (low CPPS)"),
            Indicator("speech.f0_sd_st", "low", 2.0, 0.9, 0.15, "reduced pitch movement (monotone speech)"),
            Indicator("speech.intensity_sd_db", "low", 4.5, 2.5, 0.10, "reduced loudness variation"),
            Indicator("sym.hoarse", "high", 0, 1, 0.12, "reports hoarseness > 2 weeks"),
        ],
        "actions": {
            "moderate": "Re-screen in 2-4 weeks; persistent change warrants ENT review.",
            "high": "Recommend ENT / laryngoscopy review; consider neurology if tremor or movement changes are present.",
        },
    },
    "depression": {
        "title": "Depression risk (mental health)",
        "indicators": [
            Indicator("speech.f0_sd_st", "low", 2.0, 0.9, 0.18, "flat, monotone intonation"),
            Indicator("speech.speech_rate_syl_s", "low", 3.4, 2.2, 0.16, "slowed speech"),
            Indicator("speech.pause_ratio", "high", 0.20, 0.40, 0.16, "more time spent pausing"),
            Indicator("speech.mean_pause_s", "high", 0.6, 1.2, 0.12, "longer pauses"),
            Indicator("speech.intensity_sd_db", "low", 4.5, 2.5, 0.08, "reduced vocal energy variation"),
            Indicator("q.phq2", "high", 1.0, 4.0, 0.35, "PHQ-2 self-report"),
            Indicator("sym.sleep", "high", 0, 1, 0.05, "reports sleep problems"),
        ],
        "actions": {
            "moderate": "Administer the full PHQ-9 and discuss mood and recent stressors.",
            "high": "Prioritise a clinical mental-health assessment (PHQ-9, clinician interview, safety check).",
        },
    },
    "anxiety": {
        "title": "Anxiety / stress risk (mental health)",
        "indicators": [
            Indicator("derived.f0_z", "high", 0.8, 2.3, 0.22, "raised speaking pitch for age/sex"),
            Indicator("speech.speech_rate_syl_s", "high", 4.6, 6.0, 0.16, "rapid speech"),
            Indicator("speech.f0_sd_st", "high", 4.0, 6.0, 0.10, "erratic pitch movement"),
            Indicator("speech.pause_ratio", "low", 0.12, 0.04, 0.08, "very few pauses"),
            Indicator("vowel.jitter_local_pct", "high", 0.8, 1.6, 0.06, "tense, unsteady phonation"),
            Indicator("q.gad2", "high", 1.0, 4.0, 0.35, "GAD-2 self-report"),
            Indicator("sym.sleep", "high", 0, 1, 0.05, "reports sleep problems"),
        ],
        "actions": {
            "moderate": "Administer the GAD-7 and discuss stressors and coping.",
            "high": "Recommend a mental-health assessment (GAD-7, clinician interview).",
        },
    },
}

LEVELS = [(60, "high"), (35, "moderate"), (0, "low")]

# Clinic-specific calibration (from `svaara calibrate`): {domain: {indicator_key: {normal, abnormal, weight}}}
_CALIBRATION: dict = {}
_CALIBRATION_TAG = ""


def load_calibration(path: str | None) -> bool:
    """Load threshold overrides produced by the calibrate command. Returns True if applied."""
    global _CALIBRATION, _CALIBRATION_TAG
    import json
    import os
    if not path or not os.path.exists(path):
        _CALIBRATION, _CALIBRATION_TAG = {}, ""
        return False
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    _CALIBRATION = data.get("domains", {})
    _CALIBRATION_TAG = "+cal." + str(data.get("version", "1"))
    return True


def _calibrated(domain: str, ind: Indicator) -> Indicator:
    c = (_CALIBRATION.get(domain) or {}).get(ind.key)
    if not c:
        return ind
    return replace(ind, normal=float(c.get("normal", ind.normal)), abnormal=float(c.get("abnormal", ind.abnormal)),
                   weight=float(c.get("weight", ind.weight)))

# clinically interpretable measures tracked against the personal baseline
DRIFT_FEATURES = {
    "vowel.jitter_local_pct", "vowel.shimmer_local_pct", "vowel.hnr_db", "vowel.cpps_db", "vowel.f0_mean_hz",
    "vowel.voice_break_ratio", "speech.speech_rate_syl_s", "speech.articulation_rate_syl_s", "speech.pause_ratio",
    "speech.mean_pause_s", "speech.f0_mean_hz", "speech.f0_sd_st", "speech.intensity_sd_db",
}

PATIENT_MESSAGES = {
    "low": {
        "en": "No concerning voice changes were found today. Keep up your regular check-ups.",
        "hi": "आज आपकी आवाज़ में कोई चिंताजनक बदलाव नहीं मिला। नियमित जांच जारी रखें।",
    },
    "moderate": {
        "en": "Some voice patterns may be worth a closer look. Your doctor will review your results.",
        "hi": "आवाज़ के कुछ पैटर्न पर ध्यान देना उचित हो सकता है। आपके डॉक्टर आपके परिणाम देखेंगे।",
    },
    "high": {
        "en": "Some voice patterns suggest you should see a doctor soon. Your doctor has been asked to review your results.",
        "hi": "आवाज़ के कुछ पैटर्न बताते हैं कि आपको जल्द डॉक्टर से मिलना चाहिए। आपके डॉक्टर को परिणाम देखने के लिए सूचित किया गया है।",
    },
}
SUPPORT_LINE = {
    "en": "If you are feeling low or overwhelmed, free support is available 24x7 from Tele-MANAS: call 14416.",
    "hi": "अगर आप उदास या परेशान महसूस कर रहे हैं, तो Tele-MANAS से 24x7 मुफ़्त सहायता लें: 14416 पर कॉल करें।",
}
DISCLAIMER = ("Svaara is a screening aid that flags voice patterns associated with health conditions. "
              "It does not diagnose any disease. Results must be interpreted by a qualified clinician.")


def _level(score: float) -> str:
    return next(name for cut, name in LEVELS if score >= cut)


def _age_adjusted(ind: Indicator, age: int | None) -> Indicator:
    """Shift rate thresholds for older adults so normal age-related slowing is not scored."""
    if not age or age <= 60:
        return ind
    decades = (age - 60) / 10
    if ind.key in ("speech.speech_rate_syl_s", "speech.articulation_rate_syl_s") and ind.direction == "low":
        d = RATE_AGE_DRIFT_PER_DECADE * decades
        return replace(ind, normal=ind.normal - d, abnormal=ind.abnormal - d)
    return ind


def _lookup(key: str, analysis: dict, q: dict, sex: str | None, age: int | None = None):
    group, name = key.split(".", 1)
    if group in ("vowel", "speech"):
        task = analysis.get(group) or {}
        if (task.get("quality") or {}).get("status") == "reject":
            return None
        return (task.get("features") or {}).get(name)
    if group == "q":
        item = q.get(name)
        return item["score"] if item else None
    if group == "sym":
        syms = q.get("symptoms")
        return None if syms is None else float(name in syms)
    if group == "derived" and name == "f0_z":
        f0 = ((analysis.get("speech") or {}).get("features") or {}).get("f0_mean_hz")
        if not f0 or (analysis.get("speech") or {}).get("quality", {}).get("status") == "reject":
            return None
        mu, sd = F0_NORMS.get(sex, F0_NORMS[None])
        if age and age > 60:
            mu += F0_AGE_DRIFT_PER_DECADE.get(sex, 0.0) * (age - 60) / 10
        return (f0 - mu) / sd
    return None


def _deviation(ind: Indicator, value: float) -> float:
    """0 at or inside the normal bound, ~0.88 at the abnormal bound, saturating
    smoothly towards 1.0 (logistic) so one extreme value cannot dominate."""
    span = ind.abnormal - ind.normal
    if not span:
        return 0.0
    x = (value - ind.normal) / span if ind.direction == "high" else (ind.normal - value) / (-span)
    if x <= 0:
        return 0.0
    if ind.key.startswith(("q.", "sym.")):
        return min(1.0, x)  # questionnaire items stay linear
    return float(2 / (1 + math.exp(-2.0 * x)) - 1)  # 0 -> 0, 1 -> 0.76, 2 -> 0.96


def _flat_features(analysis: dict) -> dict:
    out = {}
    for task in ("vowel", "speech"):
        t = analysis.get(task) or {}
        if (t.get("quality") or {}).get("status") == "reject":
            continue
        for k, v in (t.get("features") or {}).items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                out[f"{task}.{k}"] = float(v)
    return out


def personal_baseline(history: list[dict]) -> dict | None:
    """history: earlier screenings as dicts with 'features' (flat) and
    'domain_scores'. Uses up to the 10 most recent usable ones."""
    usable = [h for h in history if h.get("features")][-10:]
    if len(usable) < 3:
        return None
    feats: dict[str, list[float]] = {}
    for h in usable:
        for k, v in h["features"].items():
            feats.setdefault(k, []).append(v)
    base = {}
    for k, vals in feats.items():
        if len(vals) >= 3:
            med = statistics.median(vals)
            mad = statistics.median([abs(v - med) for v in vals]) * 1.4826
            base[k] = (med, mad)
    scores: dict[str, list[float]] = {}
    for h in usable:
        for d, s in (h.get("domain_scores") or {}).items():
            scores.setdefault(d, []).append(s)
    return {"n": len(usable), "features": base,
            "domain_scores": {d: statistics.median(v) for d, v in scores.items()}}


def score_screening(analysis: dict, questionnaire_scored: dict | None, sex: str | None,
                    history: list[dict] | None = None, age: int | None = None) -> dict:
    q = questionnaire_scored or {}
    flat = _flat_features(analysis)
    baseline = personal_baseline(history or [])
    statuses = [((analysis.get(t) or {}).get("quality") or {}).get("status") for t in ("vowel", "speech")
                if analysis.get(t)]
    usable_tasks = [s for s in statuses if s in ("good", "warn")]

    domains: dict[str, dict] = {}
    for dkey, spec in DOMAINS.items():
        total_w = sum(i.weight for i in spec["indicators"])
        used_w, acc, evidence = 0.0, 0.0, []
        for ind0 in spec["indicators"]:
            ind = _age_adjusted(_calibrated(dkey, ind0), age)
            v = _lookup(ind.key, analysis, q, sex, age)
            if v is None:
                continue
            dev = _deviation(ind, float(v))
            used_w += ind.weight
            acc += ind.weight * dev
            if dev >= 0.4:
                evidence.append({"indicator": ind.key, "value": round(float(v), 3),
                                 "reference": round(ind.normal, 2), "finding": ind.label, "strength": round(dev, 2)})
        voice_w = sum(i.weight for i in spec["indicators"]
                      if i.key.split(".")[0] in ("vowel", "speech", "derived")
                      and _lookup(i.key, analysis, q, sex, age) is not None)
        if voice_w == 0:
            domains[dkey] = {"title": spec["title"], "score": None, "level": "insufficient_data",
                             "evidence": [], "confidence": "none",
                             "action": "Repeat the recording; not enough usable voice data for this domain."}
            continue
        raw = acc / used_w
        score = round(100 * min(raw, 1.0))
        # validated questionnaire floor: a positive PHQ-2/GAD-2 is at least "moderate"
        qkey = {"depression": "phq2", "anxiety": "gad2"}.get(dkey)
        if qkey and q.get(qkey) and q[qkey]["positive"]:
            score = max(score, 45)
        coverage = used_w / total_w
        confidence = "high" if coverage >= 0.75 and "warn" not in usable_tasks else (
            "medium" if coverage >= 0.45 else "low")
        evidence.sort(key=lambda e: -e["strength"])
        result = {"title": spec["title"], "score": score, "level": _level(score),
                  "evidence": evidence[:5], "confidence": confidence}
        if baseline and dkey in baseline["domain_scores"]:
            delta = score - baseline["domain_scores"][dkey]
            result["baseline_score"] = round(baseline["domain_scores"][dkey])
            result["change_from_baseline"] = round(delta)
            if delta >= 15:
                result["trend"] = "worsening"
                if result["level"] == "low":
                    result["level"] = "moderate"  # early-warning escalation
                result["evidence"].insert(0, {"indicator": "baseline", "finding":
                                              f"score rose {round(delta)} points above this patient's own baseline",
                                              "strength": 1.0})
            elif delta <= -15:
                result["trend"] = "improving"
            else:
                result["trend"] = "stable"
        result["action"] = spec["actions"].get(result["level"], "No action needed beyond routine care.")
        domains[dkey] = result

    # feature-level drift against the personal baseline
    drift = []
    if baseline:
        for k, v in flat.items():
            if k in DRIFT_FEATURES and k in baseline["features"]:
                med, mad = baseline["features"][k]
                scale = max(mad, abs(med) * 0.05, 1e-6)
                z = (v - med) / scale
                if abs(z) >= 3:
                    drift.append({"feature": k, "value": round(v, 3), "baseline": round(med, 3), "z": round(z, 1)})
        drift.sort(key=lambda d: -abs(d["z"]))

    levels = [d["level"] for d in domains.values() if d["level"] in ("low", "moderate", "high")]
    overall = "high" if "high" in levels else "moderate" if "moderate" in levels else ("low" if levels else "insufficient_data")
    patient_msg = dict(PATIENT_MESSAGES.get(overall, {
        "en": "We could not get a clear enough recording. Please try again in a quiet place.",
        "hi": "रिकॉर्डिंग साफ़ नहीं आई। कृपया शांत जगह पर फिर से कोशिश करें।"}))
    mh_flag = any(domains[d]["level"] == "high" for d in ("depression", "anxiety") if d in domains) or \
        bool((q.get("phq2") or {}).get("positive"))
    return {
        "ruleset": RULESET_VERSION + _CALIBRATION_TAG,
        "overall_level": overall,
        "domains": domains,
        "baseline": {"available": bool(baseline), "screenings_used": baseline["n"] if baseline else 0},
        "drift": drift[:8],
        "patient_message": patient_msg,
        "support_line": SUPPORT_LINE if mh_flag else None,
        "disclaimer": DISCLAIMER,
        "flat_features": flat,
    }
