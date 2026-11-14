"""Correlation analytics across a clinic's screenings.

Four views, all computed on the fly from the database (no extra services):

1. voice vs clinical results   - each clinical result (Hb, PHQ-9, ...) is paired
                                 with the nearest voice check within PAIR_WINDOW_DAYS;
                                 Pearson r, Spearman rho, p-value, n, scatter points,
                                 and ROC-AUC of the relevant domain score for the
                                 positive/negative label derived from the result
2. voice vs self-report        - measures vs PHQ-2 / GAD-2 totals and symptom presence
3. measure-to-measure matrix   - Spearman correlation matrix over key measures and
                                 domain scores, one row per screening
4. per-patient over time       - within one patient, which measures move together
                                 across their checks (needs >= 4 usable checks)

Statistics use SciPy. Correlations with n < MIN_N are reported as unavailable
rather than shown, because a correlation on a handful of points is noise.
"""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import timedelta

import numpy as np
from scipy import stats
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import RESULT_KINDS, ClinicalResult, Patient, Screening

PAIR_WINDOW_DAYS = 14
MIN_N = 8          # minimum pairs for a correlation
MIN_N_PATIENT = 4  # minimum checks for within-patient analysis

KEY_MEASURES = [
    "vowel.jitter_local_pct", "vowel.shimmer_local_pct", "vowel.hnr_db", "vowel.cpps_db", "vowel.f0_mean_hz",
    "speech.speech_rate_syl_s", "speech.articulation_rate_syl_s", "speech.pause_ratio", "speech.mean_pause_s",
    "speech.f0_sd_st", "speech.intensity_sd_db", "speech.f0_mean_hz",
]
DOMAIN_KEYS = ["anaemia", "respiratory", "voice", "depression", "anxiety"]
MEASURE_LABELS = {
    "vowel.jitter_local_pct": "Jitter", "vowel.shimmer_local_pct": "Shimmer", "vowel.hnr_db": "HNR",
    "vowel.cpps_db": "CPPS", "vowel.f0_mean_hz": "F0 (vowel)", "speech.speech_rate_syl_s": "Speech rate",
    "speech.articulation_rate_syl_s": "Articulation rate", "speech.pause_ratio": "Pause ratio",
    "speech.mean_pause_s": "Mean pause", "speech.f0_sd_st": "Pitch variability",
    "speech.intensity_sd_db": "Loudness variability", "speech.f0_mean_hz": "F0 (speech)",
    "score.anaemia": "Anaemia score", "score.respiratory": "Respiratory score", "score.voice": "Voice score",
    "score.depression": "Depression score", "score.anxiety": "Anxiety score",
    "q.phq2": "PHQ-2", "q.gad2": "GAD-2",
}


