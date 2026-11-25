from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from .. import APP_ID, APP_NAME
from ..config import configure_runtime_caches, logs_dir, resource_path


def run_app(argv: list[str]) -> int:
    configure_runtime_caches()
    log = logging.getLogger("separa")
    log.setLevel(logging.INFO)
    fh = RotatingFileHandler(logs_dir() / "app.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(fh)

    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    if sys.platform == "win32":
        try:  # icono propio en la barra de tareas
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_ID)
    icon = resource_path("assets", "icon.ico")
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))

    from .main_window import MainWindow

    win = MainWindow()
    win.show()
    if argv:
        win.open_path(argv[0])
    return app.exec()
