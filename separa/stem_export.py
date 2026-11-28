"""«Exportar pistas…»: el usuario elige qué pistas guardar y, opcionalmente,
un «Otros» con todo lo que no eligió. La suma de lo exportado reconstruye la
mezcla original.

Pistas base (las seis del modelo) suman la mezcla. Las derivadas (melodía,
armonía) se calculan a partir de algunas pistas base (`sources`), así que no se
puede exportar a la vez una derivada y una de sus pistas de origen: el audio
estaría duplicado.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import audio_io
from .config import STEM_BY_ID
from .mixer import TrackState


def conflicts(states: list[TrackState], chosen: list[str]) -> list[tuple[str, str]]:
    """Pares (derivada, origen) elegidos a la vez."""
    by_id = {s.id: s for s in states}
    out = []
    for cid in chosen:
        for src in by_id[cid].sources:
            if src in chosen:
                out.append((cid, src))
    return out


def export_stems(states: list[TrackState], data: list[np.ndarray], chosen: list[str],
                 dest: str, sr: int, include_rest: bool = True) -> dict:
    if not chosen and not include_rest:
        raise ValueError("No hay nada que exportar.")
    bad = conflicts(states, chosen)
    if bad:
        d, s = bad[0]
        raise ValueError(f"«{STEM_BY_ID[d].label}» ya contiene «{STEM_BY_ID[s].label}»: "
                         "elige solo una de las dos.")
    idx = {s.id: i for i, s in enumerate(states)}
    total = sum(data[i] for i, s in enumerate(states) if not s.sources)
    dest_p = Path(dest)
    dest_p.mkdir(parents=True, exist_ok=True)
    written = []
    chosen_sum = np.zeros_like(total)
    for cid in chosen:
        if cid == "other":
            continue  # «Otros» se escribe abajo como resto (lo incluye)
        x = data[idx[cid]]
        chosen_sum = chosen_sum + x
        p = dest_p / f"{STEM_BY_ID[cid].file_name}.wav"
        audio_io.write_atomic(p, x, sr, subtype="FLOAT")
        written.append(str(p))
    rest_db = None
    if include_rest or "other" in chosen:
        rest = (total - chosen_sum).astype(np.float32)
        rest_db = audio_io.rms_db(rest)
        p = dest_p / f"{STEM_BY_ID['other'].file_name}.wav"
        audio_io.write_atomic(p, rest, sr, subtype="FLOAT")
        written.append(str(p))
    return {"files": written, "rest_db": rest_db, "folder": str(dest_p)}