def _f(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _r(x: float | None, nd: int = 3):
    return None if x is None or not math.isfinite(x) else round(float(x), nd)


def _residualize(v: np.ndarray, covars: np.ndarray) -> np.ndarray:
    """Remove the linear effect of covariates (intercept + columns) from v."""
    X = np.column_stack([np.ones(len(v)), covars])
    beta, *_ = np.linalg.lstsq(X, v, rcond=None)
    return v - X @ beta


def correlate(x: list[float], y: list[float], covars: list[list[float]] | None = None) -> dict | None:
    """Pearson + Spearman with p-values; optionally a partial correlation that
    adjusts for covariates (sex, age) to expose confounding. None when n is too
    small or a series is constant."""
    xa, ya = np.asarray(x, float), np.asarray(y, float)
    n = len(xa)
    if n < MIN_N or np.std(xa) == 0 or np.std(ya) == 0:
        return {"n": n, "available": False}
    adjusted = None
    if covars is not None and n >= MIN_N + 2:
        C = np.asarray(covars, float)
        if C.ndim == 1:
            C = C[:, None]
        if np.all(np.std(C, axis=0) > 0):
            xr, yr = _residualize(xa, C), _residualize(ya, C)
            if np.std(xr) > 0 and np.std(yr) > 0:
                ar, ap = stats.spearmanr(xr, yr)
                adjusted = {"spearman_rho": _r(ar), "p": _r(ap, 4), "strength": _strength(ar)}
    pr, pp = stats.pearsonr(xa, ya)
    sr, sp = stats.spearmanr(xa, ya)
    # Fisher z 95% CI for Pearson r
    z = np.arctanh(np.clip(pr, -0.999999, 0.999999))
    se = 1 / math.sqrt(n - 3) if n > 3 else float("nan")
    ci = (math.tanh(z - 1.96 * se), math.tanh(z + 1.96 * se))
    slope, intercept = np.polyfit(xa, ya, 1)
    out = {"n": n, "available": True, "pearson_r": _r(pr), "pearson_p": _r(pp, 4), "ci95": [_r(ci[0]), _r(ci[1])],
           "spearman_rho": _r(sr), "spearman_p": _r(sp, 4), "slope": _r(slope, 4), "intercept": _r(intercept, 4),
           "strength": _strength(sr)}
    if adjusted:
        out["adjusted"] = adjusted  # partial Spearman, controlling for sex and age
        out["confounded"] = bool(abs(sr) >= 0.3 and abs(adjusted["spearman_rho"]) < 0.6 * abs(sr))
    return out


def _strength(rho: float) -> str:
    a = abs(rho)
    return "strong" if a >= 0.5 else "moderate" if a >= 0.3 else "weak" if a >= 0.1 else "none"


def roc_auc(scores: list[float], labels: list[int]) -> dict | None:
    """AUC by the Mann-Whitney rank method, with a DeLong-free (Hanley-McNeil) SE."""
    s, y = np.asarray(scores, float), np.asarray(labels, int)
    n1, n0 = int(y.sum()), int((1 - y).sum())
    if n1 < 3 or n0 < 3:
        return {"available": False, "positives": n1, "negatives": n0}
    ranks = stats.rankdata(s)
    auc = (ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)
    q1, q2 = auc / (2 - auc), 2 * auc**2 / (1 + auc)
    se = math.sqrt((auc * (1 - auc) + (n1 - 1) * (q1 - auc**2) + (n0 - 1) * (q2 - auc**2)) / (n1 * n0))
    def _op(thr):
        pred = s >= thr
        return float((pred & (y == 1)).sum() / n1), float((~pred & (y == 0)).sum() / n0)

    # operating points at the app's bands, plus the Youden-optimal threshold
    pts = [{"threshold": thr, "sensitivity": _r(_op(thr)[0]), "specificity": _r(_op(thr)[1])} for thr in (35, 60)]
    best, best_j = None, -1.0
    for thr in np.unique(s):
        se_, sp_ = _op(thr)
        if se_ + sp_ - 1 > best_j:
            best_j, best = se_ + sp_ - 1, {"threshold": _r(thr, 1), "sensitivity": _r(se_), "specificity": _r(sp_), "youden_j": _r(se_ + sp_ - 1)}
    return {"available": True, "auc": _r(auc), "ci95": [_r(max(0, auc - 1.96 * se)), _r(min(1, auc + 1.96 * se))],
            "positives": n1, "negatives": n0, "operating_points": pts, "best": best}


def _rows(db: Session, patient_ids: list[int] | None = None) -> list[dict]:
    stmt = select(Screening).where(Screening.overall_level != "insufficient_data")
    if patient_ids is not None:
        stmt = stmt.where(Screening.patient_id.in_(patient_ids))
    pinfo = {pid: (sex, by) for pid, sex, by in db.execute(select(Patient.id, Patient.sex, Patient.birth_year))}
    year = __import__("datetime").datetime.now().year
    out = []
    for s in db.scalars(stmt.order_by(Screening.created_at)):
        sex, by = pinfo.get(s.patient_id, (None, None))
        row = {"id": s.id, "patient_id": s.patient_id, "created_at": s.created_at,
               "cov": [1.0 if sex == "female" else 0.0, float(year - by) if by else 45.0]}
        for k in KEY_MEASURES:
            row[k] = _f(s.features.get(k))
        for d in DOMAIN_KEYS:
            row[f"score.{d}"] = _f((s.scores.get("domains", {}).get(d) or {}).get("score"))
        q = (s.questionnaire or {}).get("scored") or {}
        row["q.phq2"] = _f((q.get("phq2") or {}).get("score"))
        row["q.gad2"] = _f((q.get("gad2") or {}).get("score"))
        row["symptoms"] = set(q.get("symptoms") or []) if q.get("symptoms") is not None else None
        out.append(row)
    return out


def _pairs(a: list, b: list):
    xs, ys = [], []
    for x, y in zip(a, b):
        if x is not None and y is not None:
            xs.append(x)
            ys.append(y)
    return xs, ys


# ── 1. voice vs clinical results ──────────────────────────────────────────────
def voice_vs_clinical(db: Session, rows: list[dict], patient_ids: list[int] | None, sex_by_patient: dict) -> list[dict]:
    stmt = select(ClinicalResult)
    if patient_ids is not None:
        stmt = stmt.where(ClinicalResult.patient_id.in_(patient_ids))
    results = db.scalars(stmt).all()
    by_patient: dict[int, list[dict]] = defaultdict(list)
    for r in rows:
        by_patient[r["patient_id"]].append(r)
    out = []
    for kind, meta in RESULT_KINDS.items():
        paired = []
        for res in (r for r in results if r.kind == kind):
            cands = by_patient.get(res.patient_id) or []
            if not cands:
                continue
            best = min(cands, key=lambda r: abs((r["created_at"] - res.measured_at).total_seconds()))
            if abs(best["created_at"] - res.measured_at) <= timedelta(days=PAIR_WINDOW_DAYS):
                paired.append((res, best))
        entry = {"kind": kind, "label": meta["label"], "unit": meta["unit"], "domain": meta["domain"],
                 "n_results": sum(1 for r in results if r.kind == kind), "n_paired": len(paired), "measures": []}
        if paired:
            labels = []
            for res, _ in paired:
                if "positive_below" in meta:
                    cut = meta["positive_below"].get(sex_by_patient.get(res.patient_id), meta["positive_below"][None])
                    labels.append(int(res.value < cut))
                else:
                    labels.append(int(res.value >= meta["positive_at_or_above"]))
            dscore = f"score.{meta['domain']}"

            def _xyc(key):
                xs, ys, cs = [], [], []
                for res, r in paired:
                    if r[key] is not None:
                        xs.append(r[key]); ys.append(res.value); cs.append(r["cov"])
                return xs, ys, cs

            xs, ys, cs = _xyc(dscore)
            entry["domain_score"] = {"measure": dscore, "label": MEASURE_LABELS[dscore], **(correlate(xs, ys, cs) or {}),
                                     "points": [[_r(a, 2), _r(b, 2)] for a, b in zip(xs, ys)]}
            sc, lb = _pairs([r[dscore] for _, r in paired], labels)
            entry["auc"] = roc_auc(sc, lb)
            if "positive_below" in meta:
                pb = meta["positive_below"]
                entry["positive_rule"] = ("below " + " / ".join(f"{v:g} ({k})" for k, v in pb.items() if k)
                                          if len(pb) > 1 else f"below {pb[None]:g}")
            else:
                entry["positive_rule"] = f"{meta['positive_at_or_above']:g} or more"
            for m in KEY_MEASURES:
                xs, ys, cs = _xyc(m)
                c = correlate(xs, ys, cs)
                if c:
                    entry["measures"].append({"measure": m, "label": MEASURE_LABELS[m], **c,
                                              "points": [[_r(a, 3), _r(b, 2)] for a, b in zip(xs, ys)]})
            entry["measures"].sort(key=lambda e: -abs(e.get("spearman_rho") or 0))
        out.append(entry)
    return out


# ── 2. voice vs self-report ───────────────────────────────────────────────────
def voice_vs_selfreport(rows: list[dict]) -> dict:
    out = {"questionnaires": [], "symptoms": []}
    for qk, label in (("q.phq2", "PHQ-2"), ("q.gad2", "GAD-2")):
        entry = {"key": qk, "label": label, "n": sum(1 for r in rows if r[qk] is not None), "measures": []}
        for m in KEY_MEASURES + [f"score.{d}" for d in DOMAIN_KEYS]:
            sel = [r for r in rows if r[m] is not None and r[qk] is not None]
            c = correlate([r[m] for r in sel], [r[qk] for r in sel], [r["cov"] for r in sel])
            if c and c["available"]:
                entry["measures"].append({"measure": m, "label": MEASURE_LABELS[m], **c})
        entry["measures"].sort(key=lambda e: -abs(e["spearman_rho"]))
        out["questionnaires"].append(entry)
    from .scoring.questionnaires import SYMPTOMS
    with_syms = [r for r in rows if r["symptoms"] is not None]
    for sym in SYMPTOMS:
        present = [r for r in with_syms if sym["id"] in r["symptoms"]]
        absent = [r for r in with_syms if sym["id"] not in r["symptoms"]]
        entry = {"id": sym["id"], "label": sym["en"], "n_present": len(present), "n_absent": len(absent), "measures": []}
        if len(present) >= 4 and len(absent) >= 4:
            for m in KEY_MEASURES + [f"score.{d}" for d in DOMAIN_KEYS]:
                a = [r[m] for r in present if r[m] is not None]
                b = [r[m] for r in absent if r[m] is not None]
                if len(a) >= 4 and len(b) >= 4:
                    # point-biserial correlation = Pearson r with the 0/1 label; Mann-Whitney for p
                    xs = a + b
                    ys = [1] * len(a) + [0] * len(b)
                    if np.std(xs) == 0:
                        continue
                    rpb, _ = stats.pearsonr(xs, ys)
                    _, p = stats.mannwhitneyu(a, b, alternative="two-sided")
                    entry["measures"].append({"measure": m, "label": MEASURE_LABELS[m], "r_pb": _r(rpb), "p": _r(p, 4),
                                              "mean_present": _r(np.mean(a), 2), "mean_absent": _r(np.mean(b), 2),
                                              "strength": _strength(rpb)})
            entry["measures"].sort(key=lambda e: -abs(e["r_pb"]))
        out["symptoms"].append(entry)
    return out


# ── 3. measure-to-measure matrix ──────────────────────────────────────────────
def measure_matrix(rows: list[dict]) -> dict:
    keys = KEY_MEASURES + [f"score.{d}" for d in DOMAIN_KEYS]
    n = len(keys)
    mat = [[None] * n for _ in range(n)]
    counts = [[0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i, n):
            xs, ys = _pairs([r[keys[i]] for r in rows], [r[keys[j]] for r in rows])
            counts[i][j] = counts[j][i] = len(xs)
            if i == j:
                mat[i][j] = 1.0
                continue
            if len(xs) >= MIN_N and np.std(xs) > 0 and np.std(ys) > 0:
                rho, _ = stats.spearmanr(xs, ys)
                mat[i][j] = mat[j][i] = _r(rho, 2)
    strongest = []
    for i in range(n):
        for j in range(i + 1, n):
            if mat[i][j] is not None and abs(mat[i][j]) >= 0.3:
                strongest.append({"a": MEASURE_LABELS[keys[i]], "b": MEASURE_LABELS[keys[j]], "rho": mat[i][j], "n": counts[i][j]})
    strongest.sort(key=lambda e: -abs(e["rho"]))
    return {"keys": keys, "labels": [MEASURE_LABELS[k] for k in keys], "spearman": mat, "n": len(rows),
            "strongest": strongest[:12]}


# ── 4. per-patient over time ──────────────────────────────────────────────────
def patient_over_time(rows: list[dict]) -> dict:
    """rows: one patient's screenings in time order."""
    keys = KEY_MEASURES + [f"score.{d}" for d in DOMAIN_KEYS]
    n = len(rows)
    out: dict = {"n_checks": n, "available": n >= MIN_N_PATIENT, "trends": [], "pairs": []}
    if n < MIN_N_PATIENT:
        return out
    t = np.array([(r["created_at"] - rows[0]["created_at"]).total_seconds() / 86400 for r in rows])
    series = {}
    for k in keys:
        vals = np.array([r[k] if r[k] is not None else np.nan for r in rows], float)
        ok = ~np.isnan(vals)
        if ok.sum() >= MIN_N_PATIENT and np.std(vals[ok]) > 0:
            series[k] = vals
            rho, p = stats.spearmanr(t[ok], vals[ok])
            slope = np.polyfit(t[ok], vals[ok], 1)[0]
            out["trends"].append({"measure": k, "label": MEASURE_LABELS[k], "rho_time": _r(rho), "p": _r(p, 4),
                                  "slope_per_30d": _r(slope * 30, 3), "direction": "rising" if rho > 0.3 else "falling" if rho < -0.3 else "flat"})
    out["trends"].sort(key=lambda e: -abs(e["rho_time"]))
    ks = list(series)
    for i in range(len(ks)):
        for j in range(i + 1, len(ks)):
            a, b = series[ks[i]], series[ks[j]]
            ok = ~np.isnan(a) & ~np.isnan(b)
            if ok.sum() >= MIN_N_PATIENT:
                rho, p = stats.spearmanr(a[ok], b[ok])
                if abs(rho) >= 0.6:
                    out["pairs"].append({"a": MEASURE_LABELS[ks[i]], "b": MEASURE_LABELS[ks[j]], "rho": _r(rho), "p": _r(p, 4), "n": int(ok.sum())})
    out["pairs"].sort(key=lambda e: -abs(e["rho"]))
    out["pairs"] = out["pairs"][:10]
    return out


def _native(o):
    """Convert NumPy scalars/arrays to plain Python so the payload serialises."""
    if isinstance(o, dict):
        return {k: _native(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_native(v) for v in o]
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    return o


# ── entry points ──────────────────────────────────────────────────────────────
def clinic_analytics(db: Session, patient_ids: list[int] | None = None) -> dict:
    rows = _rows(db, patient_ids)
    pstmt = select(Patient.id, Patient.sex)
    if patient_ids is not None:
        pstmt = pstmt.where(Patient.id.in_(patient_ids))
    sex_by_patient = {pid: (sex if sex in ("male", "female") else None) for pid, sex in db.execute(pstmt)}
    return _native({
        "n_screenings": len(rows),
        "n_patients": len({r["patient_id"] for r in rows}),
        "min_n": MIN_N,
        "pair_window_days": PAIR_WINDOW_DAYS,
        "clinical": voice_vs_clinical(db, rows, patient_ids, sex_by_patient),
        "self_report": voice_vs_selfreport(rows),
        "matrix": measure_matrix(rows),
        "note": ("Correlations describe association in this clinic's data, not causation, and depend on recording "
                 "conditions and case mix. Treat them as validation evidence to be confirmed in a proper study."),
    })


def patient_analytics(db: Session, patient_id: int) -> dict:
    return _native(patient_over_time(_rows(db, [patient_id])))
