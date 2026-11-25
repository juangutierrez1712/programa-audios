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
