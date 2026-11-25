"""Genera canciones de prueba sintéticas CON sus pistas reales por separado
(«ground truth»), para medir objetivamente la separación (SDR).

    python scripts/make_test_audio.py --out test_audio --seconds 30

Crea:
    test_audio/<nombre>/mezcla.wav      ← la que se carga en la app
    test_audio/<nombre>/mezcla.mp3      ← misma mezcla en MP3 (prueba de formato)
    test_audio/<nombre>/referencia/*.wav← pistas originales para comparar

Son instrumentos sintetizados (no grabaciones reales): sirven para comprobar
sincronía, duración, «Otros», exportación y que cada pista contiene lo que
debe. Para juzgar calidad musical usa además grabaciones reales (ver
docs/AUDIO_DE_PRUEBA.md).
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import butter, lfilter

SR = 44100
rng = np.random.default_rng(7)


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def env(n, a=0.005, d=0.3, s=0.0, r=0.05):
    t = np.arange(n) / SR
    e = np.where(t < a, t / a, s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
    rel = int(r * SR)
    if rel and rel < n:
        e[-rel:] *= np.linspace(1, 0, rel)
    return e


def lp(x, fc, order=2):
    b, a = butter(order, fc / (SR / 2), "low")
    return lfilter(b, a, x)


def hp(x, fc, order=2):
    b, a = butter(order, fc / (SR / 2), "high")
    return lfilter(b, a, x)


def place(buf, sig, start, pan=0.0):
    s = int(start * SR)
    e = min(len(buf), s + len(sig))
    if e <= s:
        return
    l, r = np.cos((pan + 1) * np.pi / 4), np.sin((pan + 1) * np.pi / 4)
    buf[s:e, 0] += sig[: e - s] * l * 1.41
    buf[s:e, 1] += sig[: e - s] * r * 1.41


def kick():
    n = int(0.35 * SR)
    t = np.arange(n) / SR
    f = 45 + 110 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(n, 0.001, 0.12)


def snare():
    n = int(0.25 * SR)
    noise = hp(rng.standard_normal(n), 1500) * env(n, 0.001, 0.07)
    t = np.arange(n) / SR
    return 0.5 * noise + 0.4 * np.sin(2 * np.pi * 190 * t) * env(n, 0.001, 0.05)


def hat(open_=False):
    n = int((0.3 if open_ else 0.06) * SR)
    return 0.25 * hp(rng.standard_normal(n), 7000, 4) * env(n, 0.001, 0.12 if open_ else 0.02)


def bass_note(m, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = midi_hz(m)
    saw = 2 * ((t * f) % 1) - 1
    return 0.5 * lp(saw, 600) * env(n, 0.005, 0.6, 0.6, 0.03)


def pluck(m, dur):
    """Karplus-Strong: cuerda pulsada (guitarra)."""
    n = int(dur * SR)
    period = int(SR / midi_hz(m))
    buf = rng.uniform(-1, 1, period)
    out = np.empty(n)
    for i in range(n):
        out[i] = buf[i % period]
        buf[i % period] = 0.996 * 0.5 * (buf[i % period] + buf[(i + 1) % period])
    return 0.35 * hp(out, 80) * env(n, 0.002, 2.0, 0.0, 0.05)


def piano_note(m, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = midi_hz(m)
    y = sum((0.6 ** k) * np.sin(2 * np.pi * f * (k + 1) * (1 + 0.0004 * k * k) * t) for k in range(8))
    return 0.22 * y * env(n, 0.003, 0.9, 0.0, 0.08)


def voice_note(m, dur):
    """Voz sintética: diente de sierra con vibrato y formantes de vocal «a»."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = midi_hz(m) * (1 + 0.012 * np.sin(2 * np.pi * 5.5 * t) * np.clip(t * 3, 0, 1))
    ph = np.cumsum(f) / SR
    src = 2 * (ph % 1) - 1
    y = np.zeros(n)
    for fc, bw, g in [(800, 80, 1.0), (1150, 90, 0.5), (2900, 120, 0.25)]:
        b, a = butter(2, [(fc - bw) / (SR / 2), (fc + bw) / (SR / 2)], "band")
        y += g * lfilter(b, a, src)
    return 0.5 * y * env(n, 0.04, 1.0, 0.85, 0.08)


def make_song(seconds: float, bpm: float = 100.0):
    n = int(seconds * SR)
    beat = 60.0 / bpm
    stems = {k: np.zeros((n, 2)) for k in ["drums", "bass", "guitar", "piano", "vocals"]}
    prog = [(45, [57, 60, 64]), (41, [53, 57, 60]), (48, [55, 60, 64]), (43, [55, 59, 62])]  # Am F C G
    melody = [69, 72, 74, 72, 69, 67, 69, None, 65, 69, 72, 69, 67, 64, 67, None]
    bars = int(seconds / (4 * beat)) + 1
    for bar in range(bars):
        t0 = bar * 4 * beat
        root, chord = prog[bar % 4]
        for b in range(4):
            tb = t0 + b * beat
            place(stems["drums"], kick() if b in (0, 2) else snare(), tb)
            for k in range(2):
                place(stems["drums"], hat(open_=(b == 3 and k == 1)), tb + k * beat / 2, pan=0.4)
            place(stems["bass"], bass_note(root - 12 + (7 if b == 3 else 0), beat * 0.95), tb)
        for k, m in enumerate(chord):  # rasgueo de guitarra a la izquierda
            place(stems["guitar"], pluck(m - 12, 4 * beat), t0 + k * 0.018, pan=-0.6)
            place(stems["guitar"], pluck(m - 12, 2 * beat), t0 + 2 * beat + k * 0.018, pan=-0.6)
        for m in chord:  # piano a la derecha, en contratiempo
            place(stems["piano"], piano_note(m + 12, beat * 1.5), t0 + beat * 0.5, pan=0.6)
            place(stems["piano"], piano_note(m + 12, beat * 1.5), t0 + beat * 2.5, pan=0.6)
        for k in range(4):
            m = melody[(bar * 4 + k) % len(melody)]
            if m is not None:
                place(stems["vocals"], voice_note(m, beat * 0.95), t0 + k * beat)
    gains = {"drums": 0.8, "bass": 0.9, "guitar": 0.8, "piano": 0.7, "vocals": 0.9}
    for k in stems:
        stems[k] = (stems[k] * gains[k]).astype(np.float32)
    mix = sum(stems.values())
    peak = np.max(np.abs(mix))
    scale = 0.89 / peak
    return {k: v * scale for k, v in stems.items()}, mix * scale


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="test_audio")
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--name", default="Cancion de prueba (sintetica)")
    args = ap.parse_args()
    d = Path(args.out) / args.name
    (d / "referencia").mkdir(parents=True, exist_ok=True)
    stems, mix = make_song(args.seconds)
    names = {"drums": "Bateria", "bass": "Bajo", "guitar": "Guitarra", "piano": "Piano", "vocals": "Voz"}
    for k, v in stems.items():
        sf.write(d / "referencia" / f"{names[k]}.wav", v, SR, subtype="PCM_24")
    sf.write(d / "mezcla.wav", mix, SR, subtype="PCM_24")
    try:
        sf.write(d / "mezcla.mp3", mix, SR, format="MP3")
    except Exception as exc:
        print("MP3 no disponible en esta libsndfile:", exc)
    print("Creado:", d)


if __name__ == "__main__":
    main()
