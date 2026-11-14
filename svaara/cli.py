"""Admin CLI.

  python -m svaara.cli create-doctor --email dr@clinic.in --name "Dr. A. Rao" [--admin]
  python -m svaara.cli reset-password --email dr@clinic.in
  python -m svaara.cli seed-demo            # demo doctor + synthetic patients (never in production)
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np

from sqlalchemy import select

from .config import get_settings
from .db import Base, SessionLocal, engine
from .models import Doctor, Patient
from .security import hash_password


def _password(args) -> str:
    pw = os.environ.get("SVAARA_NEW_PASSWORD") or args.password
    if not pw:
        pw = getpass.getpass("Password: ")
        if pw != getpass.getpass("Repeat password: "):
            sys.exit("Passwords do not match.")
    if len(pw) < 10:
        sys.exit("Use a password of at least 10 characters.")
    return pw


def create_doctor(args) -> None:
    with SessionLocal() as db:
        if db.scalar(select(Doctor).where(Doctor.email == args.email.lower())):
            sys.exit("A doctor with that email already exists.")
        db.add(Doctor(email=args.email.lower(), full_name=args.name, password_hash=hash_password(_password(args)),
                      is_admin=args.admin))
        db.commit()
    print(f"Created {'admin' if args.admin else 'doctor'} {args.email}")


def reset_password(args) -> None:
    with SessionLocal() as db:
        doc = db.scalar(select(Doctor).where(Doctor.email == args.email.lower()))
        if not doc:
            sys.exit("No such doctor.")
        doc.password_hash = hash_password(_password(args))
        db.commit()
    print("Password updated.")


# synthetic demo profiles: (name, sex, birth_year, vowel kwargs, speech kwargs, questionnaire, drift)
DEMO = [
    ("Ravi Kumar", "male", 1979, dict(f0=118), dict(f0=118), {"phq1": 0, "phq2": 0, "gad1": 0, "gad2": 1}, None),
    ("Sunita Sharma", "female", 1986, dict(f0=212, jitter=0.011, shimmer=0.065, noise=0.03),
     dict(f0=212, syllable_rate=3.1, jitter=0.011, shimmer=0.065, noise=0.03), {"symptoms": ["fatigue", "pallor", "dizziness"]}, "anaemia"),
    ("Meera Iyer", "female", 1995, dict(f0=205), dict(f0=205, syllable_rate=2.5, pitch_var_st=0.7, pause_every_s=1.8,
     pause_len_s=1.2, intensity_var=0.05), {"phq1": 2, "phq2": 2, "symptoms": ["sleep"]}, None),
    ("Arjun Mehta", "male", 1990, dict(f0=150, jitter=0.006), dict(f0=152, syllable_rate=5.9, pitch_var_st=4.4,
     pause_every_s=5, pause_len_s=0.25), {"gad1": 2, "gad2": 2}, None),
    ("Abdul Rahman", "male", 1958, dict(f0=125, noise=0.035, shimmer=0.05), dict(f0=125, noise=0.03, pause_every_s=1.4,
     pause_len_s=0.6), {"symptoms": ["cough", "breathless"]}, None),
    ("Lakshmi Nair", "female", 1952, dict(f0=190, jitter=0.012, shimmer=0.06, tremor_hz=5.0),
     dict(f0=190, pitch_var_st=0.9, intensity_var=0.05), {"symptoms": ["hoarse"]}, None),
    ("Priya Singh", "female", 2001, dict(f0=220), dict(f0=220), {"phq1": 0, "phq2": 1}, None),
    ("Vikram Rao", "male", 1972, dict(f0=112), dict(f0=112), {}, "depression"),
    ("Fatima Sheikh", "female", 1989, dict(f0=208), dict(f0=208), {"symptoms": []}, None),
    ("Rohan Das", "male", 1999, dict(f0=128), dict(f0=128, syllable_rate=4.6), {"gad1": 1, "gad2": 1}, None),
]


def _latent_to_params(rng, sex, age, hb, phq9, gad7, spo2):
    """Map simulated clinical values to synthetic-voice parameters (with noise),
    so the demo population shows realistic, imperfect correlations."""
    a = float(np.clip((12.5 - hb) / 4.0, 0, 1))          # anaemia severity
    d = float(np.clip(phq9 / 27.0, 0, 1))                 # depression severity
    x = float(np.clip(gad7 / 21.0, 0, 1))                 # anxiety severity
    r = float(np.clip((95.0 - spo2) / 8.0, 0, 1))         # respiratory severity
    n = lambda sd: rng.normal(0, sd)  # noqa: E731
    base_f0 = (118 if sex == "male" else 205) * (1 + n(0.08)) * (1 + 0.18 * x)
    if age > 60:
        base_f0 *= 1 + (0.04 if sex == "male" else -0.05) * (age - 60) / 10
    vowel = dict(f0=base_f0, jitter=max(0.002, 0.0035 + 0.011 * a + 0.004 * r + n(0.0015)),
                 shimmer=max(0.01, 0.022 + 0.06 * a + 0.03 * r + n(0.008)),
                 noise=max(0.002, 0.006 + 0.028 * a + 0.03 * r + n(0.004)))
    speech = dict(f0=base_f0 * (1 + n(0.03)), jitter=vowel["jitter"], shimmer=vowel["shimmer"], noise=vowel["noise"],
                  syllable_rate=max(1.6, 4.3 - 1.1 * a - 1.8 * d + 1.4 * x - 0.3 * max(0, age - 60) / 10 + n(0.35)),
                  pitch_var_st=max(0.4, 3.0 - 2.3 * d + 1.4 * x + n(0.4)),
                  pause_every_s=max(1.2, 2.6 - 0.9 * d - 0.6 * r + 1.2 * x + n(0.3)),
                  pause_len_s=max(0.2, 0.42 + 0.9 * d + 0.2 * r + n(0.08)),
                  intensity_var=max(0.04, 0.25 - 0.18 * d + n(0.04)))
    return vowel, speech


_FIRST = ["Aarav", "Vihaan", "Aditya", "Sai", "Ishaan", "Kabir", "Rohan", "Dev", "Ananya", "Diya", "Saanvi", "Myra",
          "Aadhya", "Kiara", "Riya", "Pooja", "Neha", "Kavya", "Suresh", "Mahesh", "Ramesh", "Geeta", "Kamla", "Savita",
          "Imran", "Farhan", "Zoya", "Joseph", "Mary", "Harpreet"]
_LAST = ["Patel", "Shah", "Verma", "Gupta", "Reddy", "Nair", "Khan", "Joshi", "Desai", "Yadav", "Chauhan", "Pillai",
         "Bose", "Mishra", "Kulkarni", "Fernandes", "Sethi", "Rawat", "Dubey", "Menon"]


def seed_demo(args) -> None:
    from . import synth
    from .analysis.audio import write_wav_bytes
    from .models import ClinicalResult
    from .service import run_screening

    if get_settings().is_production and not args.force:
        sys.exit("Refusing to seed demo data in production (use --force if you really mean it).")
    Base.metadata.create_all(engine)
    rng = np.random.default_rng(2026)
    with SessionLocal() as db:
        doc = db.scalar(select(Doctor).where(Doctor.email == "demo@svaara.health"))
        if not doc:
            doc = Doctor(email="demo@svaara.health", full_name="Dr. Demo Clinician",
                         password_hash=hash_password("svaara-demo-2026"), is_admin=True)
            db.add(doc)
            db.commit()
        now = datetime.now(timezone.utc)

        # ── named story patients (hand-written trajectories) ──
        for i, (name, sex, by, vk, sk, q, drift) in enumerate(DEMO):
            if db.scalar(select(Patient).where(Patient.full_name == name)):
                continue
            p = Patient(full_name=name, sex=sex, birth_year=by, doctor_id=doc.id, external_id=f"MRN-{1040 + i}",
                        notes="Synthetic demo patient - generated voice, not a real person.")
            db.add(p)
            db.commit()
            n_visits = 5 if drift else 3
            for k in range(n_visits):
                when = now - timedelta(days=14 * (n_visits - 1 - k) + i)
                v, s, qq = dict(vk), dict(sk), dict(q)
                if drift == "anaemia":
                    frac = k / (n_visits - 1)
                    v.update(jitter=0.003 + 0.009 * frac, shimmer=0.02 + 0.05 * frac, noise=0.005 + 0.03 * frac)
                    s.update(jitter=v["jitter"], shimmer=v["shimmer"], noise=v["noise"], syllable_rate=4.2 - 1.1 * frac)
                    qq = {"symptoms": ["fatigue", "pallor"]} if k >= n_visits - 2 else {"symptoms": []}
                    db.add(ClinicalResult(patient_id=p.id, kind="hb_g_dl", value=round(13.2 - 3.4 * frac, 1),
                                          measured_at=when + timedelta(days=1), recorded_by=doc.id))
                if drift == "depression":
                    frac = k / (n_visits - 1)
                    s.update(syllable_rate=4.2 - 1.6 * frac, pitch_var_st=3.0 - 2.2 * frac,
                             pause_len_s=0.45 + 0.8 * frac, pause_every_s=2.5 - 0.7 * frac)
                    qq = {"phq1": 1 + (k >= 3), "phq2": 1 + (k >= 3)} if k >= 2 else {"phq1": 0, "phq2": 0}
                    db.add(ClinicalResult(patient_id=p.id, kind="phq9", value=round(3 + 14 * frac),
                                          measured_at=when + timedelta(days=1), recorded_by=doc.id))
                vowel = write_wav_bytes(synth.vowel(seed=i * 10 + k, **v))
                speech = write_wav_bytes(synth.speech(duration=16, seed=i * 10 + k, **s))
                sc = run_screening(db, p, vowel, speech, qq, source=["web", "ios", "clinic"][k % 3], created_at=when)
                if k < n_visits - 1 and sc.overall_level != "low":
                    sc.status, sc.review_note, sc.reviewed_by, sc.reviewed_at = (
                        "reviewed", "Discussed with patient; follow up next visit.", doc.id, when + timedelta(hours=5))
                    db.commit()
            print(f"  {name}: {n_visits} screenings, latest {p.last_level}")

        # ── population with simulated clinical results (for the analytics page) ──
        n_pop = int(args.population)
        existing = db.scalar(select(Patient).where(Patient.external_id == "POP-0001"))
        if n_pop and not existing:
            for i in range(n_pop):
                sex = "female" if rng.random() < 0.55 else "male"
                age = int(np.clip(rng.normal(42, 15), 18, 85))
                # latent clinical state
                hb = float(np.clip(rng.normal(12.2 if sex == "female" else 13.8, 1.8), 6.5, 17.5))
                phq9 = int(np.clip(rng.gamma(1.6, 3.2), 0, 27))
                gad7 = int(np.clip(0.5 * phq9 + rng.gamma(1.3, 2.5), 0, 21))
                spo2 = float(np.clip(rng.normal(97, 1.6) - (3 if rng.random() < 0.15 else 0), 86, 100))
                name = f"{rng.choice(_FIRST)} {rng.choice(_LAST)}"
                p = Patient(full_name=name, sex=sex, birth_year=now.year - age, doctor_id=doc.id,
                            external_id=f"POP-{i + 1:04d}", notes="Synthetic demo patient - generated voice, not a real person.")
                db.add(p)
                db.commit()
                n_visits = int(rng.integers(1, 5))
                for k in range(n_visits):
                    when = now - timedelta(days=int(rng.integers(0, 120)))
                    vk, sk = _latent_to_params(rng, sex, age, hb + rng.normal(0, 0.4), phq9 + rng.normal(0, 1.5),
                                               gad7 + rng.normal(0, 1.5), spo2 + rng.normal(0, 0.5))
                    phq2 = int(np.clip(round(phq9 / 4.5 + rng.normal(0, 0.7)), 0, 6))
                    gad2 = int(np.clip(round(gad7 / 3.5 + rng.normal(0, 0.7)), 0, 6))
                    syms = []
                    if rng.random() < 0.15 + 0.6 * max(0, (12.5 - hb) / 4): syms.append("fatigue")
                    if rng.random() < 0.05 + 0.5 * max(0, (12.5 - hb) / 4): syms.append("pallor")
                    if rng.random() < 0.05 + 0.5 * max(0, (12.5 - hb) / 4): syms.append("dizziness")
                    if rng.random() < 0.05 + 0.6 * max(0, (95 - spo2) / 8): syms.append("breathless")
                    if rng.random() < 0.05 + 0.5 * max(0, (95 - spo2) / 8): syms.append("cough")
                    if rng.random() < 0.1 + 0.5 * phq9 / 27: syms.append("sleep")
                    q = {"phq1": min(3, phq2 // 2 + phq2 % 2), "phq2": phq2 // 2, "gad1": min(3, gad2 // 2 + gad2 % 2),
                         "gad2": gad2 // 2, "symptoms": syms}
                    vowel = write_wav_bytes(synth.vowel(seed=1000 + i * 10 + k, **vk))
                    speech = write_wav_bytes(synth.speech(duration=14, seed=1000 + i * 10 + k, **sk))
                    run_screening(db, p, vowel, speech, q, source=["web", "ios", "clinic"][int(rng.integers(0, 3))], created_at=when)
                    # clinical results recorded within a few days of some checks
                    if rng.random() < 0.7:
                        db.add(ClinicalResult(patient_id=p.id, kind="hb_g_dl", value=round(hb + rng.normal(0, 0.3), 1),
                                              measured_at=when + timedelta(days=int(rng.integers(0, 4))), recorded_by=doc.id))
                    if rng.random() < 0.55:
                        db.add(ClinicalResult(patient_id=p.id, kind="phq9", value=int(np.clip(phq9 + rng.normal(0, 1.5), 0, 27)),
                                              measured_at=when + timedelta(days=int(rng.integers(0, 4))), recorded_by=doc.id))
                    if rng.random() < 0.45:
                        db.add(ClinicalResult(patient_id=p.id, kind="gad7", value=int(np.clip(gad7 + rng.normal(0, 1.5), 0, 21)),
                                              measured_at=when + timedelta(days=int(rng.integers(0, 4))), recorded_by=doc.id))
                    if rng.random() < 0.4:
                        db.add(ClinicalResult(patient_id=p.id, kind="spo2_pct", value=round(spo2 + rng.normal(0, 0.4), 1),
                                              measured_at=when, recorded_by=doc.id))
                    db.commit()
                if (i + 1) % 10 == 0:
                    print(f"  population: {i + 1}/{n_pop} patients")
    print("Demo ready. Log in as demo@svaara.health / svaara-demo-2026")


def calibrate(args) -> None:
    """Measure how well each indicator separates positive from negative clinical
    results in this clinic's data and propose thresholds/weights per domain."""
    import json
    from datetime import timedelta

    from .analytics import PAIR_WINDOW_DAYS, roc_auc
    from .models import RESULT_KINDS, ClinicalResult, Screening
    from .scoring.engine import DOMAINS, RULESET_VERSION

    min_each = int(args.min_each)
    proposal = {"version": datetime.now(timezone.utc).strftime("%Y%m%d"), "ruleset": RULESET_VERSION, "domains": {}}
    with SessionLocal() as db:
        patients = {p.id: p for p in db.scalars(select(Patient))}
        screenings = db.scalars(select(Screening).where(Screening.overall_level != "insufficient_data")).all()
        by_patient: dict[int, list] = {}
        for sc in screenings:
            by_patient.setdefault(sc.patient_id, []).append(sc)
        for kind, meta in RESULT_KINDS.items():
            domain = meta["domain"]
            pairs = []
            for res in db.scalars(select(ClinicalResult).where(ClinicalResult.kind == kind)):
                cands = by_patient.get(res.patient_id) or []
                if not cands:
                    continue
                best = min(cands, key=lambda s_: abs((s_.created_at - res.measured_at).total_seconds()))
                if abs(best.created_at - res.measured_at) > timedelta(days=PAIR_WINDOW_DAYS):
                    continue
                sex = patients[res.patient_id].sex
                if "positive_below" in meta:
                    cut = meta["positive_below"].get(sex if sex in ("male", "female") else None, meta["positive_below"][None])
                    label = int(res.value < cut)
                else:
                    label = int(res.value >= meta["positive_at_or_above"])
                pairs.append((best, label))
            n_pos, n_neg = sum(l for _, l in pairs), sum(1 - l for _, l in pairs)
            print(f"\n== {meta['label']} -> {domain} domain: {len(pairs)} paired checks ({n_pos} positive, {n_neg} negative)")
            if n_pos < min_each or n_neg < min_each:
                print(f"   skipped: need at least {min_each} positive and {min_each} negative paired results")
                continue
            dom_scores = [s_.scores["domains"][domain].get("score") for s_, _ in pairs]
            ok = [(sc_, l) for sc_, (_, l) in zip(dom_scores, pairs) if sc_ is not None]
            auc = roc_auc([a for a, _ in ok], [l for _, l in ok])
            print(f"   current {domain} score: AUC {auc.get('auc')} (95% CI {auc.get('ci95')}); best cut-off {auc.get('best')}")
            table, out = [], {}
            for ind in DOMAINS[domain]["indicators"]:
                if not ind.key.startswith(("vowel.", "speech.")):
                    continue
                vals = [(s_.features.get(ind.key), l) for s_, l in pairs if s_.features.get(ind.key) is not None]
                if len(vals) < 2 * min_each:
                    continue
                x = np.array([v for v, _ in vals], float); y = np.array([l for _, l in vals])
                a = roc_auc(list(x if ind.direction == "high" else -x), list(y))
                if not a.get("available"):
                    continue
                neg, pos = x[y == 0], x[y == 1]
                # normal = typical value among negatives; abnormal = typical value among positives
                normal, abnormal = float(np.median(neg)), float(np.median(pos))
                sep = (abnormal > normal) if ind.direction == "high" else (abnormal < normal)
                weight = round(0.02 + 0.8 * (a["auc"] - 0.5), 3) if a["auc"] > 0.55 else 0.02  # AUC .6->.10, .8->.26, .95->.38
                table.append((ind.key, a["auc"], ind.normal, ind.abnormal, normal, abnormal, ind.weight, weight, sep))
                if sep and a["auc"] >= 0.55:
                    out[ind.key] = {"normal": round(normal, 4), "abnormal": round(abnormal, 4), "weight": weight,
                                    "auc": a["auc"], "n": int(len(vals))}
            print(f"   {'indicator':34s} {'AUC':>5s}  {'normal':>9s} {'abnormal':>9s} -> {'normal':>9s} {'abnormal':>9s}   {'w':>5s} -> {'w':>5s}")
            for k, auc_i, n0, a0, n1, a1, w0, w1, sep in table:
                flag = "" if sep else "  (no separation, kept as is)"
                print(f"   {k:34s} {auc_i:5.2f}  {n0:9.3f} {a0:9.3f} -> {n1:9.3f} {a1:9.3f}   {w0:5.2f} -> {w1:5.2f}{flag}")
            if out:
                proposal["domains"][domain] = out
    if not proposal["domains"]:
        print("\nNothing to calibrate yet. Record clinical results (Hb, PHQ-9, ...) for screened patients first.")
        return
    if args.apply:
        path = get_settings().calibration_file
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(proposal, fh, indent=1)
        print(f"\nWrote {path}. Restart the app to use it (ruleset becomes {RULESET_VERSION}+cal.{proposal['version']}).")
        print("Review the numbers above before relying on them; calibration on < 50 results per class is fragile.")
    else:
        print("\nDry run. Add --apply to write data/calibration.json.")


