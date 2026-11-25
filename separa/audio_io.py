"""Lectura y escritura de audio sin depender de FFmpeg.

soundfile (libsndfile >= 1.1) lee WAV, FLAC, OGG, AIFF y MP3. Los arrays se
manejan como float32 con forma (frames, canales).
"""
from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf


class AudioFormatError(Exception):
    pass


@dataclass
class AudioInfo:
    path: str
    format: str
    duration: float
    samplerate: int
    channels: int
    frames: int


def probe(path: str | os.PathLike) -> AudioInfo:
    if not Path(path).exists():
        raise AudioFormatError(f"No se encuentra el archivo: {path}")
    try:
        info = sf.info(str(path))
    except Exception as exc:  # libsndfile da mensajes poco claros
        raise AudioFormatError(f"No se pudo leer el archivo de audio: {exc}") from exc
    return AudioInfo(
        path=str(path),
        format=f"{info.format} {info.subtype}".strip(),
        duration=info.frames / info.samplerate if info.samplerate else 0.0,
        samplerate=info.samplerate,
        channels=info.channels,
        frames=info.frames,
    )


def read(path: str | os.PathLike) -> tuple[np.ndarray, int]:
    if not Path(path).exists():
        raise FileNotFoundError(2, "No existe", str(path))
    try:
        data, sr = sf.read(str(path), dtype="float32", always_2d=True)
    except Exception as exc:
        raise AudioFormatError(f"No se pudo leer el archivo de audio: {exc}") from exc
    if data.size == 0:
        raise AudioFormatError("El archivo de audio está vacío.")
    return np.ascontiguousarray(data), sr


def to_stereo(x: np.ndarray) -> np.ndarray:
    if x.shape[1] == 2:
        return x
    if x.shape[1] == 1:
        return np.repeat(x, 2, axis=1)
    return x[:, :2]


def resample(x: np.ndarray, sr_from: int, sr_to: int) -> np.ndarray:
    if sr_from == sr_to:
        return x
    from math import gcd

    from scipy.signal import resample_poly

    g = gcd(sr_from, sr_to)
    y = resample_poly(x, sr_to // g, sr_from // g, axis=0)
    return y.astype(np.float32)


def fit_length(x: np.ndarray, frames: int) -> np.ndarray:
    if x.shape[0] == frames:
        return x
    if x.shape[0] > frames:
        return x[:frames]
    pad = np.zeros((frames - x.shape[0], x.shape[1]), dtype=x.dtype)
    return np.concatenate([x, pad], axis=0)


def write_atomic(path: str | os.PathLike, data: np.ndarray, sr: int, subtype: str = "FLOAT") -> None:
    """Escribe en un temporal de la misma carpeta y lo renombra al final,
    para no dejar archivos a medias si algo falla."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.stem}.{uuid.uuid4().hex[:8]}.tmp.wav")
    try:
        sf.write(str(tmp), data, sr, subtype=subtype, format="WAV")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def rms_db(x: np.ndarray) -> float:
    if x.size == 0:
        return -200.0
    r = float(np.sqrt(np.mean(np.square(x, dtype=np.float64))))
    return 20.0 * np.log10(r) if r > 0 else -200.0


def peak_db(x: np.ndarray) -> float:
    p = float(np.max(np.abs(x))) if x.size else 0.0
    return 20.0 * np.log10(p) if p > 0 else -200.0
