"""Mide la calidad de la separación con el modelo REAL contra pistas de referencia.

    python scripts/evaluate.py "test_audio/Cancion de prueba (sintetica)"
    python scripts/evaluate.py "C:\\Multipistas\\MiCancion" --device cuda

La carpeta debe contener `mezcla.wav` (o .mp3/.flac) y una subcarpeta
`referencia/` con las pistas originales llamadas Voz, Bateria, Bajo, Guitarra,
Piano (las que existan). Sirve igual para multipistas reales descargados
(ver docs/AUDIO_DE_PRUEBA.md): suma tú las pistas por grupos y nómbralas así.

Imprime el SDR (dB, más alto = mejor) por instrumento y comprueba
sincronía, duración y reconstrucción. Referencia orientativa para Demucs v4
con música real: voces/batería/bajo ~7–9 dB; guitarra ~3–6 dB; piano ~1–3 dB.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from separa import audio_io  # noqa: E402
from separa.engine.separator import Request, run  # noqa: E402

REF_NAMES = {"vocals": "Voz", "drums": "Bateria", "bass": "Bajo", "guitar": "Guitarra", "piano": "Piano"}


def sdr(ref: np.ndarray, est: np.ndarray) -> float:
    num = np.sum(ref.astype(np.float64) ** 2)
    den = np.sum((ref.astype(np.float64) - est) ** 2)
    return float(10 * np.log10((num + 1e-12) / (den + 1e-12)))


_last = {"msg": ""}


def _progress(e: dict) -> None:
    if e.get("message"):
        _last["msg"] = e["message"]
    p = e.get("progress")
    pct = f"{p * 100:5.1f} %" if isinstance(p, (int, float)) else ""
    print(f"  {_last['msg'][:50]:50s} {pct}", end="\r", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--device", default="auto")
    ap.add_argument("--shifts", type=int, default=1)
    args = ap.parse_args()
    folder = Path(args.folder)
    mix_path = next((p for p in folder.glob("mezcla.*")), None)
    if mix_path is None:
        sys.exit("No hay mezcla.* en la carpeta")
    refs = {k: folder / "referencia" / f"{v}.wav" for k, v in REF_NAMES.items()
            if (folder / "referencia" / f"{v}.wav").exists()}
    out = Path(tempfile.mkdtemp(prefix="separa_eval_"))
    res = run(Request(str(mix_path), str(out), device=args.device, shifts=args.shifts),
              emit=_progress)
    print(" " * 70, end="\r")
    mix, sr = audio_io.read(mix_path)
    est = {t.id: audio_io.read(t.path)[0] for t in res.tracks}
    print(f"Dispositivo: {res.device} · tiempo: {res.seconds:.1f} s · duración: {len(mix) / sr:.1f} s")
    for k, p in refs.items():
        r, rsr = audio_io.read(p)
        r = audio_io.fit_length(r, len(mix))
        if k not in est:
            print(f"  {REF_NAMES[k]:10s}  NO GENERADA (ver notas)")
            continue
        assert est[k].shape == mix.shape, "duración o canales distintos"
        status = next(t.status for t in res.tracks if t.id == k)
        flag = {"weak": "  (posiblemente vacía)", "empty": "  (vacía)"}.get(status, "")
        print(f"  {REF_NAMES[k]:10s}  SDR {sdr(r, est[k]):6.2f} dB{flag}")
    total = sum(est.values())
    err_db = audio_io.rms_db(total - mix)
    rec_ok = err_db < -60
    print(f"Reconstrucción (suma de pistas vs mezcla): error {err_db:.0f} dBFS  {'OK' if rec_ok else 'FALLO'}")
    if res.notes:
        print("Notas del motor:")
        for n in res.notes:
            print(f"  - {n}")
    print(f"Pistas en: {res.folder}")
    sys.exit(0 if rec_ok else 1)


if __name__ == "__main__":
    main()
