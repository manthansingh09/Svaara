# Svaara 2.0: voice-based health screening

Svaara turns a 2-minute voice check into **early-warning risk indicators** for:

| Domain | What the voice shows | Suggested next step when flagged |
|---|---|---|
| **Anaemia / low haemoglobin** | pitch and loudness instability (jitter, shimmer), reduced clarity (HNR, CPPS), slowed articulation, plus fatigue/pallor/dizziness | Hb / CBC test |
| **Respiratory** | breathy voice (low HNR/CPPS), voice breaks, frequent breath pauses, plus cough/wheeze/breathlessness | Chest exam, SpO2, spirometry |
| **Voice disorder / neuromotor signs** | perturbation and noise measures, monotone speech, reduced loudness variation | ENT review, neurology if tremor |
| **Depression** (mental health) | flat intonation, slow speech, long and frequent pauses, plus PHQ-2 | Full PHQ-9, clinician assessment |
| **Anxiety / stress** (mental health) | raised pitch for age/sex, rapid speech, few pauses, plus GAD-2 | GAD-7, clinician assessment |

It is an **assistive screening tool**: it flags who may need a closer look and explains why. **It does not diagnose.** See [docs/CLINICAL_VALIDATION.md](docs/CLINICAL_VALIDATION.md) before any clinical use.

## What's in the box

- **Patient voice check** (`/screen`): mobile-first web app (installable as a PWA, works in iPhone Safari) in English and Hindi. It walks through consent, a sustained "aaa", reading a passage, optional PHQ-2/GAD-2 and symptom questions, then shows a plain-language result.
- **Doctor portal** (`/portal`): every patient sorted by risk; per-patient risk and voice-measure trends; full evidence for each check; review status and notes; printable summaries.
- **Clinical results and analytics**: doctors record reference values (Hb, PHQ-9, GAD-7, SpO2, FEV1, ENT diagnosis). The Analytics page then shows how voice measures correlate with them (Spearman/Pearson with p-values and CIs, sex- and age-adjusted partial correlations, ROC-AUC with the best cut-off), with self-report (PHQ-2/GAD-2 and symptoms), a measure-to-measure heatmap, and per-patient trends and co-movement over time.
- **Calibration from your own data**: `svaara calibrate` measures each indicator's AUC against recorded results and proposes clinic-specific thresholds and weights; `--apply` writes them and `svaara rescore` recomputes stored scores.
- **One-call API for apps**: `POST /api/v1/screenings` is the only call a patient app (iOS, Android, kiosk) needs. Swift client in [`ios/SvaaraClient.swift`](ios/SvaaraClient.swift).
- **Database**: SQLite for development, PostgreSQL in production (JSONB), migrations with Alembic.
- **No external APIs**: all analysis runs on your server, with no third-party services, API keys or system ffmpeg. The previous VAPI widget and Qdrant service are gone.
- **Deploy-ready**: Dockerfile (non-root, health check, migrations on start), docker-compose with Postgres, a Render blueprint, and GitHub Actions CI testing on both SQLite and Postgres.

## Why the engine was rewritten

| | Svaara 1.x | Svaara 2.0 |
|---|---|---|
| Voice measures | Praat via parselmouth (GPL) + librosa/numba | Pure **NumPy/SciPy**: license-clean, light, and the algorithms port directly to iOS (Accelerate/vDSP) |
| Agreement with Praat | n/a (was Praat) | Jitter, shimmer and HNR match Praat closely; CPPS calibrated to Praat's scale (table below) |
| Audio formats | WAV/MP3 only, needed a hard-coded ffmpeg path | WAV, FLAC, OGG, **M4A/AAC (iOS)**, **CAF**, **WebM/Opus**. Decoders ship inside the Python wheels |
| Browser recording | MediaRecorder (different format per browser, rejected on iPhone) | Web Audio API writes **16 kHz WAV on the device**, identical on every phone |
| Model | trained on synthetic data, shown with 97% "accuracy" | transparent literature-based rules with evidence, plus a **personal baseline** that catches change within each patient |
| Recording quality | none | quality gate (duration, level, clipping, noise, voicing) with retry guidance |
| Storage | in-memory Qdrant (lost on restart) | relational DB with full history, review workflow and audit fields |
| Endpoints for apps | 5 separate calls (analyze / store / compare / …) | **1 call** |

