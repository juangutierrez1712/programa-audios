import os
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("SEPARA_DATA_DIR", str(tmp_path / "appdata"))


@pytest.fixture(scope="session")
def song(tmp_path_factory):
    """Canción sintética de 8 s con sus pistas reales. Ruta con Unicode y espacios."""
    import make_test_audio as m

    d = tmp_path_factory.mktemp("audio") / "Carpeta con ñ y acentós" / "Canción de prueba – Ü"
    d.mkdir(parents=True)
    stems, mix = m.make_song(8.0)
    path = d / "Mi canción (demo).wav"
    sf.write(path, mix, m.SR, subtype="FLOAT")
    return {"path": str(path), "stems": stems, "mix": mix.astype(np.float32), "sr": m.SR}


class OracleBackend:
    """Devuelve las pistas reales (como un separador perfecto) en el orden de
    htdemucs_6s. Solo para pruebas: nunca aparece en la interfaz."""
    name = "oracle (pruebas)"
    samplerate = 44100
    sources = ["drums", "bass", "other", "vocals", "guitar", "piano"]

    def __init__(self, stems):
        self.stems = stems

    def separate(self, wav, progress):
        n = wav.shape[0]
        out = {}
        for s in self.sources:
            out[s] = self.stems[s][:n].astype(np.float32) if s in self.stems else np.zeros((n, 2), np.float32)
        progress(1.0)
        return out


@pytest.fixture
def oracle(song):
    return lambda device: OracleBackend(song["stems"])
