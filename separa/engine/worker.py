"""Proceso del motor. Se lanza como hijo de la interfaz:

    SeparaEngine.exe --engine [--cancel-file F --parent-pid N] separate --input X --out Y --device auto
    SeparaEngine.exe --engine melody --folder Y --sources vocals,guitar
    SeparaEngine.exe --engine install-model
    SeparaEngine.exe --engine status

stdout se reserva para eventos JSON (uno por línea). Los logs técnicos van a
stderr y al archivo de log por usuario. Para cancelar, la interfaz crea
el archivo indicado en --cancel-file (o termina el proceso). Con --parent-pid
el motor se detiene solo si la interfaz muere. stdin NO se usa (ver _watchdog).
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import threading
import traceback
from logging.handlers import RotatingFileHandler

from ..config import configure_runtime_caches, logs_dir

_cancel = threading.Event()
_out_lock = threading.Lock()


def emit(event: dict) -> None:
    with _out_lock:
        sys.stdout.write(json.dumps(event, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def _pid_alive(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not h:
            return False
        try:
            return k32.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT = sigue vivo
        finally:
            k32.CloseHandle(h)
    import os
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _watchdog(cancel_file: str | None, parent_pid: int | None):
    """Cancela si aparece el archivo de cancelación o si muere la interfaz.

    IMPORTANTE: no se lee stdin en un hilo. En Windows, un hilo bloqueado
    leyendo una tubería hace que cualquier CreateProcess posterior con handles
    heredados se quede colgado (y PyTorch lanza subprocesos al importarse)."""
    import os
    import time
    while not _cancel.is_set():
        if cancel_file and os.path.exists(cancel_file):
            _cancel.set()
        elif parent_pid and not _pid_alive(parent_pid):
            _cancel.set()
        time.sleep(0.25)


def _setup_logging():
    log = logging.getLogger("separa")
    log.setLevel(logging.INFO)
    fh = RotatingFileHandler(logs_dir() / "engine.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(fh)
    sh = logging.StreamHandler(sys.stderr)
    sh.setLevel(logging.WARNING)
    log.addHandler(sh)
    return log


def classify_error(exc: BaseException) -> tuple[str, str, str]:
    """(código, mensaje claro, posible solución)."""
    from ..audio_io import AudioFormatError
    from .models import ModelError

    if isinstance(exc, ModelError):
        return exc.code, exc.message, exc.hint
    if isinstance(exc, AudioFormatError):
        return "FORMAT", str(exc), "Prueba con un WAV, MP3 o FLAC sin protección."
    if isinstance(exc, PermissionError):
        return ("PERMISSION", "Windows no permite escribir en la carpeta elegida o el archivo "
                "está abierto en otro programa.", "Cierra el archivo en otros programas o elige otra carpeta.")
    if isinstance(exc, FileNotFoundError):
        return "NOT_FOUND", f"No se encuentra el archivo o carpeta: {exc.filename}", \
            "Si está en una unidad de red, USB u OneDrive, comprueba que sigue disponible."
    if isinstance(exc, MemoryError) or "out of memory" in str(exc).lower():
        return "MEMORY", "No hay memoria suficiente para procesar esta canción.", \
            "Cierra otros programas, usa la CPU en lugar de la GPU o divide la canción."
    if isinstance(exc, OSError) and getattr(exc, "errno", None) == 28:
        return "DISK_FULL", "No queda espacio en el disco.", "Libera espacio o elige otra carpeta."
    return "INTERNAL", "Ocurrió un error inesperado durante la separación.", \
        "Revisa el registro (menú Ayuda → Abrir registros) y comparte el archivo engine.log."


def main(argv: list[str]) -> int:
    configure_runtime_caches()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    log = _setup_logging()

    ap = argparse.ArgumentParser(prog="separa-engine")
    ap.add_argument("--cancel-file", default=None, help="si este archivo aparece, se cancela")
    ap.add_argument("--parent-pid", type=int, default=None, help="si este proceso muere, se cancela")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("separate")
    s.add_argument("--input", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--stems", default="", help="obsoleto: se separan siempre todas las pistas")
    s.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    s.add_argument("--shifts", type=int, default=1)
    m = sub.add_parser("melody")
    m.add_argument("--folder", required=True)
    m.add_argument("--sources", required=True)
    sub.add_parser("install-model")
    sub.add_parser("status")
    args = ap.parse_args(argv)

    if args.cancel_file or args.parent_pid:
        threading.Thread(target=_watchdog, args=(args.cancel_file, args.parent_pid), daemon=True).start()

    try:
        if args.cmd == "status":
            from .models import model_status
            info = {"type": "status", "model": model_status("htdemucs_6s"), "cuda": False, "gpu": None}
            try:
                import torch
                info["cuda"] = bool(torch.cuda.is_available())
                if info["cuda"]:
                    info["gpu"] = torch.cuda.get_device_name(0)
                info["torch"] = torch.__version__
            except Exception as exc:  # torch ausente o roto
                info["torch_error"] = str(exc)
            emit(info)
            return 0

        if args.cmd == "install-model":
            from .models import install_model
            emit({"type": "stage", "stage": "download", "message": "Descargando modelo…", "progress": 0})
            install_model("htdemucs_6s",
                          progress=lambda p, n: emit({"type": "progress", "stage": "download",
                                                      "progress": round(p, 4), "file": n}),
                          cancelled=_cancel.is_set)
            emit({"type": "done", "message": "Modelo instalado y verificado."})
            return 0

        from .separator import Cancelled, Request, run, run_melody

        def finish(res) -> int:
            emit({"type": "done", "folder": res.folder, "samplerate": res.samplerate,
                  "frames": res.frames, "device": res.device, "seconds": res.seconds,
                  "notes": res.notes, "tracks": [t.__dict__ for t in res.tracks]})
            return 0

        try:
            if args.cmd == "melody":
                log.info("melody sources=%s", args.sources)
                return finish(run_melody(args.folder, [x for x in args.sources.split(",") if x],
                                         emit=emit, cancelled=_cancel.is_set))
            req = Request(input=args.input, out_root=args.out, device=args.device, shifts=args.shifts)
            log.info("separate device=%s", req.device)
            return finish(run(req, emit=emit, cancelled=_cancel.is_set))
        except Cancelled:
            emit({"type": "cancelled", "message": "Proceso cancelado."})
            return 2
    except Exception as exc:
        code, msg, hint = classify_error(exc)
        if code == "INTERNAL":
            log.error("fallo: %s\n%s", exc, traceback.format_exc())
        else:  # errores esperados: sin traza en stderr, solo en el registro
            log.info("error %s: %s", code, exc)
        emit({"type": "error", "code": code, "message": msg, "hint": hint})
        return 1
