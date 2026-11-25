"""Proyectos .separa (JSON). Las rutas de pistas se guardan relativas a la
carpeta del proyecto para que se pueda mover o copiar la carpeta entera."""
from __future__ import annotations

import json
import os
from pathlib import Path

from .mixer import TrackState

VERSION = 1


def save(path: str | os.PathLike, source: str, samplerate: int, tracks: list[TrackState]) -> None:
    path = Path(path)
    base = path.parent
    data = {
        "format": "separa-project",
        "version": VERSION,
        "source": source,
        "samplerate": samplerate,
        "tracks": [
            {
                "id": t.id, "name": t.name, "color": t.color,
                "file": _rel(t.path, base),
                "volume": round(t.volume, 4), "mute": t.mute, "solo": t.solo,
                "experimental": t.experimental,
            }
            for t in tracks
        ],
    }
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def load(path: str | os.PathLike) -> tuple[dict, list[TrackState]]:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != "separa-project":
        raise ValueError("El archivo no es un proyecto de Separa Studio.")
    tracks = []
    for t in data["tracks"]:
        p = Path(t["file"])
        if not p.is_absolute():
            p = path.parent / p
        tracks.append(TrackState(id=t["id"], name=t["name"], path=str(p), color=t.get("color", "#888"),
                                 volume=float(t.get("volume", 1.0)), mute=bool(t.get("mute")),
                                 solo=bool(t.get("solo")), experimental=bool(t.get("experimental"))))
    return data, tracks


def _rel(p: str, base: Path) -> str:
    try:
        return os.path.relpath(p, base)
    except ValueError:  # distinta unidad en Windows
        return str(p)
