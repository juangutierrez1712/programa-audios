"""Canal de separación: «separar todo primero, elegir después».

* El modelo calcula siempre sus seis fuentes en una sola pasada; se guardan
  todas (elegir antes no ahorraría tiempo). La suma de las seis reconstruye la
  mezcla original exacta (el residuo de la red va a «Otros»).
* Cada pista lleva su nivel y un estado: "ok", "weak" (posiblemente vacía o
  solo sangrado de otros instrumentos) o "empty". La decisión final es del oído
  del usuario: nada se oculta ni se borra automáticamente.
* Melodía/armonía es un paso aparte (`run_melody`) sobre pistas ya separadas:
  melodía + armonía = suma exacta de las pistas de origen.
* Todas las pistas tienen la misma frecuencia, canales y longitud que la entrada.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

import numpy as np

from .. import audio_io
from ..config import BASE_STEMS, STEM_BY_ID
from . import melody as melody_mod
from .models import verify_model

EMPTY_DB = -60.0          # por debajo: vacía
WEAK_REL_DB = -30.0       # 30 dB por debajo de la mezcla: posiblemente vacía
MODEL_ID = "htdemucs_6s"


class Cancelled(Exception):
    pass


class Backend(Protocol):
    name: str
    samplerate: int
    sources: list[str]

    def separate(self, wav: np.ndarray, progress: Callable[[float], None]) -> dict[str, np.ndarray]:
        """wav: (frames, 2) a self.samplerate. Devuelve {fuente: (frames, 2)}."""
        ...


@dataclass
class Request:
    input: str
    out_root: str
    device: str = "auto"             # auto | cpu | cuda
    shifts: int = 1
    overlap: float = 0.25


@dataclass
class TrackResult:
    id: str
    name: str
    path: str
    color: str
    rms_db: float
    status: str = "ok"               # ok | weak | empty
    experimental: bool = False
    sources: list[str] = field(default_factory=list)


@dataclass
class Result:
    folder: str
    samplerate: int
    frames: int
    tracks: list[TrackResult] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    device: str = "cpu"
    seconds: float = 0.0


def classify(level_db: float, mix_db: float) -> str:
    if level_db < EMPTY_DB:
        return "empty"
    if level_db < mix_db + WEAK_REL_DB:
        return "weak"
    return "ok"


# --------------------------------------------------------------------------- Demucs

def resolve_device(requested: str) -> tuple[str, str | None]:
    """Devuelve (dispositivo, aviso). Nunca falla en silencio."""
    import torch

    if requested == "cpu":
        return "cpu", None
    has_cuda = torch.cuda.is_available()
    if requested == "cuda" and not has_cuda:
        return "cpu", ("No se encontró una GPU NVIDIA compatible con esta instalación de "
                       "PyTorch. Se usará la CPU (más lento).")
    if has_cuda:
        try:
            free, _ = torch.cuda.mem_get_info()
            if free < 2.5 * 1024 ** 3:
                return "cpu", ("La GPU tiene menos de 2,5 GB libres. Se usará la CPU para "
                               "evitar un error de memoria.")
        except Exception:
            pass
        return "cuda", None
    return "cpu", None


class DemucsBackend:
    name = "Demucs htdemucs_6s"

    def __init__(self, device: str = "cpu", shifts: int = 1, overlap: float = 0.25,
                 repo: Path | None = None, model=None):
        import torch
        from demucs.pretrained import get_model

        self.torch = torch
        self.device = device
        self.shifts = shifts
        self.overlap = overlap
        if model is None:
            repo = verify_model(MODEL_ID, repo)
            model = get_model(MODEL_ID, repo=Path(repo))
        model.eval()
        self.model = model
        self.samplerate = int(model.samplerate)
        self.sources = list(model.sources)

    def separate(self, wav, progress):
        import demucs.apply as dapply

        torch = self.torch
        x = torch.from_numpy(np.ascontiguousarray(wav.T))  # (2, frames)
        ref = x.mean(0)
        mean, std = ref.mean(), ref.std() + 1e-8
        x = (x - mean) / std

        # apply_model solo informa del progreso a través de tqdm: lo interceptamos.
        original = dapply.tqdm.tqdm

        def fake_tqdm(iterable, *a, **k):
            items = list(iterable)
            n = max(1, len(items))
            for i, it in enumerate(items):
                yield it
                progress((i + 1) / n)

        dapply.tqdm.tqdm = fake_tqdm
        try:
            with torch.no_grad():
                out = dapply.apply_model(self.model, x[None], device=self.device,
                                         shifts=self.shifts, split=True,
                                         overlap=self.overlap, progress=True)[0]
        finally:
            dapply.tqdm.tqdm = original
        out = out * std + mean
        return {name: out[i].cpu().numpy().T.astype(np.float32) for i, name in enumerate(self.sources)}


# --------------------------------------------------------------------------- canal

def run(req: Request, backend_factory: Callable[[str], Backend] | None = None,
        emit: Callable[[dict], None] = lambda e: None,
        cancelled: Callable[[], bool] = lambda: False) -> Result:
    t0 = time.time()

    def stage(name: str, msg: str, frac: float):
        emit({"type": "stage", "stage": name, "message": msg, "progress": round(frac, 4)})
        if cancelled():
            raise Cancelled()

    stage("load", "Leyendo el audio…", 0.01)
    mix, sr = audio_io.read(req.input)
    frames, channels = mix.shape
    out_dir = Path(req.out_root) / safe_folder_name(Path(req.input).stem)
    out_dir.mkdir(parents=True, exist_ok=True)

    notes: list[str] = []
    device = "cpu"
    if backend_factory is None:
        device, warn = resolve_device(req.device)
        if warn:
            notes.append(warn)
            emit({"type": "warning", "message": warn})
        stage("model", f"Cargando modelo en {device.upper()}…", 0.03)
        backend: Backend = DemucsBackend(device=device, shifts=req.shifts, overlap=req.overlap)
    else:
        stage("model", "Cargando modelo…", 0.03)
        backend = backend_factory(req.device)

    stage("separate", f"Separando instrumentos ({backend.name})…", 0.05)
    work = audio_io.resample(audio_io.to_stereo(mix), sr, backend.samplerate)

    def sep_progress(p):
        emit({"type": "progress", "stage": "separate", "progress": round(0.05 + 0.85 * p, 4)})
        if cancelled():
            raise Cancelled()

    sources = backend.separate(work, sep_progress)

    stems: dict[str, np.ndarray] = {}
    for name, y in sources.items():
        y = audio_io.resample(y, backend.samplerate, sr)
        y = audio_io.fit_length(y, frames)
        if channels == 1:
            y = y.mean(axis=1, keepdims=True)
        elif channels > 2:
            y = np.concatenate([y, np.zeros((frames, channels - 2), np.float32)], axis=1)
        stems[name] = y.astype(np.float32)
    # Residuo de la red → «Otros»: la suma de las pistas es la mezcla exacta.
    stems["other"] = stems.get("other", np.zeros_like(mix)) + (mix - sum(stems.values()))

    stage("export", "Guardando pistas…", 0.92)
    mix_db = audio_io.rms_db(mix)
    result = Result(folder=str(out_dir), samplerate=sr, frames=frames, device=device)
    for tid in BASE_STEMS:
        if tid not in stems:
            continue
        y = stems[tid]
        level = audio_io.rms_db(y)
        status = classify(level, mix_db)
        d = STEM_BY_ID[tid]
        path = out_dir / f"{d.file_name}.wav"
        audio_io.write_atomic(path, y, sr, subtype="FLOAT")
        tr = TrackResult(tid, d.label, str(path), d.color, round(level, 1), status)
        result.tracks.append(tr)
        emit({"type": "track", **tr.__dict__})
        if cancelled():
            raise Cancelled()
    weak = [t.name for t in result.tracks if t.status != "ok"]
    if weak:
        notes.append("Posiblemente vacías o con solo sangrado de otros instrumentos: "
                     + ", ".join(weak) + ". Escúchalas antes de descartarlas.")
    result.notes = notes
    result.seconds = round(time.time() - t0, 2)
    _write_report(out_dir, Path(req.input).name, result, backend.name)
    return result


def run_melody(folder: str, source_ids: list[str],
               emit: Callable[[dict], None] = lambda e: None,
               cancelled: Callable[[], bool] = lambda: False) -> Result:
    """Calcula Melodía y Armonía a partir de pistas ya separadas en `folder`."""
    t0 = time.time()
    folder_p = Path(folder)
    source_ids = [s for s in BASE_STEMS if s in source_ids]
    if not source_ids:
        raise ValueError("Elige al menos una pista de origen para la melodía.")
    emit({"type": "stage", "stage": "load", "message": "Leyendo pistas…", "progress": 0.02})
    data, sr = {}, None
    for sid in source_ids:
        x, sr_i = audio_io.read(folder_p / f"{STEM_BY_ID[sid].file_name}.wav")
        if sr is not None and sr_i != sr:
            raise ValueError("Las pistas de origen tienen distinta frecuencia de muestreo.")
        data[sid], sr = x, sr_i
    src = sum(data.values())
    notes = []
    lead = None
    if "vocals" in data and audio_io.rms_db(data["vocals"]) > audio_io.rms_db(src) - 20:
        lead = data["vocals"]
        notes.append("Melodía tomada de la pista de voces.")
    else:
        notes.append("Melodía tomada del instrumento predominante de las pistas elegidas.")
    if cancelled():
        raise Cancelled()
    emit({"type": "stage", "stage": "melody", "message": "Analizando melodía y armonía (experimental)…",
          "progress": 0.1})
    mel, harm, midi_notes = melody_mod.extract(
        src, sr, lead=lead,
        progress=lambda p: emit({"type": "progress", "stage": "melody", "progress": round(0.1 + 0.8 * p, 4)}))
    if cancelled():
        raise Cancelled()
    emit({"type": "stage", "stage": "export", "message": "Guardando melodía y armonía…", "progress": 0.92})
    result = Result(folder=str(folder_p), samplerate=sr, frames=src.shape[0])
    src_db = audio_io.rms_db(src)
    for tid, y in (("melody", mel), ("harmony", harm)):
        d = STEM_BY_ID[tid]
        path = folder_p / f"{d.file_name}.wav"
        audio_io.write_atomic(path, y, sr, subtype="FLOAT")
        level = audio_io.rms_db(y)
        tr = TrackResult(tid, d.label, str(path), d.color, round(level, 1), classify(level, src_db),
                         experimental=True, sources=list(source_ids))
        result.tracks.append(tr)
        emit({"type": "track", **tr.__dict__})
    midi = folder_p / "Melodia.mid"
    if midi_notes:
        melody_mod.write_midi(str(midi), midi_notes)
        notes.append(f"Melodía exportada también como MIDI ({len(midi_notes)} notas).")
    elif midi.exists():
        midi.unlink()
    notes.append("Origen: " + ", ".join(STEM_BY_ID[s].label for s in source_ids) + ".")
    result.notes = notes
    result.seconds = round(time.time() - t0, 2)
    return result


def safe_folder_name(name: str) -> str:
    bad = '<>:"/\\|?*'
    cleaned = "".join("_" if c in bad or ord(c) < 32 else c for c in name).strip(" .")
    return cleaned[:120] or "cancion"


def _write_report(out_dir: Path, input_name: str, res: Result, backend: str) -> None:
    report = {
        "input": input_name,
        "backend": backend,
        "device": res.device,
        "samplerate": res.samplerate,
        "frames": res.frames,
        "seconds": res.seconds,
        "tracks": [{"id": t.id, "file": Path(t.path).name, "rms_db": t.rms_db, "status": t.status}
                   for t in res.tracks],
        "notes": res.notes,
    }
    (out_dir / "informe_separacion.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