def rescore(args) -> None:
    """Recompute scores for all stored screenings with the current rules/calibration
    (analysis features are kept; only scores change)."""
    from .models import Screening
    from .scoring import score_screening
    from .scoring.engine import load_calibration

    load_calibration(get_settings().calibration_file)
    n = 0
    with SessionLocal() as db:
        for p in db.scalars(select(Patient)):
            history = []
            age = (datetime.now(timezone.utc).year - p.birth_year) if p.birth_year else None
            sex = p.sex if p.sex in ("male", "female") else None
            for sc in p.screenings:
                q = (sc.questionnaire or {}).get("scored")
                scores = score_screening(sc.analysis, q, sex, history, age=age)
                flat = scores.pop("flat_features")
                sc.scores, sc.features, sc.ruleset, sc.overall_level = scores, flat, scores["ruleset"], scores["overall_level"]
                if sc.overall_level != "insufficient_data":
                    history.append({"features": flat, "domain_scores": {d: v["score"] for d, v in scores["domains"].items() if v.get("score") is not None}})
                    p.last_level = sc.overall_level
                n += 1
            db.commit()
    print(f"Rescored {n} screenings.")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="svaara")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-doctor")
    c.add_argument("--email", required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--admin", action="store_true")
    c.add_argument("--password", help="prefer the interactive prompt or SVAARA_NEW_PASSWORD")
    c.set_defaults(fn=create_doctor)
    r = sub.add_parser("reset-password")
    r.add_argument("--email", required=True)
    r.add_argument("--password")
    r.set_defaults(fn=reset_password)
    s = sub.add_parser("seed-demo")
    s.add_argument("--force", action="store_true")
    s.add_argument("--population", default=40, help="extra synthetic patients with simulated lab results (0 to skip)")
    s.set_defaults(fn=seed_demo)
    c2 = sub.add_parser("calibrate", help="propose thresholds from recorded clinical results")
    c2.add_argument("--apply", action="store_true")
    c2.add_argument("--min-each", default=8, help="minimum positive and negative results per domain")
    c2.set_defaults(fn=calibrate)
    r2 = sub.add_parser("rescore", help="recompute all scores with the current rules/calibration")
    r2.set_defaults(fn=rescore)
    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
