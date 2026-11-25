"""Genera THIRD_PARTY_NOTICES.md y la carpeta LICENSES/ a partir de los
paquetes REALMENTE instalados (árbol de dependencias de requirements.txt).

    python scripts/collect_licenses.py

Ejecútalo en el mismo entorno con el que compilas, antes de PyInstaller.
"""
from __future__ import annotations

import re
import shutil
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOP = [l.split("==")[0].strip() for l in (ROOT / "requirements.txt").read_text().splitlines()
       if l.strip() and not l.startswith("#")]

# Componentes nativos incluidos dentro de las ruedas que conviene señalar.
NATIVE = {
    "soundfile": "Incluye libsndfile (LGPL-2.1) como DLL enlazada dinámicamente; "
                 "se puede sustituir reemplazando el archivo libsndfile*.dll de la instalación.",
    "sounddevice": "Incluye PortAudio (licencia MIT) como DLL.",
    "pyside6": "Qt 6 bajo LGPL-3.0, enlazado dinámicamente (DLL Qt6*.dll sustituibles). "
               "Código fuente de Qt: https://download.qt.io/official_releases/qt/",
    "torch": "Incluye bibliotecas de terceros (oneDNN, etc.); ver su licencia completa en LICENSES/torch.",
    "lameenc": "Envuelve LAME (LGPL-2.0). No se usa para leer audio en esta app; lo arrastra demucs.",
}


def norm(n: str) -> str:
    return re.sub(r"[-_.]+", "-", n).lower()


def requires(dist) -> list[str]:
    out = []
    for r in dist.requires or []:
        if "extra ==" in r:
            continue
        out.append(re.split(r"[ ;<>=!~\[(]", r, maxsplit=1)[0])
    return out


def walk() -> dict[str, metadata.Distribution]:
    seen: dict[str, metadata.Distribution] = {}
    stack = list(TOP)
    while stack:
        name = stack.pop()
        try:
            d = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        key = norm(d.metadata["Name"])
        if key in seen:
            continue
        seen[key] = d
        stack.extend(requires(d))
    return dict(sorted(seen.items()))


def license_of(d) -> str:
    m = d.metadata
    lic = m.get("License-Expression") or ""
    if not lic:
        raw = (m.get("License") or "").strip()
        lic = raw.splitlines()[0][:80] if raw else ""
    if not lic:
        cls = [c.split("::")[-1].strip() for c in m.get_all("Classifier") or [] if c.startswith("License ::")]
        lic = ", ".join(cls)
    return lic or "Ver archivo de licencia"


def main():
    lic_dir = ROOT / "LICENSES"
    if lic_dir.exists():
        shutil.rmtree(lic_dir)
    lic_dir.mkdir()
    rows = []
    for key, d in walk().items():
        files = [f for f in (d.files or []) if re.search(r"(LICEN[CS]E|COPYING|NOTICE|AUTHORS)", f.name, re.I)
                 or "licenses" in str(f).lower()]
        target = lic_dir / key
        copied = 0
        for f in files:
            src = Path(d.locate_file(f))
            if src.is_file() and src.stat().st_size < 2_000_000:
                target.mkdir(exist_ok=True)
                shutil.copy2(src, target / f"{copied:02d}_{src.name}")
                copied += 1
        if copied == 0:
            target.mkdir(exist_ok=True)
            home = d.metadata.get("Home-page") or next(
                (u.split(",", 1)[1].strip() for u in d.metadata.get_all("Project-URL") or []), "")
            (target / "LEEME.txt").write_text(
                f"{d.metadata['Name']} {d.version}\nLicencia declarada: {license_of(d)}\n"
                f"El paquete no incluye el texto. Proyecto: {home}\n", encoding="utf-8")
        rows.append((d.metadata["Name"], d.version, license_of(d), copied, NATIVE.get(key, "")))

    lines = [
        "# Avisos de terceros — Separa Studio",
        "",
        "Generado automáticamente por `scripts/collect_licenses.py` desde los paquetes instalados.",
        "Los textos completos están en la carpeta `LICENSES/`.",
        "",
        "## Modelo de separación (NO incluido en el instalador)",
        "",
        "- **Demucs v4 `htdemucs_6s`** — código MIT (Meta Platforms, Inc.). Los **pesos** se descargan",
        "  aparte por el usuario. Según el README oficial, su licencia *no es clara* y «probablemente",
        "  CC BY-NC» (solo uso no comercial). Ver `docs/LICENCIAS_Y_MODELOS.md`.",
        "",
        "## Paquetes",
        "",
        "| Paquete | Versión | Licencia | Archivos | Nota |",
        "|---|---|---|---|---|",
    ]
    for name, ver, lic, n, note in rows:
        lines.append(f"| {name} | {ver} | {lic} | {n} | {note} |")
    lines += ["", "## Aviso LGPL", "",
              "Qt (PySide6) y libsndfile se distribuyen bajo LGPL y se cargan como bibliotecas dinámicas",
              "independientes. Puedes sustituirlas por versiones modificadas reemplazando las DLL",
              "correspondientes en la carpeta de instalación. Si necesitas el código fuente exacto de",
              "estas bibliotecas, solicítalo al editor de la aplicación (oferta válida 3 años).", ""]
    (ROOT / "THIRD_PARTY_NOTICES.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"{len(rows)} paquetes; avisos en THIRD_PARTY_NOTICES.md")


if __name__ == "__main__":
    main()
