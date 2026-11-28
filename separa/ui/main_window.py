from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, QObject, QSettings, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFrame,
                               QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

from .. import APP_ID, APP_NAME, __version__, audio_io, project
from ..config import (AUDIO_EXTENSIONS, BASE_STEMS, PROJECT_EXTENSION,
                      STEM_BY_ID, logs_dir, models_dir, resource_path)
from ..mixer import MixEngine, Player, TrackState, effective_gains, export_mix
from .engine_client import EngineClient
from .theme import PALETTES, stylesheet
from .widgets import Card, DropZone, Timeline, TrackRow, fmt_time


def section(text: str) -> QLabel:
    lbl = QLabel(text.upper())
    lbl.setObjectName("Section")
    return lbl


class SpaceFilter(QObject):
    """Espacio = play/pausa, salvo al escribir texto o con un diálogo modal abierto."""

    def __init__(self, win):
        super().__init__(win)
        self.win = win

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.KeyPress and ev.key() == Qt.Key_Space and not ev.isAutoRepeat():
            app = QApplication.instance()
            if app.activeModalWidget() is not None or app.activeWindow() is not self.win:
                return False
            if isinstance(app.focusWidget(), (QLineEdit, QPlainTextEdit, QComboBox)):
                return False
            if self.win.engine is not None:
                self.win.toggle_play()
                return True
        return False


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings(APP_ID, APP_ID)
        self.setWindowTitle(APP_NAME)
        self.resize(1240, 800)
        self.setMinimumSize(900, 600)

        self.input_path: str | None = None
        self.out_root: str | None = self.settings.value("out_root", None)
        self.result_folder: str | None = None
        self.project_path: str | None = None
        self.states: list[TrackState] = []
        self.data: list[np.ndarray] = []
        self.sr = 44100
        self.engine: MixEngine | None = None
        self.player: Player | None = None
        self.cuda = False
        self.model_ok = False
        self.client = EngineClient(self)
        self.client.event.connect(self._on_engine_event)
        self.client.finished.connect(self._on_engine_finished)
        self._mode = None  # "status" | "download" | "separate"

        self._build_menu()
        self._build_ui()
        self.theme = self.settings.value("theme", "dark")
        self.apply_theme(self.theme)

        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        QApplication.instance().installEventFilter(SpaceFilter(self))
        self._refresh_buttons()
        QTimer.singleShot(100, self.check_status)

    # ------------------------------------------------------------------ UI
    def _build_menu(self):
        mb = self.menuBar()
        m = mb.addMenu("&Archivo")
        for text, slot, key in [("Abrir canción…", self.choose_file, QKeySequence.Open),
                                ("Abrir proyecto…", self.choose_project, None),
                                ("Guardar proyecto", self.save_project, QKeySequence.Save),
                                (None, None, None),
                                ("Salir", self.close, QKeySequence.Quit)]:
            if text is None:
                m.addSeparator()
                continue
            a = QAction(text, self)
            if key:
                a.setShortcut(key)
            a.triggered.connect(slot)
            m.addAction(a)
        h = mb.addMenu("A&yuda")
        for text, slot in [("Abrir carpeta de registros", lambda: self._open_dir(logs_dir())),
                           ("Abrir carpeta de modelos", lambda: self._open_dir(models_dir())),
                           ("Licencias y avisos", self.show_licenses),
                           ("Acerca de", self.show_about)]:
            a = QAction(text, self)
            a.triggered.connect(slot)
            h.addAction(a)

    def _build_ui(self):
        root = QWidget()
        outer = QVBoxLayout(root)
        outer.setContentsMargins(22, 14, 22, 18)
        outer.setSpacing(14)

        # Cabecera
        head = QHBoxLayout()
        brand = QLabel("Separa")
        brand.setObjectName("Brand")
        dot = QLabel("●")
        dot.setObjectName("BrandDot")
        studio = QLabel("Studio")
        studio.setObjectName("Brand")
        studio.setStyleSheet("font-weight:300;")
        head.addWidget(brand)
        head.addWidget(dot)
        head.addWidget(studio)
        tag = QLabel("   de una mezcla a sus pistas, en tu equipo")
        tag.setObjectName("Muted")
        head.addWidget(tag)
        head.addStretch(1)
        self.theme_btn = QPushButton("Tema claro")
        self.theme_btn.setAccessibleName("Cambiar tema")
        self.theme_btn.clicked.connect(lambda: self.apply_theme("light" if self.theme == "dark" else "dark"))
        head.addWidget(self.theme_btn)
        outer.addLayout(head)

        body = QHBoxLayout()
        body.setSpacing(16)
        outer.addLayout(body, 1)

        # ---------------- panel izquierdo
        left = Card()
        left.setFixedWidth(370)
        LO = QVBoxLayout(left)
        LO.setContentsMargins(4, 8, 4, 18)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        L = QVBoxLayout(inner)
        L.setContentsMargins(14, 10, 14, 6)
        L.setSpacing(8)
        scroll.setWidget(inner)
        LO.addWidget(scroll, 1)

        L.addWidget(section("1 · Canción"))
        self.drop = DropZone()
        self.drop.fileDropped.connect(self.open_path)
        self.drop.clicked.connect(self.choose_file)
        L.addWidget(self.drop)
        self.file_info = QLabel("Ningún archivo cargado.")
        self.file_info.setObjectName("Muted")
        self.file_info.setWordWrap(True)
        L.addWidget(self.file_info)

        note = QLabel("Se separan siempre las seis pistas: voces, batería, bajo, guitarra, piano "
                      "y «Otros» (vientos, cuerdas, sintetizadores…). Después escuchas y eliges "
                      "qué guardar.")
        note.setObjectName("Muted")
        note.setWordWrap(True)
        L.addWidget(note)

        L.addWidget(section("2 · Carpeta de trabajo"))
        self.folder_btn = QPushButton("Elegir carpeta…")
        self.folder_btn.clicked.connect(self.choose_folder)
        L.addWidget(self.folder_btn)
        self.folder_lbl = QLabel(self.out_root or "Sin elegir")
        self.folder_lbl.setObjectName("Muted")
        self.folder_lbl.setWordWrap(True)
        L.addWidget(self.folder_lbl)

        L.addWidget(section("3 · Procesador"))
        self.device = QComboBox()
        self.device.addItem("Automático", "auto")
        self.device.addItem("CPU", "cpu")
        self.device.addItem("GPU NVIDIA", "cuda")
        self.device.setAccessibleName("Procesador")
        L.addWidget(self.device)
        self.model_lbl = QLabel("Iniciando el motor de separación (la primera vez puede tardar)…")
        self.model_lbl.setObjectName("Muted")
        self.model_lbl.setWordWrap(True)
        L.addWidget(self.model_lbl)
        self.dl_btn = QPushButton("Descargar modelo (≈55 MB)")
        self.dl_btn.clicked.connect(self.download_model)
        self.dl_btn.hide()
        L.addWidget(self.dl_btn)
        L.addStretch(1)
        actions = QVBoxLayout()
        actions.setContentsMargins(14, 6, 14, 0)
        self.go = QPushButton("Separar")
        self.go.setObjectName("Primary")
        self.go.clicked.connect(self.start_separation)
        actions.addWidget(self.go)
        self.cancel_btn = QPushButton("Cancelar")
        self.cancel_btn.clicked.connect(self.cancel)
        self.cancel_btn.hide()
        actions.addWidget(self.cancel_btn)
        LO.addLayout(actions)
        body.addWidget(left)

        # ---------------- panel derecho
        right = QVBoxLayout()
        right.setSpacing(14)
        body.addLayout(right, 1)

        status = Card()
        S = QVBoxLayout(status)
        S.setContentsMargins(18, 14, 18, 14)
        self.stage = QLabel("Listo.")
        self.stage.setObjectName("Big")
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setAccessibleName("Progreso de la separación")
        self.detail = QLabel("")
        self.detail.setObjectName("Muted")
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        S.addWidget(self.stage)
        S.addWidget(self.progress)
        S.addWidget(self.detail)
        right.addWidget(status)

        playerc = Card()
        P = QVBoxLayout(playerc)
        P.setContentsMargins(18, 14, 18, 14)
        prow = QHBoxLayout()
        self.play_btn = QPushButton("▶")
        self.play_btn.setObjectName("Round")
        self.play_btn.setAccessibleName("Reproducir o pausar (Espacio)")
        self.play_btn.setToolTip("Reproducir / pausa (Espacio)")
        self.play_btn.clicked.connect(self.toggle_play)
        self.stop_btn = QPushButton("■")
        self.stop_btn.setObjectName("Round")
        self.stop_btn.setAccessibleName("Detener y volver al inicio")
        self.stop_btn.setToolTip("Detener y volver al inicio")
        self.stop_btn.clicked.connect(self.stop)
        self.time_lbl = QLabel("00:00.00 / 00:00.00")
        self.time_lbl.setObjectName("Time")
        self.time_lbl.setMinimumWidth(190)
        prow.addWidget(self.play_btn)
        prow.addWidget(self.stop_btn)
        prow.addSpacing(10)
        prow.addWidget(self.time_lbl)
        prow.addStretch(1)
        self.out_dev = QComboBox()
        self.out_dev.setMinimumWidth(140)
        self.out_dev.setMaximumWidth(280)
        self.out_dev.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.out_dev.setMinimumContentsLength(14)
        self.out_dev.setAccessibleName("Dispositivo de salida de audio")
        self.out_dev.setToolTip("Dispositivo de salida de audio")
        self._fill_devices()
        self.out_dev.currentIndexChanged.connect(self._device_changed)
        prow.addWidget(self.out_dev)
        P.addLayout(prow)
        self.timeline = Timeline()
        self.timeline.seekRequested.connect(self.seek_frac)
        P.addWidget(self.timeline)
        right.addWidget(playerc)

        tracksc = Card()
        T = QVBoxLayout(tracksc)
        T.setContentsMargins(18, 14, 18, 14)
        T.addWidget(section("Pistas"))
        self.track_area = QScrollArea()
        self.track_area.setWidgetResizable(True)
        self.track_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.track_host = QWidget()
        self.track_lay = QVBoxLayout(self.track_host)
        self.track_lay.setContentsMargins(0, 0, 0, 0)
        self.track_lay.setSpacing(6)
        self.empty_lbl = QLabel("Las pistas aparecerán aquí después de separar o al abrir un proyecto.")
        self.empty_lbl.setObjectName("Muted")
        self.track_lay.addWidget(self.empty_lbl)
        self.track_lay.addStretch(1)
        self.track_area.setWidget(self.track_host)
        T.addWidget(self.track_area, 1)
        brow = QHBoxLayout()
        self.stems_btn = QPushButton("Exportar pistas…")
        self.stems_btn.setObjectName("Accent")
        self.stems_btn.setToolTip("Elige qué pistas guardar; lo no elegido puede ir a «Otros».")
        self.stems_btn.clicked.connect(self.export_stems)
        self.melody_btn = QPushButton("Melodía y armonía…")
        self.melody_btn.setToolTip("Experimental: divide las pistas que elijas en melodía y "
                                   "acompañamiento, y exporta la melodía como MIDI.")
        self.melody_btn.clicked.connect(self.make_melody)
        self.export_btn = QPushButton("Exportar mezcla…")
        self.export_btn.clicked.connect(self.export_mix)
        self.save_btn = QPushButton("Guardar proyecto")
        self.save_btn.clicked.connect(self.save_project)
        self.open_btn = QPushButton("Abrir carpeta")
        self.open_btn.clicked.connect(lambda: self._open_dir(self.result_folder))
        brow.addWidget(self.stems_btn)
        brow.addWidget(self.melody_btn)
        brow.addWidget(self.export_btn)
        brow.addWidget(self.save_btn)
        brow.addStretch(1)
        brow.addWidget(self.open_btn)
        T.addLayout(brow)
        right.addWidget(tracksc, 1)

        self.setCentralWidget(root)

    def apply_theme(self, name: str):
        self.theme = name
        self.settings.setValue("theme", name)
        QApplication.instance().setStyleSheet(stylesheet(name))
        p = PALETTES[name]
        self.timeline.set_colors(p["wave"], p["wave_played"], p["text"])
        self.theme_btn.setText("Tema claro" if name == "dark" else "Tema oscuro")

    # ------------------------------------------------------------------ estado
    def _refresh_buttons(self):
        busy = self.client.running()
        ready = bool(self.input_path and self.out_root and self.model_ok)
        self.go.setEnabled(ready and not busy)
        self.go.setToolTip("" if ready else "Elige una canción y la carpeta de trabajo.")
        self.cancel_btn.setVisible(busy and self._mode in ("separate", "download", "melody"))
        has = self.engine is not None
        for w in (self.play_btn, self.stop_btn, self.export_btn, self.save_btn, self.timeline):
            w.setEnabled(has)
        for w in (self.stems_btn, self.melody_btn):
            w.setEnabled(has and not busy and bool(self.result_folder))
        self.open_btn.setEnabled(bool(self.result_folder))
        for w in [self.folder_btn, self.device, self.drop]:
            w.setEnabled(not busy)

    # ------------------------------------------------------------------ archivo
    def choose_file(self):
        start = self.settings.value("last_input_dir", str(Path.home()))
        exts = " ".join(f"*{e}" for e in AUDIO_EXTENSIONS)
        path, _ = QFileDialog.getOpenFileName(self, "Elegir canción", start,
                                              f"Audio ({exts});;Proyecto ({'*' + PROJECT_EXTENSION})")
        if path:
            self.open_path(path)

    def choose_project(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir proyecto", self.out_root or str(Path.home()),
                                              f"Proyecto Separa (*{PROJECT_EXTENSION})")
        if path:
            self.load_project(path)

    def open_path(self, path: str):
        if path.lower().endswith(PROJECT_EXTENSION):
            self.load_project(path)
            return
        try:
            info = audio_io.probe(path)
        except audio_io.AudioFormatError as exc:
            self._error("Formato no compatible", str(exc), "Prueba con WAV, MP3, FLAC, OGG o AIFF.")
            return
        self.input_path = path
        self.settings.setValue("last_input_dir", str(Path(path).parent))
        ch = {1: "mono", 2: "estéreo"}.get(info.channels, f"{info.channels} canales")
        self.drop.title.setText(Path(path).name)
        self.drop.sub.setText("Haz clic o arrastra otra para cambiarla")
        self.file_info.setText(f"{info.format} · {fmt_time(info.duration)} · {info.samplerate} Hz · {ch}")
        self._refresh_buttons()

    def choose_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Carpeta de resultados", self.out_root or str(Path.home()))
        if d:
            self.out_root = d
            self.settings.setValue("out_root", d)
            self.folder_lbl.setText(d)
            self._refresh_buttons()

    # ------------------------------------------------------------------ motor
    def check_status(self):
        self._mode = "status"
        try:
            self.client.start(["status"])
        except Exception as exc:
            self._mode = None
            self.model_lbl.setText(f"No se pudo iniciar el motor: {exc}")

    def download_model(self):
        self._mode = "download"
        self.stage.setText("Descargando modelo…")
        self.progress.setValue(0)
        self.client.start(["install-model"])
        self._refresh_buttons()

    def start_separation(self):
        if not (self.input_path and self.out_root):
            return
        self.unload_tracks()
        self._mode = "separate"
        self.detail.setText("")
        self.progress.setValue(0)
        self.stage.setText("Preparando…")
        self.client.start(["separate", "--input", self.input_path, "--out", self.out_root,
                           "--device", self.device.currentData()])
        self._refresh_buttons()

    def cancel(self):
        self.stage.setText("Cancelando…")
        self.client.cancel()

    def _on_engine_event(self, ev: dict):
        t = ev.get("type")
        if t == "status":
            m = ev["model"]
            self.model_ok = m["installed"]
            self.cuda = ev.get("cuda", False)
            if self.model_ok:
                self.model_lbl.setText("Modelo Demucs 6 fuentes instalado y verificado.")
                self.dl_btn.hide()
            else:
                self.model_lbl.setText("Falta el modelo de separación (se descarga una sola vez; "
                                       "después todo funciona sin internet).")
                self.dl_btn.show()
            gpu_item = self.device.model().item(2)
            gpu_item.setEnabled(self.cuda)
            self.device.setItemData(2, (f"GPU detectada: {ev.get('gpu')}" if self.cuda else
                                        "No hay GPU NVIDIA compatible con esta instalación."), Qt.ToolTipRole)
            if "torch_error" in ev:
                self.model_lbl.setText("El motor de IA no se pudo iniciar. Revisa el registro.")
        elif t == "stage":
            self.stage.setText(ev.get("message", ""))
            if "progress" in ev:
                self.progress.setValue(int(ev["progress"] * 1000))
        elif t == "progress":
            self.progress.setValue(int(ev["progress"] * 1000))
        elif t == "warning":
            self.detail.setText(ev["message"])
        elif t == "track":
            self.stage.setText(f"Guardada: {ev['name']}")
        elif t == "done":
            self.progress.setValue(1000)
            if self._mode == "download":
                self.stage.setText(ev.get("message", "Modelo instalado."))
            elif self._mode == "melody":
                self._melody_done(ev)
            else:
                self.stage.setText(f"Separación terminada en {ev['seconds']:.0f} s ({ev['device'].upper()}). "
                                   "Escucha las pistas y usa «Exportar pistas…» para elegir qué guardar.")
                self.detail.setText("\n".join(ev.get("notes", [])))
                self.result_folder = ev["folder"]
                self.load_tracks([self._state_from(t) for t in ev["tracks"]])
                self.project_path = str(Path(ev["folder"]) / (Path(self.input_path).stem + PROJECT_EXTENSION))
                self.save_project(silent=True)
        elif t == "cancelled":
            self.stage.setText("Proceso cancelado.")
            self.progress.setValue(0)
        elif t == "error":
            self.stage.setText("No se pudo completar.")
            self.detail.setText(f"{ev['message']}\n{ev.get('hint', '')}")
            if ev.get("code") == "MODEL_MISSING":
                self.model_ok = False
                self.dl_btn.show()

    def _on_engine_finished(self, code: int):
        mode = self._mode
        self._mode = None
        if mode == "download":
            QTimer.singleShot(0, self.check_status)
        elif mode == "status" and code != 0:
            self.model_lbl.setText("El motor no arrancó. Revisa Ayuda → Abrir carpeta de registros.")
        self._refresh_buttons()

    @staticmethod
    def _state_from(t: dict) -> TrackState:
        return TrackState(id=t["id"], name=t["name"], path=t["path"], color=t["color"],
                          experimental=t.get("experimental", False), status=t.get("status", "ok"),
                          rms_db=t.get("rms_db"), sources=list(t.get("sources", [])))

    # ------------------------------------------------------------------ exportar pistas / melodía
    def export_stems(self):
        if self.engine is None:
            return
        from ..stem_export import export_stems
        from .dialogs import ExportStemsDialog

        dlg = ExportStemsDialog(self.states, str(Path(self.result_folder) / "Exportadas"), self)
        if not dlg.exec():
            return
        try:
            r = export_stems(self.states, self.data, dlg.chosen(), dlg.dest(), self.sr, dlg.include_rest())
        except ValueError as exc:
            self._error("No se pudo exportar", str(exc), "")
            return
        except PermissionError:
            self._error("Permiso denegado", "No se puede escribir en esa carpeta o un archivo está abierto "
                        "en otro programa.", "Ciérralo o elige otra carpeta.")
            return
        names = ", ".join(Path(f).name for f in r["files"])
        self.detail.setText(f"Exportadas en {r['folder']}: {names}")
        self._open_dir(r["folder"])

    def make_melody(self):
        if self.engine is None or self.client.running():
            return
        from .dialogs import MelodyDialog

        dlg = MelodyDialog(self.states, self)
        if not dlg.exec():
            return
        self._mode = "melody"
        self.progress.setValue(0)
        self.stage.setText("Preparando melodía y armonía…")
        self.client.start(["melody", "--folder", self.result_folder, "--sources", ",".join(dlg.sources())])
        self._refresh_buttons()

    def _melody_done(self, ev: dict):
        new = [self._state_from(t) for t in ev["tracks"]]
        srcs = set(new[0].sources) if new else set()
        keep = [s for s in self.states if s.id not in ("melody", "harmony")]
        for s in keep:  # evitar oír el material dos veces: se silencian las pistas de origen
            if s.id in srcs:
                s.mute = True
        pos = self.engine.position() if self.engine else 0
        self.load_tracks(keep + new)
        if self.engine:
            self.engine.seek(pos)
        self.stage.setText(f"Melodía y armonía listas en {ev['seconds']:.0f} s.")
        self.detail.setText("\n".join(ev.get("notes", [])) +
                            "\nSe silenciaron sus pistas de origen para no oír el material dos veces.")
        if self.project_path:  # nunca abrir un diálogo «Guardar como» por sorpresa
            self.save_project(silent=True)

    # ------------------------------------------------------------------ pistas / reproductor
    def unload_tracks(self):
        if self.player:
            self.player.close()
        self.player = None
        self.engine = None
        self.data = []
        self.states = []
        while self.track_lay.count() > 1:
            w = self.track_lay.takeAt(0).widget()
            if w is not None and w is not self.empty_lbl:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.track_lay.insertWidget(0, self.empty_lbl)
        self.empty_lbl.show()
        self.timeline.set_audio(None)
        self._refresh_buttons()

    def load_tracks(self, states: list[TrackState]):
        self.unload_tracks()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            data, srs = [], set()
            for s in states:
                x, sr = audio_io.read(s.path)
                data.append(x)
                srs.add(sr)
            if len(srs) != 1 or len({d.shape[0] for d in data}) != 1:
                raise ValueError("Las pistas no tienen la misma frecuencia de muestreo o duración.")
            self.sr = srs.pop()
            self.states, self.data = states, data
            self.engine = MixEngine(data, self.sr)
            self.engine.set_gains(effective_gains(states))
            self.engine.current = self.engine.target.copy()
            self.timeline.set_audio(np.sum(data, axis=0))
        except Exception as exc:
            QApplication.restoreOverrideCursor()
            self._error("No se pudieron cargar las pistas", str(exc),
                        "Comprueba que los archivos siguen en la carpeta del proyecto.")
            self.unload_tracks()
            return
        QApplication.restoreOverrideCursor()
        self.empty_lbl.hide()
        for i, s in enumerate(states):
            row = TrackRow(s)
            row.changed.connect(self._gains_changed)
            self.track_lay.insertWidget(i, row)
        self._open_player()
        self._refresh_buttons()

    def _open_player(self):
        if self.engine is None:
            return
        self.player = Player(self.engine, self.out_dev.currentData())
        try:
            self.player.open()
        except Exception as exc:
            self.player = None
            self.detail.setText(f"Dispositivo de audio no disponible: {exc}. Elige otra salida.")

    def _fill_devices(self):
        self.out_dev.blockSignals(True)
        self.out_dev.clear()
        self.out_dev.addItem("Salida predeterminada", None)
        try:
            for idx, name in Player.output_devices():
                self.out_dev.addItem(name, idx)
        except Exception:
            pass
        self.out_dev.blockSignals(False)

    def _device_changed(self):
        if self.engine is None:
            return
        was = self.engine.playing
        self.engine.playing = False
        if self.player:
            self.player.close()
        self._open_player()
        self.engine.playing = was and self.player is not None

    def _gains_changed(self):
        if self.engine:
            self.engine.set_gains(effective_gains(self.states))

    def toggle_play(self):
        if self.engine is None:
            return
        if self.player is None or not self.player.healthy():
            self._open_player()
            if self.player is None:
                return
        if not self.engine.playing and self.engine.position() >= self.engine.length - 1:
            self.engine.seek(0)
        self.engine.playing = not self.engine.playing

    def stop(self):
        if self.engine:
            self.engine.playing = False
            self.engine.seek(0)

    def seek_frac(self, frac: float):
        if self.engine:
            self.engine.seek(int(frac * (self.engine.length - 1)))

    def _tick(self):
        if self.engine is None:
            self.play_btn.setText("▶")
            self.time_lbl.setText("00:00.00 / 00:00.00")
            self.timeline.set_position(0.0)
            return
        pos = self.engine.position()
        self.timeline.set_position(pos / max(1, self.engine.length))
        self.time_lbl.setText(f"{fmt_time(pos / self.sr)} / {fmt_time(self.engine.length / self.sr)}")
        self.play_btn.setText("❚❚" if self.engine.playing else "▶")
        if self.engine.playing and self.player is not None and not self.player.healthy():
            # El dispositivo desapareció (desconexión, suspensión…): intentar reabrir una vez.
            self.engine.playing = False
            self._fill_devices()
            self._open_player()
            if self.player is None:
                self.detail.setText("Se perdió el dispositivo de audio. Elige otra salida y pulsa ▶.")

    # ------------------------------------------------------------------ exportar / proyecto
    def export_mix(self):
        if self.engine is None:
            return
        default = str(Path(self.result_folder or self.out_root or Path.home()) / "Mezcla.wav")
        path, _ = QFileDialog.getSaveFileName(self, "Exportar mezcla", default, "WAV (*.wav)")
        if not path:
            return
        gains = effective_gains(self.states)
        try:
            r = export_mix(path, self.data, gains, self.sr, on_clip="ask")
            if r.get("needs_decision"):
                box = QMessageBox(self)
                box.setWindowTitle("La mezcla satura")
                box.setText(f"El pico de la mezcla es +{r['peak_db']:.1f} dBFS y recortaría en un WAV de 24 bits.")
                b_reduce = box.addButton(f"Bajar {r['peak_db'] + 0.1:.1f} dB y exportar", QMessageBox.AcceptRole)
                b_float = box.addButton("Exportar en 32 bits float (sin recorte)", QMessageBox.AcceptRole)
                box.addButton("Cancelar", QMessageBox.RejectRole)
                box.exec()
                if box.clickedButton() is b_reduce:
                    r = export_mix(path, self.data, gains, self.sr, on_clip="reduce")
                elif box.clickedButton() is b_float:
                    r = export_mix(path, self.data, gains, self.sr, on_clip="float")
                else:
                    return
            msg = f"Mezcla exportada: {Path(path).name} (pico {r['peak_db']:.1f} dBFS"
            if r.get("gain_applied_db"):
                msg += f", ganancia aplicada {r['gain_applied_db']:.1f} dB"
            self.detail.setText(msg + ").")
        except PermissionError:
            self._error("Permiso denegado", "No se puede escribir ahí o el archivo está abierto en otro programa.",
                        "Ciérralo o elige otra ubicación.")
        except Exception as exc:
            self._error("No se pudo exportar", str(exc), "")

    def save_project(self, silent: bool = False):
        if self.engine is None:
            return
        if not self.project_path:
            path, _ = QFileDialog.getSaveFileName(self, "Guardar proyecto", self.result_folder or "",
                                                  f"Proyecto Separa (*{PROJECT_EXTENSION})")
            if not path:
                return
            self.project_path = path
        try:
            project.save(self.project_path, self.input_path or "", self.sr, self.states)
            if not silent:
                self.detail.setText(f"Proyecto guardado: {Path(self.project_path).name}")
        except Exception as exc:
            self._error("No se pudo guardar el proyecto", str(exc), "")

    def load_project(self, path: str):
        try:
            meta, states = project.load(path)
        except Exception as exc:
            self._error("No se pudo abrir el proyecto", str(exc), "")
            return
        self.project_path = path
        self.result_folder = str(Path(path).parent)
        src = meta.get("source")
        if src and Path(src).exists():
            self.open_path(src)
        self.load_tracks(states)
        self.stage.setText(f"Proyecto abierto: {Path(path).name}")

    # ------------------------------------------------------------------ varios
    def _open_dir(self, d):
        if d:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def _error(self, title: str, msg: str, hint: str):
        QMessageBox.warning(self, title, f"{msg}\n\n{hint}".strip())

    def show_licenses(self):
        p = resource_path("THIRD_PARTY_NOTICES.md")
        text = p.read_text(encoding="utf-8") if p.exists() else "Consulta THIRD_PARTY_NOTICES.md."
        box = QMessageBox(self)
        box.setWindowTitle("Licencias y avisos")
        box.setText(text[:6000])
        box.exec()

    def show_about(self):
        QMessageBox.about(self, APP_NAME, f"{APP_NAME} {__version__}\n\nSeparación de pistas local "
                          "con Demucs (Meta AI). Ningún audio sale de tu equipo.")

    def closeEvent(self, e):
        if self.client.running() and self._mode == "separate":
            if QMessageBox.question(self, "Salir", "Hay una separación en curso. ¿Cancelarla y salir?") != QMessageBox.Yes:
                e.ignore()
                return
        self.client.shutdown()
        if self.player:
            self.player.close()
        e.accept()
