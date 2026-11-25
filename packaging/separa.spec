# PyInstaller: distribución en carpeta (onedir). Se evita «onefile» porque se
# autoextrae en %TEMP% en cada arranque, es más lento con torch y Microsoft
# Defender lo marca con más frecuencia.
# Uso:  python -m PyInstaller packaging\separa.spec --noconfirm --clean
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent

datas = [
    (str(ROOT / "models" / "manifest.json"), "models"),
    (str(ROOT / "assets"), "assets"),
    (str(ROOT / "THIRD_PARTY_NOTICES.md"), "."),
    (str(ROOT / "LICENSES"), "LICENSES"),
]
datas += collect_data_files("demucs")  # YAML de configuración de los modelos

hidden = collect_submodules("demucs") + ["separa.engine.worker", "separa.ui.app"]

excludes = [
    "tkinter", "matplotlib", "IPython", "jupyter", "notebook", "pytest",
    "torch.utils.tensorboard", "tensorboard", "torchvision", "torchaudio",
    "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.Qt3DCore",
    "PySide6.QtQuick", "PySide6.QtQml", "PySide6.QtCharts", "PySide6.QtDataVisualization",
    "PySide6.QtMultimedia", "PySide6.QtPdf",
]

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=hidden,
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="SeparaStudio",
    icon=str(ROOT / "assets" / "icon.ico"),
    console=False,          # la interfaz no abre consola; el motor usa pipes
    upx=False,              # UPX dispara falsos positivos de antivirus
    version=str(ROOT / "packaging" / "version_info.txt"),
)
# Motor: mismo código, subsistema consola (stdout/stderr fiables por pipe).
# La interfaz lo lanza con CREATE_NO_WINDOW, así que no se ve ninguna consola.
engine_exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="SeparaEngine",
    icon=str(ROOT / "assets" / "icon.ico"),
    console=True,
    upx=False,
    version=str(ROOT / "packaging" / "version_info.txt"),
)
coll = COLLECT(exe, engine_exe, a.binaries, a.datas, name="SeparaStudio", upx=False)
