"""Audio decoding and framing utilities.

Every input (WAV, FLAC, OGG, M4A/AAC from iOS, CAF, WEBM/Opus from browsers)
is decoded once into a mono float32 signal at 16 kHz. WAV/FLAC/OGG go through
libsndfile (soundfile); compressed container formats go through PyAV, which
ships its own FFmpeg libraries inside the wheel, so no system ffmpeg is needed.
"""
from __future__ import annotations

import io
from math import gcd

import numpy as np
from scipy.signal import resample_poly

TARGET_SR = 16_000
MAX_SECONDS = 120


class AudioDecodeError(ValueError):
    """Raised when an upload cannot be decoded as audio."""


def _decode_soundfile(data: bytes) -> tuple[np.ndarray, int]:
    import soundfile as sf

    y, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=True)
    return y.mean(axis=1), int(sr)


def _decode_pyav(data: bytes) -> tuple[np.ndarray, int]:
    import av

    chunks: list[np.ndarray] = []
    try:
        with av.open(io.BytesIO(data), mode="r") as container:
            stream = next((s for s in container.streams if s.type == "audio"), None)
            if stream is None:
                raise AudioDecodeError("No audio stream found in the file.")
            resampler = av.AudioResampler(format="flt", layout="mono", rate=TARGET_SR)
            for frame in container.decode(stream):
                for out in resampler.resample(frame):
                    chunks.append(out.to_ndarray().reshape(-1))
            for out in resampler.resample(None):  # flush
                chunks.append(out.to_ndarray().reshape(-1))
    except AudioDecodeError:
        raise
    except Exception as exc:  # pragma: no cover - depends on codec
        raise AudioDecodeError(f"Could not decode audio: {exc}") from exc
    if not chunks:
        raise AudioDecodeError("The audio file is empty.")
    return np.concatenate(chunks).astype(np.float32), TARGET_SR


def resample(y: np.ndarray, sr: int, target: int = TARGET_SR) -> np.ndarray:
    if sr == target:
        return y.astype(np.float32)
    g = gcd(int(sr), int(target))
    return resample_poly(y, target // g, int(sr) // g).astype(np.float32)


def load_audio(data: bytes) -> tuple[np.ndarray, int]:
    """Decode raw upload bytes into (mono float32 signal, 16000)."""
    if not data:
        raise AudioDecodeError("The audio file is empty.")
    try:
        y, sr = _decode_soundfile(data)
    except Exception:
        y, sr = _decode_pyav(data)
    y = np.nan_to_num(np.asarray(y, dtype=np.float32))
    y = resample(y, sr, TARGET_SR)
    if y.size == 0:
        raise AudioDecodeError("The audio file is empty.")
    y = y[: MAX_SECONDS * TARGET_SR]
    return y - np.float32(np.mean(y)), TARGET_SR  # remove DC offset


def frame_signal(y: np.ndarray, frame_len: int, hop: int) -> np.ndarray:
    """Return a (n_frames, frame_len) strided view, zero-padding the tail."""
    if len(y) < frame_len:
        y = np.pad(y, (0, frame_len - len(y)))
    n = 1 + (len(y) - frame_len) // hop
    rest = (len(y) - frame_len) % hop
    if rest:
        y = np.pad(y, (0, hop - rest))
        n += 1
    s = y.strides[0]
    return np.lib.stride_tricks.as_strided(y, shape=(n, frame_len), strides=(hop * s, s), writeable=False)


def frame_rms_db(y: np.ndarray, sr: int, win_s: float = 0.025, hop_s: float = 0.010) -> np.ndarray:
    frames = frame_signal(y, int(win_s * sr), int(hop_s * sr))
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1) + 1e-12)
    return 20 * np.log10(rms + 1e-12)


def write_wav_bytes(y: np.ndarray, sr: int = TARGET_SR) -> bytes:
    """Encode float signal as 16-bit PCM WAV (used by tests and seeding)."""
    import soundfile as sf

    buf = io.BytesIO()
    sf.write(buf, np.clip(y, -1, 1), sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()
