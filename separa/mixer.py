"""Motor de mezcla multipista.

Un único reloj (contador de muestras) y una única salida para todas las pistas:
es imposible que se desincronicen. Mute, solo y volumen cambian la ganancia
objetivo y la ganancia real la sigue con una rampa corta (sin clics y sin
detener la reproducción). El seek hace un crossfade de ~10 ms.

`MixEngine` es puro numpy (se prueba sin tarjeta de sonido). `Player` lo
conecta a la salida de audio con sounddevice/PortAudio (WASAPI en Windows).
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field

import numpy as np

XFADE = 512  # muestras de crossfade en seek


@dataclass
class TrackState:
    id: str
    name: str
    path: str
    color: str = "#888888"
    volume: float = 1.0       # 0.0 – 2.0 (0 – 200 %)
    mute: bool = False
    solo: bool = False
    experimental: bool = False
    status: str = "ok"                       # ok | weak | empty (nivel detectado)
    rms_db: float | None = None
    sources: list[str] = field(default_factory=list)  # derivadas: pistas de origen
    extra: dict = field(default_factory=dict)


def effective_gains(states: list[TrackState]) -> np.ndarray:
    any_solo = any(s.solo for s in states)
    g = []
    for s in states:
        if s.mute or (any_solo and not s.solo):
            g.append(0.0)
        else:
            g.append(float(s.volume))
    return np.asarray(g, dtype=np.float32)


def render_offline(data: list[np.ndarray], gains: np.ndarray) -> np.ndarray:
    """Mezcla exacta, muestra a muestra, con las ganancias actuales."""
    out = np.zeros_like(data[0], dtype=np.float64)
    for x, g in zip(data, gains):
        if g != 0.0:
            out += x.astype(np.float64) * float(g)
    return out.astype(np.float32)


class MixEngine:
    def __init__(self, data: list[np.ndarray], samplerate: int):
        if not data:
            raise ValueError("No hay pistas.")
        n = data[0].shape[0]
        if any(d.shape[0] != n for d in data):
            raise ValueError("Las pistas no tienen la misma duración.")
        self.data = [self._stereo(d) for d in data]
        self.sr = samplerate
        self.length = n
        self.pos = 0
        self.playing = False
        self.target = np.ones(len(data), dtype=np.float32)
        self.current = self.target.copy()
        self._seek_to: int | None = None
        self._lock = threading.Lock()
        self.finished = False

    @staticmethod
    def _stereo(x: np.ndarray) -> np.ndarray:
        if x.shape[1] == 1:
            x = np.repeat(x, 2, axis=1)
        elif x.shape[1] > 2:
            x = x[:, :2]
        return np.ascontiguousarray(x, dtype=np.float32)

    # -- control (hilo de la interfaz) -------------------------------------
    def set_gains(self, gains: np.ndarray) -> None:
        self.target = np.asarray(gains, dtype=np.float32).copy()

    def seek(self, frame: int) -> None:
        frame = int(max(0, min(self.length - 1, frame)))
        with self._lock:
            if self.playing:
                self._seek_to = frame
            else:
                self.pos = frame
                self._seek_to = None
        self.finished = False

    def position(self) -> int:
        with self._lock:
            return self._seek_to if self._seek_to is not None else self.pos

    # -- audio (hilo de la tarjeta) ----------------------------------------
    def _segment(self, start: int, frames: int, g0: np.ndarray, g1: np.ndarray) -> np.ndarray:
        out = np.zeros((frames, 2), dtype=np.float32)
        end = min(self.length, start + frames)
        n = end - start
        if n <= 0:
            return out
        ramp = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)[:, None]
        for x, a, b in zip(self.data, g0, g1):
            if a == 0.0 and b == 0.0:
                continue
            seg = x[start:end]
            if a == b:
                out[:n] += seg * a
            else:
                out[:n] += seg * (a + (b - a) * ramp)
        return out

    def render(self, frames: int) -> np.ndarray:
        if not self.playing:
            return np.zeros((frames, 2), dtype=np.float32)
        g0, g1 = self.current, self.target.copy()
        with self._lock:
            seek_to, self._seek_to = self._seek_to, None
            pos = self.pos
        if seek_to is None:
            out = self._segment(pos, frames, g0, g1)
            new_pos = pos + frames
        else:
            old = self._segment(pos, frames, g0, g1)
            out = self._segment(seek_to, frames, g0, g1)
            L = min(XFADE, frames)
            fade = np.linspace(1.0, 0.0, L, dtype=np.float32)[:, None]
            out[:L] = old[:L] * fade + out[:L] * (1.0 - fade)
            new_pos = seek_to + frames
        self.current = g1
        with self._lock:
            if self._seek_to is None:
                self.pos = min(new_pos, self.length)
        if new_pos >= self.length:
            self.playing = False
            self.finished = True
            with self._lock:
                self.pos = self.length
        return out


class Player:
    """Salida de audio. Un único stream para todas las pistas."""

    def __init__(self, engine: MixEngine, device: int | None = None):
        self.engine = engine
        self.device = device
        self.stream = None
        self.error: str | None = None

    @staticmethod
    def output_devices() -> list[tuple[int, str]]:
        import sounddevice as sd

        apis = sd.query_hostapis()
        wasapi = next((i for i, a in enumerate(apis) if "WASAPI" in a["name"]), None)
        devs = []
        for i, d in enumerate(sd.query_devices()):
            if d["max_output_channels"] < 2:
                continue
            if wasapi is not None and d["hostapi"] != wasapi:
                continue
            devs.append((i, d["name"]))
        return devs

    @staticmethod
    def default_device() -> int | None:
        import sounddevice as sd

        apis = sd.query_hostapis()
        for a in apis:
            if "WASAPI" in a["name"] and a.get("default_output_device", -1) >= 0:
                return a["default_output_device"]
        try:
            return sd.default.device[1]
        except Exception:
            return None

    def _callback(self, outdata, frames, time_info, status):
        outdata[:] = self.engine.render(frames)

    def open(self) -> None:
        import sounddevice as sd

        self.close()
        dev = self.device if self.device is not None else self.default_device()
        extra = None
        try:
            info = sd.query_devices(dev) if dev is not None else None
            if info is not None and "WASAPI" in sd.query_hostapis(info["hostapi"])["name"]:
                extra = sd.WasapiSettings(auto_convert=True)  # WASAPI compartido + conversión SR
        except Exception:
            extra = None
        self.stream = sd.OutputStream(samplerate=self.engine.sr, channels=2, dtype="float32",
                                      device=dev, callback=self._callback, extra_settings=extra,
                                      blocksize=1024)
        self.stream.start()
        self.error = None

    def healthy(self) -> bool:
        return self.stream is not None and self.stream.active

    def close(self) -> None:
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None


def export_mix(path: str, data: list[np.ndarray], gains: np.ndarray, sr: int,
               on_clip: str = "ask") -> dict:
    """Exporta la mezcla actual.

    on_clip: "ask"   → si el pico supera 0 dBFS no escribe y devuelve needs_decision
             "reduce"→ baja la ganancia global lo justo para dejar el pico en -0,1 dBFS
             "float" → escribe WAV 32 bits float sin recortar
             "pcm"   → escribe PCM 24 bits aunque recorte (el usuario lo aceptó)
    """
    from . import audio_io

    mix = render_offline(data, gains)
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    peak_db = 20 * np.log10(peak) if peak > 0 else -200.0
    if peak > 1.0 and on_clip == "ask":
        return {"written": False, "needs_decision": True, "peak_db": round(peak_db, 2)}
    applied_db = 0.0
    subtype = "PCM_24"
    if peak > 1.0 and on_clip == "reduce":
        target = 10 ** (-0.1 / 20)
        mix *= target / peak
        applied_db = 20 * np.log10(target / peak)
    elif peak > 1.0 and on_clip == "float":
        subtype = "FLOAT"
    audio_io.write_atomic(path, mix, sr, subtype=subtype)
    return {"written": True, "peak_db": round(peak_db, 2), "gain_applied_db": round(applied_db, 2),
            "subtype": subtype}
