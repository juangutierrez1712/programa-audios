"""Melodía / armonía (EXPERIMENTAL).

No existe un modelo público y fiable que separe «melodía» y «armonía» como
pistas de audio. Este módulo aplica una técnica clásica de procesado de señal:

1. Estima la frecuencia fundamental predominante en cada instante mediante
   suma de armónicos sobre el espectrograma (saliencia armónica).
2. Suaviza la trayectoria y decide en qué tramos hay melodía (voicing).
3. Construye una máscara espectral alrededor de los armónicos de esa
   fundamental: lo que queda dentro es «Melodía».
4. «Armonía» = señal de entrada − Melodía (resta exacta en el dominio del
   tiempo, de modo que ambas suman siempre la entrada).

Si hay voz, la melodía se busca en la voz separada por Demucs (lo habitual
en música cantada: la voz principal lleva la melodía) y los coros/armonías
vocales quedan en «Armonía». Sin voz, se sigue el instrumento predominante.
Funciona mejor cuando la melodía es una voz o un instrumento solista claro.
Además se exporta la melodía como MIDI para usarla en un DAW.
"""
from __future__ import annotations

import struct
from typing import Callable

import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import istft, stft

FMIN, FMAX = 110.0, 1400.0
N_HARM = 10
BINS_PER_OCT = 36  # 1/3 de semitono


def _whiten(mag: np.ndarray) -> np.ndarray:
    """Blanqueo espectral: divide por la envolvente suavizada en frecuencia,
    para que los graves fuertes del acompañamiento no dominen la saliencia."""
    from scipy.ndimage import uniform_filter1d

    env = uniform_filter1d(mag, size=31, axis=0) + 1e-6
    return np.log1p(mag / env)


def _salience(mag: np.ndarray, freqs: np.ndarray):
    cands = FMIN * 2 ** (np.arange(0, np.log2(FMAX / FMIN) * BINS_PER_OCT) / BINS_PER_OCT)
    bin_hz = freqs[1] - freqs[0]
    w = _whiten(mag)
    sal = np.zeros((len(cands), mag.shape[1]), dtype=np.float32)
    for h in range(1, N_HARM + 1):
        hf = cands * h
        valid = hf < freqs[-1]
        idx = hf[valid] / bin_hz
        lo = np.floor(idx).astype(int)
        frac = (idx - lo)[:, None]
        v = w[lo] * (1 - frac) + w[np.minimum(lo + 1, len(freqs) - 1)] * frac
        sal[valid] += (0.8 ** (h - 1)) * v
    # Ligera preferencia por registros agudos: la melodía suele ser la voz superior.
    sal *= (1.0 + 0.35 * np.linspace(0, 1, len(cands)))[:, None]
    return cands, sal


def _viterbi(sal: np.ndarray, jump_cost: float = 0.08) -> np.ndarray:
    """Camino de máxima saliencia con penalización por saltos (continuidad)."""
    C, T = sal.shape
    s = sal / (sal.max(axis=0, keepdims=True) + 1e-9)
    d = np.abs(np.arange(C)[:, None] - np.arange(C)[None, :]).astype(np.float32)
    trans = -jump_cost * np.minimum(d, 3 * BINS_PER_OCT) / 3.0
    score = s[:, 0].copy()
    back = np.zeros((C, T), dtype=np.int32)
    for t in range(1, T):
        cand = score[None, :] + trans  # [destino, origen]
        back[:, t] = np.argmax(cand, axis=1)
        score = cand[np.arange(C), back[:, t]] + s[:, t]
    path = np.empty(T, dtype=np.int32)
    path[-1] = int(np.argmax(score))
    for t in range(T - 1, 0, -1):
        path[t - 1] = back[path[t], t]
    return path


def _salience_f0(mag: np.ndarray, freqs: np.ndarray, sr: int):
    """Devuelve (f0 por frame, confianza por frame)."""
    cands, sal = _salience(mag, freqs)
    path = _viterbi(sal)
    peak = sal[path, np.arange(sal.shape[1])]
    conf = peak / (np.mean(sal, axis=0) + 1e-9)
    return cands[path], conf


