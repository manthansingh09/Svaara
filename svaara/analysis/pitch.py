"""Fundamental-frequency (F0) tracking with the YIN algorithm.

de Cheveigné & Kawahara (2002), "YIN, a fundamental frequency estimator for
speech and music". Vectorised with FFT cross-correlation so a 30 s recording
is tracked in well under a second.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.signal import medfilt

from .audio import frame_signal


@dataclass
class PitchTrack:
    times: np.ndarray       # frame centre times (s)
    f0: np.ndarray          # Hz, 0 where unvoiced
    voiced: np.ndarray      # bool
    aperiodicity: np.ndarray
    hop_s: float

    @property
    def voiced_f0(self) -> np.ndarray:
        return self.f0[self.voiced]

    @property
    def voiced_fraction(self) -> float:
        return float(self.voiced.mean()) if self.voiced.size else 0.0


def yin(
    y: np.ndarray,
    sr: int,
    fmin: float = 60.0,
    fmax: float = 500.0,
    hop_s: float = 0.010,
    threshold: float = 0.15,
    voicing_max: float = 0.40,
    silence_db: float | None = None,
) -> PitchTrack:
    tau_min = max(2, int(np.floor(sr / fmax)))
    tau_max = int(np.ceil(sr / fmin))
    win = int(0.030 * sr)
    win = max(win, tau_max + 2)
    frame_len = win + tau_max + 1
    hop = int(round(hop_s * sr))

    pad = frame_len // 2
    yp = np.pad(y.astype(np.float64), (pad, pad))
    frames = frame_signal(yp, frame_len, hop)
    n_frames = frames.shape[0]

    # cross term sum_j x[j] x[j+tau] for j in [0, win)
    nfft = 1 << int(np.ceil(np.log2(frame_len + win)))
    X = np.fft.rfft(frames, nfft, axis=1)
    W = np.fft.rfft(frames[:, :win], nfft, axis=1)
    acf = np.fft.irfft(X * np.conj(W), nfft, axis=1)[:, : tau_max + 1]

    cs = np.concatenate([np.zeros((n_frames, 1)), np.cumsum(frames**2, axis=1)], axis=1)
    taus = np.arange(tau_max + 1)
    e0 = cs[:, win][:, None]
    etau = cs[:, taus + win] - cs[:, taus]
    diff = np.maximum(e0 + etau - 2 * acf, 0.0)

    cmnd = np.ones_like(diff)
    csum = np.cumsum(diff[:, 1:], axis=1)
    cmnd[:, 1:] = diff[:, 1:] * taus[1:] / np.maximum(csum, 1e-12)

    f0 = np.zeros(n_frames)
    aper = np.ones(n_frames)
    rng = cmnd[:, tau_min : tau_max + 1]
    for i in range(n_frames):
        r = rng[i]
        below = np.nonzero(r < threshold)[0]
        if below.size:
            k = below[0]
            while k + 1 < r.size and r[k + 1] < r[k]:  # walk to the local minimum
                k += 1
        else:
            k = int(np.argmin(r))
        tau = k + tau_min
        # parabolic interpolation on the cmnd curve
        if 1 <= tau < tau_max:
            a, b, c = cmnd[i, tau - 1], cmnd[i, tau], cmnd[i, tau + 1]
            den = a - 2 * b + c
            shift = 0.5 * (a - c) / den if abs(den) > 1e-12 else 0.0
            shift = float(np.clip(shift, -1, 1))
        else:
            shift = 0.0
        aper[i] = cmnd[i, tau]
        f0[i] = sr / (tau + shift)

    # energy-based silence gate
    energy_db = 10 * np.log10(np.mean(frames[:, :win] ** 2, axis=1) + 1e-12)
    if silence_db is None:
        silence_db = max(np.percentile(energy_db, 95) - 35.0, -70.0)
    voiced = (aper < voicing_max) & (energy_db > silence_db) & (f0 >= fmin) & (f0 <= fmax)

    # light median smoothing of F0 inside voiced regions, remove isolated blips
    if voiced.sum() > 3:
        sm = medfilt(np.where(voiced, f0, 0.0), 3)
        f0 = np.where(voiced & (sm > 0), sm, f0)
        v = voiced.astype(int)
        isolated = (v == 1) & (np.r_[0, v[:-1]] == 0) & (np.r_[v[1:], 0] == 0)
        voiced = voiced & ~isolated.astype(bool)
    f0 = np.where(voiced, f0, 0.0)
    times = np.arange(n_frames) * hop / sr
    return PitchTrack(times=times, f0=f0, voiced=voiced, aperiodicity=aper, hop_s=hop_s)


def longest_voiced_run(track: PitchTrack, max_gap_frames: int = 4) -> tuple[int, int]:
    """Return (start_frame, end_frame_exclusive) of the longest voiced run.
    Gaps of up to max_gap_frames (40 ms) are bridged so that a rough,
    breathy voice with brief voicing drop-outs is not discarded."""
    vb = track.voiced.copy()
    d0 = np.diff(np.r_[0, vb.astype(int), 0])
    gs, ge = np.nonzero(d0 == -1)[0], np.nonzero(d0 == 1)[0]
    for a, b in zip(gs[:-1] if gs.size else [], ge[1:] if ge.size else []):
        if 0 < b - a <= max_gap_frames:
            vb[a:b] = True
    v = np.r_[0, vb.astype(int), 0]
    d = np.diff(v)
    starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
    if starts.size == 0:
        return 0, 0
    k = int(np.argmax(ends - starts))
    return int(starts[k]), int(ends[k])
