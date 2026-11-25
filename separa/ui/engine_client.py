"""Lanza el motor como proceso hijo y lee sus eventos JSON Lines.

* Lista de argumentos (nunca una línea de comandos construida con texto del usuario).
* En Windows empaquetado se usa SeparaEngine.exe (consola) con CREATE_NO_WINDOW:
  stdout/stderr son pipes fiables y no aparece ninguna ventana negra.
* Un hilo lector convierte cada línea en una señal Qt (se entrega en el hilo
  de la interfaz).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import uuid
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal


def engine_command() -> list[str]:
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).with_name("SeparaEngine.exe" if sys.platform == "win32" else "SeparaEngine")
        if exe.exists():
            return [str(exe), "--engine"]
        return [sys.executable, "--engine"]
    return [sys.executable, "-m", "separa", "--engine"]


class EngineClient(QObject):
    event = Signal(dict)
    finished = Signal(int)
    log = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.proc: subprocess.Popen | None = None
        self.cancel_file: Path | None = None

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self, args: list[str]) -> None:
        if self.running():
            raise RuntimeError("El motor ya está en marcha.")
        env = dict(os.environ, PYTHONNOUSERSITE="1", PYTHONIOENCODING="utf-8")
        self.cancel_file = Path(tempfile.gettempdir()) / f"separa_cancel_{uuid.uuid4().hex}"
        control = ["--cancel-file", str(self.cancel_file), "--parent-pid", str(os.getpid())]
        kwargs = {}
        if sys.platform == "win32":
            kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
        cwd = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[2]
        # stdin=DEVNULL: nunca una tubería abierta hacia el motor (bloqueo de Windows).
        self.proc = subprocess.Popen(engine_command() + control + args, stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, env=env, cwd=str(cwd), **kwargs)
        proc = self.proc
        threading.Thread(target=self._read_out, args=(proc,), daemon=True).start()
        threading.Thread(target=self._read_err, args=(proc,), daemon=True).start()

    def _read_out(self, proc: subprocess.Popen):
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").strip()
            if not line:
                continue
            try:
                self.event.emit(json.loads(line))
            except ValueError:
                self.log.emit(line)
        code = proc.wait()
        self._cleanup()
        self.finished.emit(code)

    def _cleanup(self):
        f = self.cancel_file
        if f is not None:
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass

    def _read_err(self, proc: subprocess.Popen):
        for raw in proc.stderr:
            self.log.emit(raw.decode("utf-8", "replace"))

    def _request_cancel(self) -> None:
        try:
            self.cancel_file.write_text("cancel", encoding="utf-8")
        except Exception:
            pass

    def cancel(self, grace_ms: int = 4000) -> None:
        if not self.running():
            return
        self._request_cancel()
        p = self.proc
        QTimer.singleShot(grace_ms, lambda: p.kill() if p.poll() is None else None)

    def shutdown(self) -> None:
        """Al cerrar la app: no deja procesos del motor vivos."""
        if not self.running():
            return
        self._request_cancel()
        try:
            self.proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)
