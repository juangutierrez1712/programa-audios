"""Gestión explícita de modelos: manifiesto, descarga a petición y verificación.

Nunca se descarga un modelo en silencio durante una separación: si falta, el
motor devuelve MODEL_MISSING y la interfaz pide permiso para descargarlo.

Verificación: Demucs nombra sus pesos «<firma>-<sha256[:8]>.th». Se comprueba
ese prefijo. Si en el manifiesto se rellena «sha256» completo (recomendado tras
la primera descarga verificada), se exige el hash completo.
"""
from __future__ import annotations

import hashlib
import json
import os
import urllib.request
import uuid
from pathlib import Path
from typing import Callable

from ..config import models_dir, resource_path


class ModelError(Exception):
    def __init__(self, code: str, message: str, hint: str = ""):
        super().__init__(message)
        self.code = code
        self.message = message
        self.hint = hint


def load_manifest() -> dict:
    with open(resource_path("models", "manifest.json"), encoding="utf-8") as fh:
        return json.load(fh)


def get_model_entry(model_id: str) -> dict:
    for m in load_manifest()["models"]:
        if m["id"] == model_id:
            return m
    raise ModelError("MODEL_UNKNOWN", f"El modelo «{model_id}» no está en el manifiesto.")


def sha256_file(path: Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _verify_file(path: Path, spec: dict) -> None:
    if "inline" in spec:
        if path.read_text(encoding="utf-8") != spec["inline"]:
            raise ModelError("MODEL_HASH", f"El archivo {path.name} fue modificado.",
                             "Vuelve a descargar el modelo desde la aplicación.")
        return
    digest = sha256_file(path)
    full = spec.get("sha256")
    prefix = spec.get("sha256_prefix")
    if full and digest != full.lower():
        raise ModelError("MODEL_HASH", f"Hash incorrecto en {path.name}.",
                         "El archivo está dañado o fue alterado. Vuelve a descargarlo.")
    if prefix and not digest.startswith(prefix.lower()):
        raise ModelError("MODEL_HASH", f"Hash incorrecto en {path.name}.",
                         "El archivo está dañado o fue alterado. Vuelve a descargarlo.")


def model_status(model_id: str, root: Path | None = None) -> dict:
    root = root or models_dir()
    entry = get_model_entry(model_id)
    missing, bad = [], []
    for spec in entry["files"]:
        p = root / spec["name"]
        if not p.exists():
            missing.append(spec["name"])
            continue
        try:
            _verify_file(p, spec)
        except ModelError:
            bad.append(spec["name"])
    return {"id": model_id, "installed": not missing and not bad,
            "missing": missing, "corrupt": bad, "dir": str(root)}


def verify_model(model_id: str, root: Path | None = None) -> Path:
    """Fail-closed: lanza ModelError si algo falta o no coincide."""
    root = root or models_dir()
    entry = get_model_entry(model_id)
    for spec in entry["files"]:
        p = root / spec["name"]
        if not p.exists():
            raise ModelError("MODEL_MISSING",
                             f"Falta el modelo «{entry['display_name']}».",
                             "Pulsa «Descargar modelo» (unos 55 MB, solo una vez).")
        _verify_file(p, spec)
    return root


def install_model(model_id: str, root: Path | None = None,
                  progress: Callable[[float, str], None] | None = None,
                  cancelled: Callable[[], bool] | None = None) -> Path:
    root = root or models_dir()
    root.mkdir(parents=True, exist_ok=True)
    entry = get_model_entry(model_id)
    for spec in entry["files"]:
        target = root / spec["name"]
        if target.exists():
            try:
                _verify_file(target, spec)
                continue
            except ModelError:
                target.unlink()
        if "inline" in spec:
            target.write_text(spec["inline"], encoding="utf-8")
            continue
        tmp = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.part")
        try:
            req = urllib.request.Request(spec["url"], headers={"User-Agent": "SeparaStudio"})
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as out:
                total = int(resp.headers.get("Content-Length") or 0)
                done = 0
                while True:
                    if cancelled and cancelled():
                        raise ModelError("CANCELLED", "Descarga cancelada.")
                    buf = resp.read(1 << 16)
                    if not buf:
                        break
                    out.write(buf)
                    done += len(buf)
                    if progress and total:
                        progress(done / total, spec["name"])
            _verify_file(tmp, spec)
            os.replace(tmp, target)
        except ModelError:
            raise
        except Exception as exc:
            raise ModelError("DOWNLOAD_FAILED", f"No se pudo descargar {spec['name']}: {exc}",
                             "Comprueba la conexión a internet y vuelve a intentarlo. "
                             "También puedes copiar el archivo a mano en la carpeta de modelos.") from exc
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
    return root
