"""Prueba de humo de la interfaz (Qt offscreen): arranca la ventana, el motor
como proceso hijo responde al estado, se carga un proyecto y se cierran los
procesos al salir."""
import time

import numpy as np
import pytest
import soundfile as sf

pytest.importorskip("PySide6")


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def wait(qapp, cond, timeout=60):
    t0 = time.time()
    while not cond() and time.time() - t0 < timeout:
        qapp.processEvents()
        time.sleep(0.02)
    return cond()


def test_window_status_and_project(qapp, tmp_path):
    from separa import project
    from separa.mixer import TrackState
    from separa.ui.main_window import MainWindow

    w = MainWindow()
    w.show()
    logs = []
    w.client.log.connect(logs.append)
    ok = wait(qapp, lambda: "Iniciando" not in w.model_lbl.text() and not w.client.running(), timeout=180)
    assert ok, (f"El motor no respondió. Etiqueta: {w.model_lbl.text()!r}; "
                f"proceso vivo: {w.client.running()}; stderr: {''.join(logs)[-2000:]!r}")
    assert not w.model_ok and w.dl_btn.isVisibleTo(w)
    assert not w.go.isEnabled()  # sin canción, carpeta ni modelo

    d = tmp_path / "Proyecto ñ"
    d.mkdir()
    states = []
    for i, n in enumerate(["Bajo", "Otros"]):
        sf.write(d / f"{n}.wav", np.random.default_rng(i).standard_normal((44100, 2)) * 0.1, 44100)
        states.append(TrackState(n.lower(), n, str(d / f"{n}.wav"), volume=0.5))
    project.save(d / "p.separa", "", 44100, states)
    w.load_project(str(d / "p.separa"))
    assert w.engine is not None and w.engine.length == 44100
    assert w.export_btn.isEnabled() and w.track_lay.count() == 4  # aviso oculto + 2 filas + stretch
    assert not w.empty_lbl.isVisibleTo(w)
    np.testing.assert_allclose(w.engine.target, [0.5, 0.5])
    w.seek_frac(0.5)
    assert abs(w.engine.position() - 22049) <= 1
    w.close()
    assert not w.client.running()


def test_new_flow_badges_dialogs_and_melody(qapp, tmp_path):
    from separa.mixer import TrackState
    from separa.stem_export import conflicts
    from separa.ui.dialogs import ExportStemsDialog, MelodyDialog
    from separa.ui.main_window import MainWindow

    w = MainWindow()
    assert not hasattr(w, "checks")  # ya no hay casillas antes de separar
    d = tmp_path / "res"
    d.mkdir()
    ids = [("vocals", "Voces", "ok"), ("drums", "Batería / percusión", "ok"), ("bass", "Bajo", "ok"),
           ("guitar", "Guitarra", "weak"), ("piano", "Piano y teclados", "ok"), ("other", "Otros", "ok")]
    states = []
    for i, (tid, name, st) in enumerate(ids):
        sf.write(d / f"{tid}.wav", np.random.default_rng(i).standard_normal((4410, 2)) * 0.1, 44100)
        states.append(TrackState(tid, name, str(d / f"{tid}.wav"), status=st, rms_db=-20.0))
    w.result_folder = str(d)
    w.load_tracks(states)
    assert w.stems_btn.isEnabled() and w.melody_btn.isEnabled()

    dlg = ExportStemsDialog(w.states, str(d / "Exportadas"))
    assert "other" not in dlg.boxes                      # «Otros» = resto
    assert not dlg.boxes["guitar"].isChecked()           # posiblemente vacía: desmarcada por defecto
    assert dlg.boxes["piano"].isChecked() and dlg.include_rest()

    mdlg = MelodyDialog(w.states)
    assert set(mdlg.sources()) == {"vocals", "piano", "other"}  # guitarra (weak) desmarcada

    for tid in ("melody", "harmony"):
        sf.write(d / f"{tid}.wav", np.zeros((4410, 2)), 44100)
    ev = {"seconds": 1.0, "notes": [], "tracks": [
        {"id": t, "name": t, "path": str(d / f"{t}.wav"), "color": "#fff", "status": "ok",
         "rms_db": -20.0, "experimental": True, "sources": ["vocals", "piano"]} for t in ("melody", "harmony")]}
    w._melody_done(ev)
    by = {s.id: s for s in w.states}
    assert by["vocals"].mute and by["piano"].mute and not by["bass"].mute
    assert len(w.states) == 8 and w.engine.length == 4410

    dlg = ExportStemsDialog(w.states, str(d / "Exportadas"))
    dlg.boxes["piano"].setChecked(False)
    dlg.boxes["vocals"].setChecked(False)
    dlg.boxes["melody"].setChecked(True)
    dlg.boxes["piano"].setChecked(True)
    dlg.boxes["melody"].setChecked(True)
    assert not dlg.boxes["piano"].isChecked()            # al marcar la melodía se desmarca su origen
    dlg.boxes["piano"].setChecked(True)
    assert not dlg.boxes["melody"].isChecked()           # y viceversa
    assert not conflicts(w.states, dlg.chosen())
    w.client.shutdown()
