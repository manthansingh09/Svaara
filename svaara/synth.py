"""Synthetic voice generator for tests, demos and seeding.

Produces a source-filter vowel: a Rosenberg glottal pulse train with
controllable cycle-to-cycle jitter and shimmer, aspiration noise, and three
formant resonators. Speech-like signals add syllable rhythm, pitch movement
and pauses. These are NOT real patient recordings.
"""
from __future__ import annotations

import numpy as np
from scipy.signal import lfilter

SR = 16_000
VOWEL_A = [(730, 90), (1090, 110), (2440, 170)]


def _rosenberg(n: int, open_q: float = 0.6, close_q: float = 0.25) -> np.ndarray:
    t = np.arange(n) / n
    g = np.zeros(n)
    to, tc = open_q, open_q + close_q
    m1 = t < to
    g[m1] = 0.5 * (1 - np.cos(np.pi * t[m1] / to))
    m2 = (t >= to) & (t < tc)
    g[m2] = np.cos(np.pi / 2 * (t[m2] - to) / close_q)
    return np.diff(g, prepend=0.0)  # flow derivative


def _formants(x: np.ndarray, formants=VOWEL_A, sr: int = SR) -> np.ndarray:
    for fc, bw in formants:
        r = np.exp(-np.pi * bw / sr)
        th = 2 * np.pi * fc / sr
        x = lfilter([1 - r], [1, -2 * r * np.cos(th), r * r], x)
    return x


def glottal_source(f0_contour: np.ndarray, jitter: float, shimmer: float, rng) -> np.ndarray:
    """f0_contour is per-sample Hz. jitter/shimmer are relative SDs (e.g. 0.005)."""
    n = len(f0_contour)
    out = np.zeros(n)
    i = 0
    while i < n - 1:
        f = f0_contour[i]
        if f <= 0:
            i += 1
            continue
        period = int(round(SR / f * (1 + jitter * rng.standard_normal())))
        period = max(period, 8)
        amp = 1 + shimmer * rng.standard_normal()
        pulse = _rosenberg(period) * amp
        j = min(n, i + period)
        out[i:j] += pulse[: j - i]
        i += period
    return out


def vowel(duration: float = 4.0, f0: float = 150.0, jitter: float = 0.004, shimmer: float = 0.03,
          noise: float = 0.01, tremor_hz: float = 0.0, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(duration * SR)
    t = np.arange(n) / SR
    contour = f0 * (1 + 0.01 * np.sin(2 * np.pi * 0.3 * t) + (0.03 * np.sin(2 * np.pi * tremor_hz * t) if tremor_hz else 0))
    src = glottal_source(contour, jitter, shimmer, rng)
    src = src / (np.std(src) + 1e-12)
    src = src + noise * 3 * rng.standard_normal(n)  # aspiration noise into the tract
    y = _formants(src)
    env = np.minimum(1, np.minimum(t / 0.08, (duration - t) / 0.08))
    y = y * env
    return (0.5 * y / (np.max(np.abs(y)) + 1e-12)).astype(np.float32)


def speech(duration: float = 15.0, f0: float = 150.0, syllable_rate: float = 4.2, pitch_var_st: float = 3.0,
           pause_every_s: float = 2.5, pause_len_s: float = 0.45, intensity_var: float = 0.25,
           jitter: float = 0.005, shimmer: float = 0.03, noise: float = 0.01, seed: int = 0) -> np.ndarray:
    """Speech-like signal: syllables at `syllable_rate` grouped into phrases of
    about `pause_every_s` seconds separated by pauses of ~`pause_len_s`,
    with pitch movement of SD `pitch_var_st` semitones."""
    rng = np.random.default_rng(seed)
    n = int(duration * SR)
    t = np.arange(n) / SR
    knots = np.arange(0, duration + 0.5, 0.2)
    st = np.interp(t, knots, pitch_var_st * rng.standard_normal(len(knots)))
    contour = f0 * 2 ** (st / 12)
    src = glottal_source(contour, jitter, shimmer, rng)
    src = src / (np.std(src) + 1e-12) + noise * 3 * rng.standard_normal(n)
    y = _formants(src)
    y = y / (np.max(np.abs(y)) + 1e-12)
    env = np.zeros(n)
    pos, phrase_t = 0.3, 0.0
    while pos < duration - 0.3:
        dur = 1.0 / syllable_rate * (0.75 + 0.5 * rng.random())
        a, b = int(pos * SR), int(min(duration, pos + dur) * SR)
        env[a:b] = np.sin(np.pi * np.linspace(0, 1, b - a)) ** 0.7 * max(0.2, 1 + intensity_var * rng.standard_normal())
        pos += dur
        phrase_t += dur
        if pause_every_s and phrase_t >= pause_every_s * (0.8 + 0.4 * rng.random()):
            pos += pause_len_s * (0.75 + 0.5 * rng.random())
            phrase_t = 0.0
    y = y * env + 0.001 * rng.standard_normal(n)
    return (0.5 * y / (np.max(np.abs(y)) + 1e-12)).astype(np.float32)
