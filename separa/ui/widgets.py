from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QSlider,
                               QVBoxLayout, QWidget)

from ..config import AUDIO_EXTENSIONS, PROJECT_EXTENSION


def fmt_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    m, s = divmod(seconds, 60)
    return f"{int(m):02d}:{s:05.2f}"


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")


class DropZone(QFrame):
    fileDropped = Signal(str)
    clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Zona para soltar o elegir una canción")
        self.setFixedHeight(104)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        self.title = QLabel("Arrastra una canción aquí")
        self.title.setObjectName("Big")
        self.title.setAlignment(Qt.AlignCenter)
        self.sub = QLabel("o haz clic para elegirla · WAV, MP3, FLAC, OGG, AIFF")
        self.sub.setObjectName("Muted")
        self.sub.setAlignment(Qt.AlignCenter)
        self.sub.setWordWrap(True)
        lay.addWidget(self.title)
        lay.addWidget(self.sub)

    def _set_hover(self, on: bool):
        self.setProperty("hover", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        urls = e.mimeData().urls()
        if urls and urls[0].isLocalFile() and Path(urls[0].toLocalFile()).suffix.lower() in AUDIO_EXTENSIONS + (PROJECT_EXTENSION,):
            e.acceptProposedAction()
            self._set_hover(True)

    def dragLeaveEvent(self, e):
        self._set_hover(False)

    def dropEvent(self, e):
        self._set_hover(False)
        self.fileDropped.emit(e.mimeData().urls()[0].toLocalFile())

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.clicked.emit()
        else:
            super().keyPressEvent(e)


class Timeline(QWidget):
    """Forma de onda de la mezcla + cabezal. Clic o arrastre para hacer seek."""
    seekRequested = Signal(float)  # fracción 0–1

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(70)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("Línea temporal")
        self.peaks: np.ndarray | None = None
        self.frac = 0.0
        self.colors = ("#5B5380", "#FF8A7D", "#F4F1FF")
        self._drag = False

    def set_colors(self, wave: str, played: str, head: str):
        self.colors = (wave, played, head)
        self.update()

    def set_audio(self, mix: np.ndarray | None, bins: int = 900):
        if mix is None or len(mix) == 0:
            self.peaks = None
        else:
            mono = np.abs(mix).max(axis=1) if mix.ndim == 2 else np.abs(mix)
            n = len(mono) // bins * bins
            if n == 0:
                self.peaks = np.array([mono.max()])
            else:
                self.peaks = mono[:n].reshape(bins, -1).max(axis=1)
            m = self.peaks.max() or 1.0
            self.peaks = self.peaks / m
        self.update()

    def set_position(self, frac: float):
        self.frac = float(min(1.0, max(0.0, frac)))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        mid = h / 2
        wave, played, head = (QColor(c) for c in self.colors)
        if self.peaks is not None:
            n = len(self.peaks)
            bw = w / n
            for i, v in enumerate(self.peaks):
                x = i * bw
                hh = max(1.0, v * (h * 0.45))
                p.fillRect(QRectF(x, mid - hh, max(1.0, bw * 0.7), 2 * hh),
                           played if (i + 0.5) / n <= self.frac else wave)
        else:
            p.fillRect(QRectF(0, mid - 1, w, 2), wave)
        x = min(w - 5.0, max(5.0, self.frac * w))
        p.fillRect(QRectF(x - 1, 0, 2, h), head)
        path = QPainterPath()
        path.addEllipse(QRectF(x - 5, 0, 10, 10))
        p.fillPath(path, head)

    def _emit(self, e):
        self.seekRequested.emit(min(1.0, max(0.0, e.position().x() / max(1, self.width()))))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = True
            self._emit(e)

    def mouseMoveEvent(self, e):
        if self._drag:
            self._emit(e)

    def mouseReleaseEvent(self, e):
        self._drag = False

    def keyPressEvent(self, e):
        step = 0.01 if not (e.modifiers() & Qt.ShiftModifier) else 0.05
        if e.key() == Qt.Key_Left:
            self.seekRequested.emit(max(0.0, self.frac - step))
        elif e.key() == Qt.Key_Right:
            self.seekRequested.emit(min(1.0, self.frac + step))
        else:
            super().keyPressEvent(e)


class TrackRow(QFrame):
    changed = Signal()

    def __init__(self, state, parent=None):
        super().__init__(parent)
        self.state = state
        self.setObjectName("TrackRow")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(10)

        dot = QLabel()
        dot.setFixedSize(12, 12)
        dot.setStyleSheet(f"background:{state.color}; border-radius:6px;")
        lay.addWidget(dot)

        name = QLabel(state.name)
        name.setMinimumWidth(130)
        name.setStyleSheet("font-weight:600;")
        lay.addWidget(name)
        if state.experimental:
            b = QLabel("EXPERIMENTAL")
            b.setObjectName("Badge")
            lay.addWidget(b)
        if state.status in ("weak", "empty"):
            b = QLabel("POSIBLEMENTE VACÍA" if state.status == "weak" else "VACÍA")
            b.setObjectName("BadgeWarn")
            b.setToolTip("El modelo encontró muy poco en esta pista: puede que el instrumento no esté "
                         "en la canción o que solo haya sangrado de otros. Escúchala con «S».")
            lay.addWidget(b)
            name.setStyleSheet("font-weight:600; color: palette(mid);")
        if state.sources:
            from ..config import STEM_BY_ID
            full = "de " + ", ".join(STEM_BY_ID[x].label for x in state.sources)
            src = QLabel(full)
            src.setObjectName("Muted")
            src.setToolTip(full)
            src.setMaximumWidth(170)
            src.setText(src.fontMetrics().elidedText(full, Qt.ElideRight, 170))
            lay.addWidget(src)
        lay.addStretch(1)
        if state.rms_db is not None:
            lvl = QLabel(f"{state.rms_db:.0f} dB")
            lvl.setObjectName("Muted")
            lvl.setToolTip("Nivel medio de la pista (RMS, dBFS)")
            lvl.setFixedWidth(52)
            lvl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            lay.addWidget(lvl)

        self.mute = QPushButton("M")
        self.mute.setObjectName("Toggle")
        self.mute.setProperty("kind", "mute")
        self.mute.setCheckable(True)
        self.mute.setChecked(state.mute)
        self.mute.setToolTip("Silenciar (no detiene la reproducción)")
        self.mute.setAccessibleName(f"Silenciar {state.name}")
        self.solo = QPushButton("S")
        self.solo.setObjectName("Toggle")
        self.solo.setProperty("kind", "solo")
        self.solo.setCheckable(True)
        self.solo.setChecked(state.solo)
        self.solo.setToolTip("Solo (se pueden activar varios)")
        self.solo.setAccessibleName(f"Solo {state.name}")
        self.vol = QSlider(Qt.Horizontal)
        self.vol.setRange(0, 200)
        self.vol.setValue(round(state.volume * 100))
        self.vol.setFixedWidth(170)
        self.vol.setAccessibleName(f"Volumen {state.name}")
        self.pct = QLabel()
        self.pct.setFixedWidth(44)
        self.pct.setObjectName("Muted")
        self._update_pct()
        for w in (self.mute, self.solo, self.vol, self.pct):
            lay.addWidget(w)

        self.mute.toggled.connect(self._on)
        self.solo.toggled.connect(self._on)
        self.vol.valueChanged.connect(self._on)

    def _update_pct(self):
        self.pct.setText(f"{self.vol.value()} %")

    def _on(self, *_):
        self.state.mute = self.mute.isChecked()
        self.state.solo = self.solo.isChecked()
        self.state.volume = self.vol.value() / 100.0
        self._update_pct()
        self.changed.emit()