def extract(x: np.ndarray, sr: int,
            progress: Callable[[float], None] | None = None,
            lead: np.ndarray | None = None):
    """x: material melódico completo (frames, canales).
    lead: pista que contiene la melodía (p. ej. la voz separada por Demucs).
          Si se da, la altura se sigue sobre ella y la máscara se aplica solo a
          ella, así el acompañamiento no se cuela en «Melodía».
    Devuelve (melodia, armonia, notas) con melodia + armonia == x."""
    target = x if lead is None else lead
    mono = target.mean(axis=1)
    n_fft, hop = 4096, 512
    f, _, Z = stft(mono, fs=sr, nperseg=n_fft, noverlap=n_fft - hop, boundary="even", padded=True)
    mag = np.abs(Z)
    if progress:
        progress(0.2)

    f0, conf = _salience_f0(mag, f, sr)
    # Suavizado en escala logarítmica y decisión de tramos con melodía.
    lf0 = median_filter(np.log2(f0), size=7, mode="nearest")
    frame_energy = 20 * np.log10(np.sqrt(np.mean(mag ** 2, axis=0)) + 1e-12)
    voiced = (conf > np.percentile(conf, 35)) & (frame_energy > np.max(frame_energy) - 50)
    voiced = median_filter(voiced.astype(np.uint8), size=9, mode="nearest").astype(bool)
    f0s = 2 ** lf0
    if progress:
        progress(0.5)

    # Máscara armónica suave (gaussiana de ±~35 cents + mínimo de 1.5 bins).
    mask = np.zeros_like(mag, dtype=np.float32)
    bin_hz = f[1] - f[0]
    for t in np.nonzero(voiced)[0]:
        for h in range(1, 40):
            fc = f0s[t] * h
            if fc >= f[-1]:
                break
            width = max(1.5 * bin_hz, fc * 0.02)
            lo = max(0, int((fc - 3 * width) / bin_hz))
            hi = min(len(f), int((fc + 3 * width) / bin_hz) + 2)
            g = np.exp(-0.5 * ((f[lo:hi] - fc) / width) ** 2)
            np.maximum(mask[lo:hi, t], g, out=mask[lo:hi, t])
    if progress:
        progress(0.75)

    melody = np.zeros_like(x)
    for c in range(x.shape[1]):
        _, _, Zc = stft(target[:, c], fs=sr, nperseg=n_fft, noverlap=n_fft - hop, boundary="even", padded=True)
        _, y = istft(Zc * mask, fs=sr, nperseg=n_fft, noverlap=n_fft - hop, boundary=True)
        y = y[: x.shape[0]]
        melody[: len(y), c] = y
    harmony = x - melody  # suma exacta
    notes = _to_notes(f0s, voiced, sr / hop)
    if progress:
        progress(1.0)
    return melody.astype(np.float32), harmony.astype(np.float32), notes


def _to_notes(f0: np.ndarray, voiced: np.ndarray, fps: float, min_len: float = 0.08):
    midi = np.round(69 + 12 * np.log2(f0 / 440.0)).astype(int)
    notes, start, cur = [], None, None
    for i in range(len(midi) + 1):
        m = midi[i] if i < len(midi) and voiced[i] else None
        if m != cur:
            if cur is not None and (i - start) / fps >= min_len:
                notes.append((start / fps, i / fps, int(cur)))
            start, cur = i, m
    return notes


def write_midi(path: str, notes, tempo_bpm: float = 120.0) -> None:
    """Escritor MIDI mínimo (formato 0, una pista) sin dependencias."""
    tpq = 480
    us_per_q = int(60_000_000 / tempo_bpm)
    sec_to_tick = tpq * tempo_bpm / 60.0

    def vlq(n: int) -> bytes:
        out = [n & 0x7F]
        n >>= 7
        while n:
            out.append((n & 0x7F) | 0x80)
            n >>= 7
        return bytes(reversed(out))

    events = []
    for s, e, p in notes:
        p = max(0, min(127, p))
        events.append((int(s * sec_to_tick), 1, bytes([0x90, p, 96])))
        events.append((int(e * sec_to_tick), 0, bytes([0x80, p, 0])))
    events.sort(key=lambda ev: (ev[0], ev[1]))
    trk = bytearray(b"\x00\xFF\x51\x03" + us_per_q.to_bytes(3, "big"))
    last = 0
    for tick, _, msg in events:
        trk += vlq(tick - last) + msg
        last = tick
    trk += b"\x00\xFF\x2F\x00"
    with open(path, "wb") as fh:
        fh.write(b"MThd" + struct.pack(">IHHH", 6, 0, 1, tpq))
        fh.write(b"MTrk" + struct.pack(">I", len(trk)) + trk)
