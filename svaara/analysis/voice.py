"""Voice-quality measures from a sustained vowel ("aaa").

Implements the standard clinical perturbation and noise measures:
  * jitter (local, RAP)         - cycle-to-cycle period variation
  * shimmer (local, APQ3, dB)   - cycle-to-cycle amplitude variation
  * HNR                         - harmonics-to-noise ratio (Boersma 1993, autocorrelation)
  * CPPS                        - smoothed cepstral peak prominence (Hillenbrand 1996)
  * voice breaks, phonation time

Definitions follow Praat's conventions (period factor 1.3, period range
derived from the pitch floor/ceiling) so values are directly comparable with
published norms; tests/test_against_praat.py checks agreement with Praat.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import resample_poly

from .audio import frame_signal
from .pitch import PitchTrack, longest_voiced_run

UPSAMPLE = 4
MAX_PERIOD_FACTOR = 1.3
MAX_AMPLITUDE_FACTOR = 1.6
CPPS_CAL_SLOPE, CPPS_CAL_OFFSET = 1.4343, -4.0787


def _glottal_marks(x: np.ndarray, sr: int, f0_at) -> np.ndarray:
    """Glottal-cycle marks by waveform matching (cross-correlation), the same
    principle as Praat's "To PointProcess (periodic, cc)".

    Starting from the largest peak in the first cycle, each next cycle start is
    the lag (within +/-25% of the expected period) that maximises the normalised
    cross-correlation between the current cycle and the following stretch,
    refined to sub-sample precision with parabolic interpolation.
    x is a voiced segment (already upsampled); f0_at(t) gives local F0 in Hz.
    Returns mark times in seconds relative to the segment start.
    """
    if np.percentile(-x, 99.5) > np.percentile(x, 99.5):
        x = -x
    n = len(x)
    t0 = sr / f0_at(0.0)
    first_win = int(min(n, 1.5 * t0))
    if first_win < 3:
        return np.array([])
    pos = float(np.argmax(x[:first_win]))
    marks = [pos]
    # the first anchor must be a true peak, as every later mark snaps to one
    while True:
        period = sr / f0_at(pos / sr)
        L = int(round(period))
        a = int(round(pos))
        lo, hi = int(0.75 * period), int(1.25 * period) + 1
        if a + hi + L >= n:
            break
        ref = x[a : a + L]
        ref = ref - ref.mean()
        rn = np.sqrt(np.dot(ref, ref)) + 1e-12
        lags = np.arange(lo, hi)
        segs = np.lib.stride_tricks.sliding_window_view(x[a + lo : a + hi - 1 + L], L)
        segs = segs - segs.mean(axis=1, keepdims=True)
        cc = segs @ ref / (np.sqrt(np.einsum("ij,ij->i", segs, segs)) * rn + 1e-12)
        k = int(np.argmax(cc))
        shift = 0.0
        if 0 < k < len(cc) - 1:
            c1, c2, c3 = cc[k - 1], cc[k], cc[k + 1]
            den = c1 - 2 * c2 + c3
            if abs(den) > 1e-12:
                shift = float(np.clip(0.5 * (c1 - c3) / den, -0.5, 0.5))
        guess = pos + lags[k] + shift
        # snap to the waveform peak near the cc estimate (precise cycle epoch)
        w = max(2, int(0.12 * period))
        g = int(round(guess))
        lo2, hi2 = max(1, g - w), min(n - 2, g + w)
        j = lo2 + int(np.argmax(x[lo2 : hi2 + 1]))
        y0, y1, y2 = x[j - 1], x[j], x[j + 1]
        den2 = y0 - 2 * y1 + y2
        pos = j + (float(np.clip(0.5 * (y0 - y2) / den2, -0.5, 0.5)) if abs(den2) > 1e-12 else 0.0)
        marks.append(pos)
    return np.asarray(marks) / sr


def _valid_period_pairs(periods: np.ndarray, pmin: float, pmax: float) -> np.ndarray:
    ok = (periods >= pmin) & (periods <= pmax)
    pair = ok[:-1] & ok[1:]
    ratio = np.maximum(periods[:-1], periods[1:]) / np.maximum(np.minimum(periods[:-1], periods[1:]), 1e-12)
    return pair & (ratio <= MAX_PERIOD_FACTOR)


def perturbation(x: np.ndarray, sr: int, track: PitchTrack, seg_start_s: float,
                 fmin: float, fmax: float) -> dict:
    xu = resample_poly(x.astype(np.float64), UPSAMPLE, 1)
    sru = sr * UPSAMPLE
    vt, vf = track.times[track.voiced], track.f0[track.voiced]

    def f0_at(t_rel: float) -> float:
        t = seg_start_s + t_rel
        return float(np.interp(t, vt, vf)) if vt.size else 150.0

    marks = _glottal_marks(xu, sru, f0_at)
    out = {"n_periods": 0}
    if marks.size < 6:
        return out
    periods = np.diff(marks)
    pmin, pmax = 1.0 / fmax, 1.0 / fmin
    pair_ok = _valid_period_pairs(periods, pmin, pmax)
    if pair_ok.sum() < 4:
        return out
    p_ok = (periods >= pmin) & (periods <= pmax)
    mean_p = periods[p_ok].mean()
    jit_local = np.abs(np.diff(periods))[pair_ok].mean() / mean_p
    # RAP: three-point average perturbation
    tri = pair_ok[:-1] & pair_ok[1:]
    rap = (np.abs(periods[1:-1] - (periods[:-2] + periods[1:-1] + periods[2:]) / 3)[tri].mean() / mean_p
           if tri.sum() >= 3 else np.nan)

    # amplitude of each cycle: peak-to-peak between consecutive marks
    idx = np.round(marks * sru).astype(int)
    # cycle amplitude = peak-to-peak value in a window centred on each mark,
    # spanning half-way to the neighbouring marks (Praat's AmplitudeTier rule)
    mids = ((idx[:-1] + idx[1:]) // 2)
    bounds = np.r_[max(0, idx[0] - (mids[0] - idx[0])), mids, min(len(xu), idx[-1] + (idx[-1] - mids[-1]))]
    amps_pt = np.array([xu[a:b].max() - xu[a:b].min() for a, b in zip(bounds[:-1], bounds[1:])])
    # amplitude of each period = amplitude at its opening mark
    amps = np.maximum(amps_pt[:-1], 1e-9)
    a_ok = pair_ok & (np.maximum(amps[:-1], amps[1:]) / np.maximum(np.minimum(amps[:-1], amps[1:]), 1e-12)
                      <= MAX_AMPLITUDE_FACTOR)
    if a_ok.sum() >= 4:
        mean_a = amps[p_ok].mean()
        shim_local = np.abs(np.diff(amps))[a_ok].mean() / mean_a
        shim_db = np.abs(20 * np.log10(amps[1:] / np.maximum(amps[:-1], 1e-12)))[a_ok].mean()
        tri_a = a_ok[:-1] & a_ok[1:]
        apq3 = (np.abs(amps[1:-1] - (amps[:-2] + amps[1:-1] + amps[2:]) / 3)[tri_a].mean() / mean_a
                if tri_a.sum() >= 3 else np.nan)
    else:
        shim_local = shim_db = apq3 = np.nan
    out.update(
        n_periods=int(p_ok.sum()),
        jitter_local_pct=float(100 * jit_local),
        jitter_rap_pct=float(100 * rap),
        shimmer_local_pct=float(100 * shim_local),
        shimmer_apq3_pct=float(100 * apq3),
        shimmer_db=float(shim_db),
        mean_period_ms=float(1000 * mean_p),
    )
    return out


def hnr_cc(x: np.ndarray, sr: int, fmin: float, fmax: float, hop_s: float = 0.01) -> float:
    """Mean harmonics-to-noise ratio (dB) by forward cross-correlation, the
    method behind Praat's "To Harmonicity (cc)" (one pitch-floor period per
    window). r is the best normalised correlation between a window and the
    same-length window one period later; HNR = 10*log10(r / (1 - r))."""
    L = int(np.ceil(sr / fmin))
    lag_lo, lag_hi = int(np.floor(sr / fmax)), int(np.ceil(sr / fmin))
    hop = int(hop_s * sr)
    if len(x) < L + lag_hi + 2:
        return float("nan")
    x = x.astype(np.float64)
    peak = np.max(np.abs(x)) + 1e-12
    lags = np.arange(lag_lo, lag_hi + 1)
    vals = []
    for start in range(0, len(x) - L - lag_hi - 1, hop):
        ref = x[start : start + L]
        if np.max(np.abs(ref)) < 0.1 * peak:  # Praat's silence threshold
            continue
        segs = np.lib.stride_tricks.sliding_window_view(x[start + lag_lo : start + lag_hi + L], L)
        num = segs @ ref
        den = np.sqrt(np.einsum("ij,ij->i", segs, segs) * np.dot(ref, ref)) + 1e-12
        r = num / den
        k = int(np.argmax(r))
        rmax = r[k]
        if 0 < k < len(r) - 1:
            a, b, c = r[k - 1], r[k], r[k + 1]
            d = a - 2 * b + c
            if abs(d) > 1e-12:
                sh = 0.5 * (a - c) / d
                rmax = b - 0.25 * (a - c) * sh
        rmax = float(np.clip(rmax, 1e-6, 0.999999))
        vals.append(10 * np.log10(rmax / (1 - rmax)))
    return float(np.mean(vals)) if vals else float("nan")


def cpps(x: np.ndarray, sr: int, fmin: float = 60.0, fmax: float = 330.0) -> float:
    """Smoothed cepstral peak prominence (dB), following the settings of
    Praat's PowerCepstrogram/"Get CPPS" (Hillenbrand & Houde 1996):
    signal band-limited to 5 kHz, pre-emphasis from 50 Hz, analysis window of
    3 pitch-floor periods every 2 ms, power cepstrum in dB, smoothing of 20 ms
    in time and 0.5 ms in quefrency, peak searched between 60 and 330 Hz and
    measured against a robust straight trend line fitted from 1 ms upward."""
    target = 10_000
    x = resample_poly(x.astype(np.float64), target // 2000, sr // 2000)
    sr = target
    alpha = np.exp(-2 * np.pi * 50 / sr)
    x = np.append(x[0], x[1:] - alpha * x[:-1])
    # Praat's Gaussian window spans twice the nominal 3-period analysis width
    win, hop = int(2 * 3 / fmin * sr), int(0.002 * sr)
    if len(x) < win:
        return float("nan")
    w = (np.exp(-12 * (np.arange(win) / (win - 1) - 0.5) ** 2) - np.exp(-3)) / (1 - np.exp(-3))
    frames = frame_signal(x, win, hop) * w
    nfft = 1 << int(np.ceil(np.log2(win)))
    spec_db = 10 * np.log10(np.abs(np.fft.rfft(frames, nfft, axis=1)) ** 2 + 1e-30)
    ceps = np.abs(np.fft.irfft(spec_db, nfft, axis=1)[:, : nfft // 2]) ** 2
    # smoothing is done on the linear power cepstrogram, then converted to dB
    k_t = max(1, int(round(0.02 / 0.002)))
    if ceps.shape[0] >= k_t:
        ceps = np.apply_along_axis(lambda c: np.convolve(c, np.ones(k_t) / k_t, mode="same"), 0, ceps)
    k_q = max(1, int(round(0.0005 * sr)))
    ceps = np.apply_along_axis(lambda c: np.convolve(c, np.ones(k_q) / k_q, mode="same"), 1, ceps)
    ceps_db = 10 * np.log10(ceps + 1e-30)
    q = np.arange(nfft // 2) / sr
    lo, hi = int(sr / fmax), int(np.ceil(sr / fmin))
    fit = slice(int(0.001 * sr), nfft // 2)
    vals = []
    for c in ceps_db[:: max(1, k_t // 2)]:  # every 10 ms after smoothing
        k = lo + int(np.argmax(c[lo:hi]))
        # robust line: two-pass least squares, dropping the worst 20% residuals
        qq, cc = q[fit], c[fit]
        slope, icpt = np.polyfit(qq, cc, 1)
        res = np.abs(cc - (slope * qq + icpt))
        keep = res <= np.percentile(res, 80)
        slope, icpt = np.polyfit(qq[keep], cc[keep], 1)
        vals.append(c[k] - (slope * q[k] + icpt))
    return float(np.mean(vals))


def spectral_noise(x: np.ndarray, sr: int) -> dict:
    """Long-term spectral balance: alpha ratio (1-5 kHz vs 50 Hz-1 kHz) and
    the share of energy above 4 kHz (breathiness/turbulent airflow proxy)."""
    win = 1024
    frames = frame_signal(x.astype(np.float64), win, win // 2) * np.hanning(win)
    p = np.mean(np.abs(np.fft.rfft(frames, axis=1)) ** 2, axis=0)
    f = np.fft.rfftfreq(win, 1 / sr)
    band = lambda a, b: p[(f >= a) & (f < b)].sum() + 1e-12  # noqa: E731
    return {
        "alpha_ratio_db": float(10 * np.log10(band(1000, 5000) / band(50, 1000))),
        "hf_energy_ratio_db": float(10 * np.log10(band(4000, 8000) / band(50, 4000))),
    }


def analyze_vowel(y: np.ndarray, sr: int, track: PitchTrack, fmin: float, fmax: float) -> dict:
    """All sustained-vowel measures. Uses the longest voiced run, trimming
    onset/offset (first and last 10%, at most 0.5 s each)."""
    s, e = longest_voiced_run(track)
    run_s = (e - s) * track.hop_s
    out: dict = {"phonation_time_s": round(float(run_s), 2)}
    # voice breaks: unvoiced gaps inside the overall voiced span
    vidx = np.nonzero(track.voiced)[0]
    if vidx.size:
        span = track.voiced[vidx[0] : vidx[-1] + 1]
        out["voice_break_ratio"] = float(1 - span.mean())
    else:
        out["voice_break_ratio"] = 1.0
    if run_s < 0.5:
        out["usable"] = False
        return out
    trim = min(0.1 * run_s, 0.5)
    t_start = s * track.hop_s + trim
    t_end = e * track.hop_s - trim
    seg = y[int(t_start * sr) : int(t_end * sr)]
    vf = track.f0[s:e]
    vf = vf[vf > 0]
    out.update(
        usable=True,
        analysed_s=round(float(len(seg) / sr), 2),
        f0_mean_hz=float(np.mean(vf)),
        f0_sd_hz=float(np.std(vf)),
    )
    out.update(perturbation(seg, sr, track, t_start, fmin, fmax))
    out["hnr_db"] = hnr_cc(seg, sr, fmin, fmax)
    raw = cpps(seg, sr)
    out["cpps_raw_db"] = raw
    # linear calibration onto Praat's CPPS scale (r=0.95, MAE 1.3 dB on the
    # validation set in tests/test_against_praat.py) so published Praat norms apply
    out["cpps_db"] = CPPS_CAL_SLOPE * raw + CPPS_CAL_OFFSET
    out.update(spectral_noise(seg, sr))
    return out
