# Clinical validation: what is and isn't established

## Validated in this repository
- **Signal measures**: F0, jitter, shimmer and HNR agree closely with Praat, the reference tool behind most published voice norms. CPPS is calibrated onto Praat's scale. See `tests/test_against_praat.py` and the table in the README.
- **Behaviour on controlled inputs**: synthetic voices with more perturbation, breathiness, slower speech or flatter intonation produce the expected changes in measures and domain scores (`tests/test_analysis.py`, `tests/test_scoring.py`).
- **Robustness**: decoding of iPhone/browser formats, rejection of silent, clipped, short and noisy recordings, JSON-safe output, and long uploads (tests).

## Not yet established
- **Diagnostic accuracy** (sensitivity, specificity, PPV) for anaemia, respiratory disease, voice disorders, depression or anxiety **in any real population**. The reference ranges come from the voice literature and Praat/MDVP conventions, not from patients screened with Svaara.
- **The demo data is synthetic** (generated voices). It demonstrates the software and must never be presented as clinical evidence.

## Recommended validation study
1. **Ethics approval and informed consent** (institutional ethics committee). Follow the DPDP Act 2023 for data handling.
2. **Reference standards** collected on the same day as the voice check:
   - Anaemia: haemoglobin from a CBC (WHO cut-offs by age, sex and pregnancy).
   - Depression / anxiety: PHQ-9 and GAD-7, ideally plus a clinician interview.
   - Respiratory: spirometry and/or physician diagnosis; SpO2.
   - Voice disorders: ENT examination / laryngoscopy.
3. **Sample**: aim for at least 100 positive cases per condition, with the clinic's real devices, rooms and languages (Hindi plus regional languages).
4. **Analysis**: record each reference result in the portal (patient page → Clinical result). The Analytics page then gives Spearman/Pearson correlations, sex- and age-adjusted partial correlations (to catch confounding), and ROC-AUC with confidence intervals and the Youden cut-off for each domain. `GET /api/v1/analytics` exports everything as JSON for a statistician. Check subgroup performance (sex, age, device, language) and prefer high-sensitivity operating points for screening.
5. **Calibrate and re-test**: `svaara calibrate --apply` re-fits thresholds and weights from your results; `svaara rescore` recomputes stored scores. The AUC it prints afterwards is in-sample and optimistic, so hold out part of the data (e.g. by patient) and evaluate the calibrated rules on it before adopting them. Every stored check records the ruleset (and calibration version) that produced it.
6. **Prospective pilot**: run Svaara alongside usual care, track referral yield and missed cases, and keep the clinician in the loop for every flag.

## Regulatory note
In India, software intended for diagnosis or screening of disease can be regulated as a medical device by CDSCO under the Medical Devices Rules, 2017. Until the intended use, risk class and evidence are settled with a regulatory advisor, present Svaara as a **research / wellness screening aid with clinician oversight**, as the app's disclaimers do.
