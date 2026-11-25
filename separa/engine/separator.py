"""Canal de separación.

Reglas (heredadas del documento de requisitos):
* Solo se generan pistas que un modelo real produce. Nada de archivos vacíos.
* «Otros» = mezcla − suma(pistas seleccionadas). Así la suma de todas las
  pistas exportadas reconstruye la mezcla original (salvo redondeo float32).
* Si «Otros» queda prácticamente en silencio (< -60 dBFS RMS) no se exporta.
* Todas las pistas tienen la misma frecuencia de muestreo, canales y número
  de muestras que el archivo de entrada.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

import numpy as np

from .. import audio_io
from ..config import (DEMUCS_STEMS, MELODY_OPTION, PITCHED_SOURCES, SELECTABLE,
                      STEM_BY_ID, models_dir)
from . import melody as melody_mod
from .models import ModelError, verify_model

SILENCE_DB = -60.0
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
    stems: list[str]                 # subconjunto de SELECTABLE (+ MELODY_OPTION)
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
    experimental: bool = False


@dataclass
class Result:
    folder: str
    samplerate: int
    frames: int
    tracks: list[TrackResult] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    device: str = "cpu"
    seconds: float = 0.0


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

def plan_outputs(selected: list[str]) -> list[str]:
    """Lista ordenada de pistas que se intentarán generar."""
    inst = [s for s in SELECTABLE if s in selected]
    out = list(inst)
    if MELODY_OPTION in selected:
        out += ["melody", "harmony"]
    out.append("other")
    return out


def run(req: Request, backend_factory: Callable[[str], Backend] | None = None,
        emit: Callable[[dict], None] = lambda e: None,
        cancelled: Callable[[], bool] = lambda: False) -> Result:
    t0 = time.time()
    selected = [s for s in req.stems if s in SELECTABLE or s == MELODY_OPTION]
    if not selected:
        raise ValueError("Selecciona al menos una pista para separar.")

    def stage(name: str, msg: str, frac: float):
        emit({"type": "stage", "stage": name, "message": msg, "progress": round(frac, 4)})
        if cancelled():
            raise Cancelled()

    # 1. Leer entrada -------------------------------------------------------
    stage("load", "Leyendo el audio…", 0.01)
    mix, sr = audio_io.read(req.input)
    frames, channels = mix.shape

    out_dir = Path(req.out_root) / safe_folder_name(Path(req.input).stem)
    out_dir.mkdir(parents=True, exist_ok=True)

    notes: list[str] = []
    # 2. Modelo ---------------------------------------------------------------
    device, warn = ("cpu", None)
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

    # 3. Separación ------------------------------------------------------------
    stage("separate", f"Separando instrumentos ({backend.name})…", 0.05)
    work = audio_io.resample(audio_io.to_stereo(mix), sr, backend.samplerate)

    def sep_progress(p):
        emit({"type": "progress", "stage": "separate", "progress": round(0.05 + 0.75 * p, 4)})
        if cancelled():
            raise Cancelled()

    sources = backend.separate(work, sep_progress)

    # Volver al formato exacto de la entrada (sr, canales, longitud).
    stems: dict[str, np.ndarray] = {}
    for name, y in sources.items():
        y = audio_io.resample(y, backend.samplerate, sr)
        y = audio_io.fit_length(y, frames)
        if channels == 1:
            y = y.mean(axis=1, keepdims=True)
        elif channels > 2:
            y = np.concatenate([y, np.zeros((frames, channels - 2), np.float32)], axis=1)
        stems[name] = y.astype(np.float32)

    # El residuo de la red (mezcla − suma de fuentes) va a «other» del modelo.
    residual = mix - sum(stems.values())
    stems["other"] = stems.get("other", 0) + residual

    # 4. Construir las pistas de salida --------------------------------------
    tracks: dict[str, np.ndarray] = {}
    for s in SELECTABLE:
        if s in selected:
            if s not in stems:
                notes.append(f"El modelo no ofrece «{STEM_BY_ID[s].label}»; no se genera.")
                continue
            tracks[s] = stems[s]

    if MELODY_OPTION in selected:
        stage("melody", "Analizando melodía y armonía (experimental)…", 0.82)
        pitched = [p for p in PITCHED_SOURCES if p not in tracks and p in stems
                   and audio_io.rms_db(stems[p]) > SILENCE_DB]
        if not pitched:
            notes.append("No queda material melódico sin separar para calcular melodía/armonía. "
                         "Desmarca «Voces», «Guitarra» o «Piano» para que entren en el análisis.")
        else:
            src = sum(stems[p] for p in pitched)
            lead = None
            if "vocals" in pitched and audio_io.rms_db(stems["vocals"]) > audio_io.rms_db(mix) - 30:
                lead = stems["vocals"]
                notes.append("Melodía tomada de la línea vocal principal.")
            else:
                notes.append("No hay voz suficiente: melodía tomada del instrumento predominante.")
            mel, harm, midi_notes = melody_mod.extract(
                src, sr, lead=lead,
                progress=lambda p: emit({"type": "progress", "stage": "melody",
                                         "progress": round(0.82 + 0.1 * p, 4)}))
            tracks["melody"], tracks["harmony"] = mel, harm
            if midi_notes:
                melody_mod.write_midi(str(out_dir / "Melodia.mid"), midi_notes)
                notes.append(f"Melodía exportada también como MIDI ({len(midi_notes)} notas).")
            used = ", ".join(STEM_BY_ID[p].label for p in pitched)
            notes.append(f"Melodía/armonía calculadas a partir de: {used}.")

    if cancelled():
        raise Cancelled()

    # Pistas seleccionadas que el modelo dejó prácticamente vacías: no se
    # exportan y su contenido pasa a «Otros», para que la suma siga siendo exacta.
    for tid in list(tracks):
        level = audio_io.rms_db(tracks[tid])
        if level < SILENCE_DB:
            notes.append(f"«{STEM_BY_ID[tid].label}»: el modelo no encontró ese instrumento "
                         f"({level:.0f} dBFS); no se exporta y lo poco que había queda en «Otros».")
            del tracks[tid]

    # «Otros»: complemento exacto.
    other = mix - (sum(tracks.values()) if tracks else 0)
    tracks["other"] = other.astype(np.float32)

    # 5. Exportar ----------------------------------------------------------------
    stage("export", "Guardando pistas…", 0.93)
    result = Result(folder=str(out_dir), samplerate=sr, frames=frames, device=device)
    for tid in plan_outputs(selected):
        if tid not in tracks:
            continue
        y = tracks[tid]
        level = audio_io.rms_db(y)
        if level < SILENCE_DB:  # solo puede ser «Otros»
            notes.append(f"«Otros» está prácticamente en silencio ({level:.0f} dBFS); no se exporta.")
            continue
        d = STEM_BY_ID[tid]
        path = out_dir / f"{d.file_name}.wav"
        audio_io.write_atomic(path, y, sr, subtype="FLOAT")
        tr = TrackResult(tid, d.label, str(path), d.color, round(level, 1), d.experimental)
        result.tracks.append(tr)
        emit({"type": "track", **tr.__dict__})
        if cancelled():
            raise Cancelled()

    result.notes = notes
    result.seconds = round(time.time() - t0, 2)
    _write_report(out_dir, req, result, backend.name)
    return result


def safe_folder_name(name: str) -> str:
    bad = '<>:"/\\|?*'
    cleaned = "".join("_" if c in bad or ord(c) < 32 else c for c in name).strip(" .")
    return cleaned[:120] or "cancion"


def _write_report(out_dir: Path, req: Request, res: Result, backend: str) -> None:
    report = {
        "input": Path(req.input).name,
        "backend": backend,
        "device": res.device,
        "samplerate": res.samplerate,
        "frames": res.frames,
        "seconds": res.seconds,
        "tracks": [{"id": t.id, "file": Path(t.path).name, "rms_db": t.rms_db} for t in res.tracks],
        "notes": res.notes,
    }
    (out_dir / "informe_separacion.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