### Agreement with Praat (sustained /a/, synthetic voices with known perturbation)

| Synthetic voice (F0, jitter, shimmer, noise) | Jitter % (Svaara / Praat) | Shimmer % | HNR dB | CPPS dB |
|---|---|---|---|---|
| 110 Hz, 0.2%, 1%, 0.002 | 0.18 / 0.18 | 1.36 / 1.58 | 33.7 / 34.3 | 29.5 / 29.4 |
| 110 Hz, 0.5%, 3%, 0.01 | 0.46 / 0.45 | 4.06 / 4.32 | 22.8 / 23.3 | 25.8 / 24.5 |
| 110 Hz, 1.0%, 6%, 0.03 | 0.92 / 0.92 | 8.69 / 8.90 | 15.4 / 15.7 | 20.3 / 18.5 |
| 110 Hz, 2.0%, 10%, 0.06 | 2.25 / 1.84 | 15.04 / 14.71 | 9.6 / 9.6 | 14.7 / 13.8 |
| 210 Hz, 0.2%, 1%, 0.002 | 0.29 / 0.22 | 2.06 / 1.76 | 34.2 / 33.8 | 24.9 / 26.5 |
| 210 Hz, 0.5%, 3%, 0.01 | 0.56 / 0.51 | 5.28 / 5.24 | 23.8 / 23.3 | 22.2 / 22.2 |
| 210 Hz, 1.0%, 6%, 0.03 | 1.33 / 1.00 | 10.31 / 10.99 | 16.5 / 16.5 | 18.2 / 17.2 |
| 210 Hz, 2.0%, 10%, 0.06 | 3.05 / 2.15 | 15.29 / 16.13 | 11.2 / 11.0 | 13.4 / 13.3 |

CPPS uses a linear calibration onto Praat's scale (r = 0.95, mean absolute error 1.3 dB over 30 voices). Jitter for very rough, high-pitched voices reads somewhat above Praat. `tests/test_against_praat.py` re-checks all of this on every CI run.

## Quick start (development)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m svaara.cli seed-demo          # 50 synthetic patients with simulated lab results (~80 s); login demo@svaara.health / svaara-demo-2026
uvicorn svaara.main:app --reload
```

Open http://localhost:8000 (landing), `/portal` (doctors), `/screen` (patients) and `/api/docs` (interactive API). Browsers only allow microphone access on `https://` or `localhost`.

Run the tests: `pytest -q` (44 tests: signal processing, Praat agreement, scoring, analytics, API).

## Deploy

**Docker Compose (any VM)**

```bash
cp .env.example .env        # set SVAARA_SECRET_KEY, POSTGRES_PASSWORD, admin email/password
docker compose up -d --build
docker compose exec app python3 -m svaara.cli create-doctor --email dr@clinic.in --name "Dr. A. Rao"
```

Put it behind HTTPS (Caddy, Nginx or a cloud load balancer). The microphone only works over HTTPS.

**Render**: New → Blueprint → select the repo. `render.yaml` creates the web service and a Postgres database, and generates the secret key. Set `SVAARA_ADMIN_EMAIL` and `SVAARA_ADMIN_PASSWORD` when prompted.

**Anything else that runs containers** (Railway, Fly.io, AWS ECS, Cloud Run, Azure): build the Dockerfile and set `SVAARA_ENV=production`, `SVAARA_SECRET_KEY` and `SVAARA_DATABASE_URL`. Migrations run automatically on start, and the health check is `GET /healthz`.

Key settings (see `.env.example`):

