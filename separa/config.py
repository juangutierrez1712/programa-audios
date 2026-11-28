"""Rutas de usuario y catálogo de pistas.

La carpeta de instalación se trata como de solo lectura: modelos, cachés y logs
van a %LOCALAPPDATA%\\SeparaStudio (Windows) o ~/.local/share/SeparaStudio (resto).
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from . import APP_ID


def user_data_dir() -> Path:
    override = os.environ.get("SEPARA_DATA_DIR")
    if override:
        base = Path(override)
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / APP_ID
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / APP_ID
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / APP_ID
    base.mkdir(parents=True, exist_ok=True)
    return base


def models_dir() -> Path:
    p = user_data_dir() / "Models"
    p.mkdir(parents=True, exist_ok=True)
    return p


def cache_dir() -> Path:
    p = user_data_dir() / "Cache"
    p.mkdir(parents=True, exist_ok=True)
    return p


def logs_dir() -> Path:
    p = user_data_dir() / "Logs"
    p.mkdir(parents=True, exist_ok=True)
    return p


def configure_runtime_caches() -> None:
    """Mantiene cachés de Torch/numba fuera de la carpeta de instalación."""
    c = cache_dir()
    os.environ.setdefault("TORCH_HOME", str(c / "torch"))
    os.environ.setdefault("NUMBA_CACHE_DIR", str(c / "numba"))
    os.environ.setdefault("PYTHONNOUSERSITE", "1")


def resource_path(*parts: str) -> Path:
    """Ruta a recursos empaquetados (funciona en desarrollo y con PyInstaller)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return base.joinpath(*parts)


@dataclass(frozen=True)
class StemDef:
    id: str
    label: str
    file_name: str
    color: str
    source: str          # "demucs", "derived", "complement"
    description: str
    experimental: bool = False


# Orden = orden de presentación en la interfaz y en el mezclador.
STEMS: list[StemDef] = [
    StemDef("vocals", "Voces", "Voces", "#FF7AA8", "demucs",
            "Todas las voces (principal y coros juntos)."),
    StemDef("drums", "Batería / percusión", "Bateria", "#FFB547", "demucs",
            "Batería completa y percusión."),
    StemDef("bass", "Bajo", "Bajo", "#7C8CFF", "demucs",
            "Bajo eléctrico, contrabajo o bajo sintetizado."),
    StemDef("guitar", "Guitarra", "Guitarra", "#4FD1A5", "demucs",
            "Guitarras (acústicas y eléctricas juntas)."),
    StemDef("piano", "Piano y teclados", "Piano", "#5CC8FF", "demucs",
            "Piano. Los teclados y sintetizadores pueden quedar en «Otros»."),
    StemDef("melody", "Melodía", "Melodia", "#F7E463", "derived",
            "Línea melódica predominante de las pistas de origen elegidas.", experimental=True),
    StemDef("harmony", "Armonía", "Armonia", "#C792EA", "derived",
            "El resto de las pistas de origen (acompañamiento).", experimental=True),
    StemDef("other", "Otros", "Otros", "#A0A7B4", "complement",
            "Todo lo que el modelo no reconoce como los demás instrumentos "
            "(vientos, cuerdas, sintetizadores…)."),
]

STEM_BY_ID = {s.id: s for s in STEMS}
# Las seis pistas que produce el modelo, en orden de presentación. Suman la mezcla.
BASE_STEMS = ["vocals", "drums", "bass", "guitar", "piano", "other"]
DEMUCS_STEMS = ["drums", "bass", "other", "vocals", "guitar", "piano"]  # orden de htdemucs_6s
SELECTABLE = ["vocals", "drums", "bass", "guitar", "piano"]
MELODY_OPTION = "melody_harmony"
# Fuentes con altura definida que alimentan melodía/armonía cuando no se separan.
PITCHED_SOURCES = ["vocals", "guitar", "piano", "other"]

AUDIO_EXTENSIONS = (".wav", ".mp3", ".flac", ".ogg", ".aiff", ".aif")
PROJECT_EXTENSION = ".separa"
