"""Optional self-report instruments that complement the voice analysis.

PHQ-2 and GAD-2 are validated two-item screeners (Kroenke et al. 2003, 2007);
a total of 3 or more is a positive screen that warrants the full PHQ-9 / GAD-7.
The symptom checklist captures common, non-specific symptoms that raise the
prior probability of anaemia or respiratory illness.
"""
from __future__ import annotations

ANSWER_SCALE = [
    {"value": 0, "en": "Not at all", "hi": "बिल्कुल नहीं"},
    {"value": 1, "en": "Several days", "hi": "कुछ दिन"},
    {"value": 2, "en": "More than half the days", "hi": "आधे से ज़्यादा दिन"},
    {"value": 3, "en": "Nearly every day", "hi": "लगभग हर दिन"},
]

PHQ2 = [
    {"id": "phq1", "en": "Little interest or pleasure in doing things", "hi": "कामों में रुचि या आनंद की कमी"},
    {"id": "phq2", "en": "Feeling down, depressed, or hopeless", "hi": "उदास, निराश या हताश महसूस करना"},
]
GAD2 = [
    {"id": "gad1", "en": "Feeling nervous, anxious, or on edge", "hi": "घबराहट, चिंता या बेचैनी महसूस करना"},
    {"id": "gad2", "en": "Not being able to stop or control worrying", "hi": "चिंता को रोक या नियंत्रित न कर पाना"},
]
SYMPTOMS = [
    {"id": "fatigue", "en": "Unusual tiredness or weakness", "hi": "असामान्य थकान या कमज़ोरी", "domains": ["anaemia"]},
    {"id": "dizziness", "en": "Dizziness or light-headedness", "hi": "चक्कर आना", "domains": ["anaemia"]},
    {"id": "pallor", "en": "Pale skin, lips or nails", "hi": "त्वचा, होंठ या नाखून पीले पड़ना", "domains": ["anaemia"]},
    {"id": "breathless", "en": "Short of breath on light activity", "hi": "हल्के काम में सांस फूलना", "domains": ["anaemia", "respiratory"]},
    {"id": "cough", "en": "Cough lasting more than 2 weeks", "hi": "2 हफ़्ते से ज़्यादा खांसी", "domains": ["respiratory"]},
    {"id": "wheeze", "en": "Wheezing or chest tightness", "hi": "सीने में जकड़न या सीटी जैसी आवाज़", "domains": ["respiratory"]},
    {"id": "hoarse", "en": "Hoarse voice for more than 2 weeks", "hi": "2 हफ़्ते से ज़्यादा आवाज़ बैठना", "domains": ["voice"]},
    {"id": "sleep", "en": "Trouble sleeping", "hi": "नींद की समस्या", "domains": ["depression", "anxiety"]},
]

SCHEMA = {"answer_scale": ANSWER_SCALE, "phq2": PHQ2, "gad2": GAD2, "symptoms": SYMPTOMS}


def score(questionnaire: dict | None) -> dict:
    """Validate and total a submitted questionnaire. Unanswered parts are None."""
    q = questionnaire or {}
    out: dict = {"phq2": None, "gad2": None, "symptoms": None}

    def total(items):
        vals = []
        for it in items:
            v = q.get(it["id"])
            if v is None:
                return None
            v = int(v)
            if v not in (0, 1, 2, 3):
                raise ValueError(f"{it['id']} must be 0-3")
            vals.append(v)
        return sum(vals)

    for key, items in (("phq2", PHQ2), ("gad2", GAD2)):
        t = total(items)
        if t is not None:
            out[key] = {"score": t, "positive": t >= 3}
    if isinstance(q.get("symptoms"), list):
        valid = {s["id"] for s in SYMPTOMS}
        out["symptoms"] = sorted({s for s in q["symptoms"] if s in valid})
    return out