| Variable | Default | Meaning |
|---|---|---|
| `SVAARA_DATABASE_URL` | `sqlite:///./data/svaara.db` | `postgresql://…` in production |
| `SVAARA_SECRET_KEY` | none (required in production) | signs doctor login tokens |
| `SVAARA_PATIENT_VISIBILITY` | `all` | `all`: every doctor sees every patient · `assigned`: doctors see their own (admins see all) |
| `SVAARA_STORE_AUDIO` | `false` | keep raw recordings (off for privacy; only features are stored) |
| `SVAARA_CORS_ORIGINS` | empty | extra web origins allowed to call the API (native apps don't need this) |
| `WEB_CONCURRENCY` | CPU count | gunicorn workers; analysis is CPU-bound, about 0.5–2 s per check |

## API

| Method & path | Who | Purpose |
|---|---|---|
| `POST /api/v1/screenings` | patient app (`X-Patient-Code`) or clinician (Bearer + `patient_id`) | analyse and store a check; returns a patient-safe summary (or the full result for clinicians) |
| `POST /api/v1/auth/login` | clinician | email + password → token |
| `GET /api/v1/patients` | clinician | list with risk filter, search and dashboard counts |
| `POST /api/v1/patients` | clinician | register a patient → access code `SV-XXXXXX` |
| `GET /api/v1/patients/{id}` | clinician | profile, history, risk and measure trends |
| `GET /api/v1/screenings/{id}` | clinician | full result: domain scores, evidence, measures, quality |
| `PATCH /api/v1/screenings/{id}` | clinician | review status (new / reviewed / follow-up / referred) and note |
| `POST /api/v1/patients/{id}/results` · `DELETE …/results/{rid}` | clinician | record / remove a clinical result (Hb, PHQ-9, GAD-7, SpO2, FEV1, ENT dx) |
| `GET /api/v1/analytics` | clinician | correlation analytics (also exportable as JSON) |
| `GET /healthz` | infra | liveness + database check |

Screening upload (multipart): `vowel` (≈5 s "aaa"), `speech` (10–40 s reading), `consent=true`, optional `questionnaire` JSON (`{"phq1":0-3,"phq2":0-3,"gad1":0-3,"gad2":0-3,"symptoms":["fatigue",…]}`) and `source`.

```bash
curl -X POST https://svaara.example/api/v1/screenings \
  -H "X-Patient-Code: SV-7K3P9Q" \
  -F vowel=@vowel.wav -F speech=@reading.m4a -F consent=true -F source=ios
```

## iOS integration

Two options, both in [docs/IOS_INTEGRATION.md](docs/IOS_INTEGRATION.md):
1. **Native**: add `ios/SvaaraClient.swift`, record with `SvaaraRecorder` (16 kHz WAV, iOS voice processing off) and call `SvaaraClient.submit(...)`.
2. **No native code**: open `https://your-server/screen?code=SV-XXXXXX` in Safari or a `WKWebView`. Users can also "Add to Home Screen" (PWA).

## Analytics and calibration

Open **Analytics** in the portal (or `GET /api/v1/analytics`). Four views:

| View | What it answers | Method |
|---|---|---|
| Voice vs clinical results | Do voice measures track real outcomes? | Each result is paired with the nearest voice check within 14 days. Spearman rho and Pearson r (95% CI) per measure; **partial correlation adjusted for sex and age** flags associations that are really confounding (e.g. pitch vs Hb, which is a sex effect); ROC-AUC of the domain score for the positive/negative label (Hb < 13/12 g/dL, PHQ-9 ≥ 10, GAD-7 ≥ 10, SpO2 < 94 %, FEV1 < 80 %) with sensitivity/specificity at the 35/60 bands and the Youden-optimal cut-off |
| Voice vs self-report | Which measures move with PHQ-2/GAD-2 and reported symptoms? | Spearman for questionnaire totals; point-biserial r and Mann-Whitney p for symptom presence |
| Measure matrix | How do measures relate to each other? | Spearman matrix across all usable checks, strongest pairs listed |
| Per patient (on the patient page) | Which of this patient's measures are drifting, and which move together? | Spearman with time and slope per 30 days; pairs with rho ≥ 0.6; needs 4 usable checks |

Correlations need at least 8 pairs and are reported with n so small samples are obvious. They describe association in your data, not causation.

**Calibrate the rules on your own patients** once results accumulate (at least 8 positive and 8 negative per domain, ideally 50+):

```bash
python -m svaara.cli calibrate            # dry run: AUC per indicator and proposed thresholds
python -m svaara.cli calibrate --apply    # writes data/calibration.json
python -m svaara.cli rescore              # recompute stored scores with the new rules
```

Normal/abnormal cut-offs become the medians of the negative and positive groups, and weights scale with each indicator's AUC. The ruleset recorded on every check gains a `+cal.<date>` suffix so results stay traceable. On the synthetic demo data this lifts the anaemia-score AUC from 0.75 to 0.84 (in-sample, so optimistic; a held-out evaluation is part of the validation plan).

## How a check is scored

1. **Quality gate**: too short, silent, clipped, noisy or unvoiced recordings are rejected with a reason, and the patient is asked to retry.
2. **Measures**: sustained vowel gives F0, jitter (local/RAP), shimmer (local/APQ3/dB), HNR (cross-correlation), CPPS, voice breaks and spectral balance. Speech gives speech and articulation rate (syllable nuclei), pause count/ratio/length, pitch variability and range (semitones), loudness variability and MFCCs.
3. **Domain scores (0–100)**: a weighted average of how far each indicator lies beyond its reference range, through a smooth saturating curve so one extreme value cannot dominate. Pitch norms are sex-specific and age-adjusted; speaking-rate thresholds relax for older adults. Bands: low < 35 ≤ moderate < 60 ≤ high. Every score lists its evidence and a confidence level based on data coverage and recording quality.
4. **Questionnaires**: a positive PHQ-2 or GAD-2 (≥ 3) lifts its domain to at least moderate. High mental-health risk shows the Tele-MANAS helpline (14416) to the patient.
5. **Personal baseline**: from the 4th check onward, each result is compared with the median of the patient's earlier checks. A rise of 15+ points is flagged as "worsening" and escalated, and individual measures that move more than 3 robust SDs are listed.

All thresholds live in [`svaara/scoring/engine.py`](svaara/scoring/engine.py) and are versioned (`ruleset` is stored with every check).

## Project layout

```
svaara/
  analysis/   audio decoding, YIN pitch, voice quality (jitter/shimmer/HNR/CPPS), prosody, quality gate
  scoring/    risk rules, questionnaires (PHQ-2, GAD-2, symptoms), personal baseline
  static/     patient app, doctor portal, PWA manifest, vendored Swagger UI (no CDNs)
  api.py      REST endpoints        models.py  SQLAlchemy models    service.py  screening workflow
  analytics.py correlations, partial correlations, ROC-AUC
  cli.py      create-doctor / reset-password / seed-demo / calibrate / rescore
migrations/   Alembic
ios/          Swift client
tests/        pytest suite (incl. Praat agreement)
```

## Security & privacy

- bcrypt-hashed passwords; signed, expiring tokens; patients use short access codes and never see raw scores.
- Strict Content-Security-Policy (no inline scripts, no third-party requests), no-store on API responses, and rate limits on login, bad codes and screenings.
- Raw audio is **not stored** by default; only derived measures are kept. Consent is required on every check.
- For deployment in India, align with the DPDP Act 2023 (consent, purpose limitation, retention) and your institution's data policies.

## License & attribution

Svaara code: add your chosen license. Swagger UI (Apache-2.0) is vendored in `svaara/static/vendor/swagger`. Praat/parselmouth (GPL-3.0) is used **only in tests** as a reference and is not distributed with the app.

## Screenshots

The 2.1.1 interface follows the Quiet Gesture UI/UX guidelines; see [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md).

| Landing page | Clinician dashboard | Voice check detail |
|---|---|---|
| ![](docs/screenshots/landing.jpg) | ![](docs/screenshots/clinician-dashboard.jpg) | ![](docs/screenshots/screening-detail.jpg) |

| Patient trends | Analytics: voice vs clinical results | Analytics: measure matrix |
|---|---|---|
| ![](docs/screenshots/patient-trends.jpg) | ![](docs/screenshots/analytics-clinical.jpg) | ![](docs/screenshots/analytics-matrix.jpg) |

| Patient app: consent | Patient app: result | Dashboard on a phone | Dark mode |
|---|---|---|---|
| ![](docs/screenshots/patient-consent-mobile.jpg) | ![](docs/screenshots/patient-result-mobile.jpg) | ![](docs/screenshots/clinician-dashboard-mobile.jpg) | ![](docs/screenshots/clinician-dashboard-dark.jpg) |

*All data shown is synthetic (generated voices, fictional names), not real patients.*
