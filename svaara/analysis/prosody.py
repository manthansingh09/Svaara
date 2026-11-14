"""Speech (reading / free talk) measures used for mental-health and
respiratory screening: speaking rate, pausing, pitch and loudness variability,
plus MFCC summaries.

Syllable nuclei follow de Jong & Wempe (2009): intensity peaks inside voiced
speech that rise at least 2 dB above the preceding dip.
"""
from __future__ import annotations

import numpy as np
from scipy.fft import dct

from .audio import frame_rms_db, frame_signal
from .pitch import PitchTrack

HOP_S = 0.010
MIN_PAUSE_S = 0.25


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    v = np.r_[0, mask.astype(int), 0]
    d = np.diff(v)
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))


def mel_filterbank(sr: int, n_fft: int, n_mels: int = 26, fmin: float = 20, fmax: float | None = None) -> np.ndarray:
    fmax = fmax or sr / 2
    mel = lambda f: 2595 * np.log10(1 + f / 700)  # noqa: E731
    imel = lambda m: 700 * (10 ** (m / 2595) - 1)  # noqa: E731
    pts = imel(np.linspace(mel(fmin), mel(fmax), n_mels + 2))
    bins = np.floor((n_fft + 1) * pts / sr).astype(int)
    fb = np.zeros((n_mels, n_fft // 2 + 1))
    for m in range(1, n_mels + 1):
        l, c, r = bins[m - 1], bins[m], bins[m + 1]
        if c > l:
            fb[m - 1, l:c] = (np.arange(l, c) - l) / (c - l)
        if r > c:
            fb[m - 1, c:r] = (r - np.arange(c, r)) / (r - c)
    return fb


def mfcc(y: np.ndarray, sr: int, n_mfcc: int = 13) -> np.ndarray:
    win, hop, n_fft = int(0.025 * sr), int(HOP_S * sr), 512
    pre = np.append(y[0], y[1:] - 0.97 * y[:-1])
    frames = frame_signal(pre.astype(np.float64), win, hop) * np.hamming(win)
    power = np.abs(np.fft.rfft(frames, n_fft, axis=1)) ** 2 / n_fft
    mel_e = np.log(power @ mel_filterbank(sr, n_fft).T + 1e-10)
    return dct(mel_e, type=2, axis=1, norm="ortho")[:, :n_mfcc]


def speech_activity(db: np.ndarray) -> np.ndarray:
    floor, peak = np.percentile(db, 10), np.percentile(db, 97)
    thr = floor + max(6.0, 0.35 * (peak - floor))
    act = db > thr
    # bridge sub-pause gaps and drop blips shorter than 50 ms
    for s, e in _runs(~act):
        if (e - s) * HOP_S < MIN_PAUSE_S and s > 0 and e < len(act):
            act[s:e] = True
    for s, e in _runs(act):
        if (e - s) * HOP_S < 0.05:
            act[s:e] = False
    return act


def syllable_nuclei(db: np.ndarray, voiced: np.ndarray, active: np.ndarray, min_dip_db: float = 2.0) -> int:
    k = np.ones(5) / 5
    sm = np.convolve(db, k, mode="same")
    count, last_dip = 0, sm[0]
    for i in range(1, len(sm) - 1):
        last_dip = min(last_dip, sm[i])
        if sm[i] > sm[i - 1] and sm[i] >= sm[i + 1] and voiced[i] and active[i]:
            if sm[i] - last_dip >= min_dip_db:
                count += 1
                last_dip = sm[i]
    return count


def analyze_speech(y: np.ndarray, sr: int, track: PitchTrack) -> dict:
    db = frame_rms_db(y, sr, 0.025, HOP_S)
    n = min(len(db), len(track.voiced))
    db, voiced = db[:n], track.voiced[:n]
    active = speech_activity(db)
    runs = _runs(active)
    out: dict = {}
    if not runs:
        return {"usable": False}
    span_s, span_e = runs[0][0], runs[-1][1]
    total_s = (span_e - span_s) * HOP_S
    pauses = [(e - s) * HOP_S for s, e in _runs(~active[span_s:span_e]) if (e - s) * HOP_S >= MIN_PAUSE_S]
    phonation_s = active[span_s:span_e].sum() * HOP_S
    nuclei = syllable_nuclei(db, voiced, active)

    f0 = track.f0[:n][voiced & active]
    st = 12 * np.log2(f0 / 100.0) if f0.size else np.array([])
    act_db = db[active]
    out.update(
        usable=bool(total_s >= 3 and f0.size >= 20),
        speaking_time_s=round(float(total_s), 2),
        speech_rate_syl_s=float(nuclei / total_s) if total_s > 0 else 0.0,
        articulation_rate_syl_s=float(nuclei / phonation_s) if phonation_s > 0 else 0.0,
        pause_count=len(pauses),
        pauses_per_min=float(60 * len(pauses) / total_s) if total_s > 0 else 0.0,
        mean_pause_s=float(np.mean(pauses)) if pauses else 0.0,
        pause_ratio=float(sum(pauses) / total_s) if total_s > 0 else 0.0,
        f0_mean_hz=float(np.mean(f0)) if f0.size else 0.0,
        f0_sd_st=float(np.std(st)) if st.size else 0.0,
        f0_range_st=float(np.percentile(st, 95) - np.percentile(st, 5)) if st.size else 0.0,
        intensity_sd_db=float(np.std(act_db)) if act_db.size else 0.0,
        voiced_ratio=float(voiced[span_s:span_e].mean()),
    )
    m = mfcc(y, sr)[:n][active]
    if m.size:
        out["mfcc_mean"] = [round(float(v), 3) for v in m.mean(axis=0)]
        out["mfcc_sd"] = [round(float(v), 3) for v in m.std(axis=0)]
    return out
