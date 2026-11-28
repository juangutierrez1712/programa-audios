from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QLabel, QPushButton, QVBoxLayout)

from ..config import STEM_BY_ID
from ..mixer import TrackState

STATUS_TEXT = {"weak": "posiblemente vacía", "empty": "vacía"}
PITCHED = ["vocals", "guitar", "piano", "other"]


def _label(s: TrackState) -> str:
    txt = s.name
    if s.status in STATUS_TEXT:
        txt += f"   ({STATUS_TEXT[s.status]})"
    if s.sources:
        txt += "   — de " + ", ".join(STEM_BY_ID[x].label for x in s.sources)
    return txt


class ExportStemsDialog(QDialog):
    """Elegir qué pistas guardar. Lo no elegido puede ir a «Otros»."""

    def __init__(self, states: list[TrackState], default_dest: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Exportar pistas")
        self.setMinimumWidth(460)
        self.states = states
        self._dest = default_dest
        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        intro = QLabel("Marca las pistas que quieres guardar como archivos WAV separados.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.boxes: dict[str, QCheckBox] = {}
        for s in states:
            if s.id == "other":
                continue
            cb = QCheckBox(_label(s))
            cb.setChecked(s.status == "ok" and not s.sources)
            cb.toggled.connect(lambda on, sid=s.id: self._toggled(sid, on))
            self.boxes[s.id] = cb
            lay.addWidget(cb)
        self.rest = QCheckBox("Guardar «Otros» con todo lo que no marcaste")
        self.rest.setChecked(True)
        self.rest.setToolTip("Así la suma de los archivos exportados reconstruye la canción completa.")
        lay.addSpacing(6)
        lay.addWidget(self.rest)
        self.warn = QLabel("")
        self.warn.setObjectName("Muted")
        self.warn.setWordWrap(True)
        lay.addWidget(self.warn)

        row = QHBoxLayout()
        self.dest_lbl = QLabel(default_dest)
        self.dest_lbl.setObjectName("Muted")
        self.dest_lbl.setWordWrap(True)
        change = QPushButton("Cambiar carpeta…")
        change.clicked.connect(self._pick)
        row.addWidget(self.dest_lbl, 1)
        row.addWidget(change)
        lay.addSpacing(6)
        lay.addWidget(QLabel("Destino:"))
        lay.addLayout(row)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Exportar")
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.ok = bb.button(QDialogButtonBox.Ok)
        lay.addWidget(bb)
        self.rest.toggled.connect(self._sync)
        self._sync()

    def _toggled(self, sid: str, on: bool):
        """Una pista derivada y sus pistas de origen no pueden ir juntas: al marcar
        una, se desmarcan las que entran en conflicto (y se explica por qué)."""
        if on:
            by_id = {s.id: s for s in self.states}
            me = by_id[sid]
            for other_id, cb in self.boxes.items():
                o = by_id[other_id]
                clash = other_id in me.sources or sid in o.sources
                if clash and cb.isChecked():
                    cb.blockSignals(True)
                    cb.setChecked(False)
                    cb.blockSignals(False)
        self._sync()

    def _sync(self):
        chosen = set(self.chosen())
        by_id = {s.id: s for s in self.states}
        self.warn.setText("Melodía y armonía contienen a sus pistas de origen: al marcar una se "
                          "desmarcan las otras para no duplicar el audio."
                          if any(by_id[c].sources for c in chosen) else "")
        self.ok.setEnabled(bool(chosen) or self.rest.isChecked())

    def _pick(self):
        d = QFileDialog.getExistingDirectory(self, "Carpeta de destino", self._dest)
        if d:
            self._dest = d
            self.dest_lbl.setText(d)

    def chosen(self) -> list[str]:
        return [sid for sid, cb in self.boxes.items() if cb.isChecked()]

    def include_rest(self) -> bool:
        return self.rest.isChecked()

    def dest(self) -> str:
        return self._dest


class MelodyDialog(QDialog):
    def __init__(self, states: list[TrackState], parent=None):
        super().__init__(parent)
        self.setWindowTitle("Melodía y armonía (experimental)")
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        intro = QLabel("Elige las pistas que contienen la melodía y su acompañamiento. Se crearán "
                       "«Melodía» (la línea principal) y «Armonía» (el resto de esas pistas), más un "
                       "MIDI de la melodía.\n\nSi hay voz, la melodía se toma de la voz. En música "
                       "instrumental (por ejemplo, la trompeta en «Otros»), del instrumento que "
                       "más se destaque.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.boxes: dict[str, QCheckBox] = {}
        by_id = {s.id: s for s in states}
        for sid in PITCHED:
            if sid not in by_id:
                continue
            s = by_id[sid]
            cb = QCheckBox(_label(s))
            cb.setChecked(s.status == "ok")
            cb.toggled.connect(self._sync)
            self.boxes[sid] = cb
            lay.addWidget(cb)
        note = QLabel("Batería y bajo no se usan: no llevan la melodía.")
        note.setObjectName("Muted")
        lay.addWidget(note)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("Calcular")
        bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        self.ok = bb.button(QDialogButtonBox.Ok)
        lay.addWidget(bb)
        self._sync()

    def _sync(self):
        self.ok.setEnabled(bool(self.sources()))

    def sources(self) -> list[str]:
        return [sid for sid, cb in self.boxes.items() if cb.isChecked()]
