import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from separa.engine import models

ROOT = Path(__file__).resolve().parent.parent


def run_engine(args, env_extra=None, stdin=subprocess.DEVNULL):
    env = dict(os.environ, **(env_extra or {}))
    p = subprocess.run([sys.executable, "-m", "separa", "--engine", *args], cwd=ROOT,
                       capture_output=True, text=True, encoding="utf-8", env=env, stdin=stdin, timeout=300)
    events = [json.loads(line) for line in p.stdout.splitlines() if line.strip()]
    return p.returncode, events, p.stderr


def test_manifest_flags_non_commercial_weights():
    e = models.get_model_entry("htdemucs_6s")
    assert e["commercial_use_allowed"] is False and e["redistribution_allowed"] is False
    assert e["bundled_in_installer"] is False


def test_status_reports_missing_model():
    code, ev, _ = run_engine(["status"])
    assert code == 0 and ev[0]["type"] == "status"
    assert ev[0]["model"]["installed"] is False


def test_separate_without_model_fails_clearly(song, tmp_path):
    code, ev, _ = run_engine(["separate", "--input", song["path"], "--out", str(tmp_path)])
    assert code == 1
    err = ev[-1]
    assert err["type"] == "error" and err["code"] == "MODEL_MISSING"
    assert "Descargar modelo" in err["hint"]
    assert not any(e["type"] == "track" for e in ev), "no debe generar pistas falsas"


def test_bad_format_error(tmp_path):
    bad = tmp_path / "no es audio.wav"
    bad.write_bytes(b"hola")
    root = Path(os.environ["SEPARA_DATA_DIR"]) / "Models"
    root.mkdir(parents=True, exist_ok=True)
    code, ev, _ = run_engine(["separate", "--input", str(bad), "--out", str(tmp_path)])
    assert ev[-1]["code"] == "FORMAT"


def test_corrupt_model_detected(tmp_path):
    root = tmp_path / "m"
    root.mkdir()
    (root / "htdemucs_6s.yaml").write_text("models: ['5c90dfd2']\n", encoding="utf-8")
    (root / "5c90dfd2-34c22ccb.th").write_bytes(b"pesos falsos")
    st = models.model_status("htdemucs_6s", root)
    assert not st["installed"] and st["corrupt"] == ["5c90dfd2-34c22ccb.th"]
    with pytest.raises(models.ModelError) as ei:
        models.verify_model("htdemucs_6s", root)
    assert ei.value.code == "MODEL_HASH"


def test_error_classification():
    from separa.engine.worker import classify_error

    assert classify_error(PermissionError())[0] == "PERMISSION"
    assert classify_error(RuntimeError("CUDA out of memory"))[0] == "MEMORY"
    assert classify_error(FileNotFoundError(2, "x", "Z:/red/c.wav"))[0] == "NOT_FOUND"


def test_missing_input_is_not_found(tmp_path):
    code, ev, _ = run_engine(["separate", "--input", str(tmp_path / "no existe.wav"), "--out", str(tmp_path)])
    assert ev[-1]["code"] == "NOT_FOUND"


def _fresh_watchdog(*args):
    import threading

    from separa.engine import worker

    worker._cancel.clear()
    t = threading.Thread(target=worker._watchdog, args=args, daemon=True)
    t.start()
    return worker, t


def test_cancel_file_cancels(tmp_path):
    f = tmp_path / "cancel"
    worker, t = _fresh_watchdog(str(f), None)
    assert not worker._cancel.wait(0.6)
    f.write_text("cancel")
    assert worker._cancel.wait(3)
    worker._cancel.clear()


def test_dead_parent_cancels():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    worker, t = _fresh_watchdog(None, p.pid)
    assert worker._cancel.wait(3)
    worker._cancel.clear()
    from separa.engine.worker import _pid_alive
    assert _pid_alive(os.getpid())


def test_engine_with_control_args_and_no_stdin_pipe(tmp_path):
    """Igual que lo lanza la interfaz: --cancel-file/--parent-pid y sin tubería en stdin."""
    code, ev, _ = run_engine(["--cancel-file", str(tmp_path / "c"), "--parent-pid", str(os.getpid()), "status"])
    assert code == 0 and ev[0]["type"] == "status"


def test_engine_client_does_not_give_engine_a_stdin_pipe(monkeypatch):
    """Regresión del bloqueo en Windows: el motor nunca debe recibir stdin como tubería."""
    pytest.importorskip("PySide6")
    from separa.ui import engine_client

    seen = {}

    class FakePopen:
        def __init__(self, cmd, **kw):
            seen.update(kw, cmd=cmd)
            self.stdout, self.stderr = iter(()), iter(())

        def poll(self):
            return 0

        def wait(self, timeout=None):
            return 0

    monkeypatch.setattr(engine_client.subprocess, "Popen", FakePopen)
    c = engine_client.EngineClient()
    c.start(["status"])
    assert seen["stdin"] is subprocess.DEVNULL
    assert "--cancel-file" in seen["cmd"] and "--parent-pid" in seen["cmd"]


def test_melody_command(song, oracle, tmp_path):
    from separa.engine.separator import Request, run

    res = run(Request(song["path"], str(tmp_path)), backend_factory=oracle)
    code, ev, _ = run_engine(["melody", "--folder", res.folder, "--sources", "vocals,piano"])
    assert code == 0, ev
    done = ev[-1]
    assert done["type"] == "done" and [t["id"] for t in done["tracks"]] == ["melody", "harmony"]
    assert done["tracks"][0]["sources"] == ["vocals", "piano"]
