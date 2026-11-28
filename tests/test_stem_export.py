import numpy as np
import pytest
import soundfile as sf

from separa.mixer import TrackState
from separa.stem_export import conflicts, export_stems

IDS = ["vocals", "drums", "bass", "guitar", "piano", "other"]


def setup(n=2000):
    rng = np.random.default_rng(0)
    data = [rng.standard_normal((n, 2)).astype(np.float32) * 0.1 for _ in IDS]
    states = [TrackState(i, i, "") for i in IDS]
    mix = sum(data)
    return states, data, mix


def read(p):
    return sf.read(p, dtype="float32", always_2d=True)[0]


def test_chosen_plus_rest_reconstructs(tmp_path):
    states, data, mix = setup()
    r = export_stems(states, data, ["piano", "bass"], str(tmp_path / "e"), 44100, include_rest=True)
    names = sorted(p.split("/")[-1].split("\\")[-1] for p in r["files"])
    assert names == ["Bajo.wav", "Otros.wav", "Piano.wav"]
    total = sum(read(p) for p in r["files"])
    assert np.max(np.abs(total - mix)) < 1e-5
    # «Otros» = voces + batería + guitarra + otros del modelo
    expected = data[0] + data[1] + data[3] + data[5]
    assert np.max(np.abs(read(tmp_path / "e" / "Otros.wav") - expected)) < 1e-5


def test_without_rest(tmp_path):
    states, data, _ = setup()
    r = export_stems(states, data, ["drums"], str(tmp_path / "e"), 44100, include_rest=False)
    assert len(r["files"]) == 1


def test_derived_conflicts_with_sources(tmp_path):
    states, data, mix = setup()
    mel = data[0] * 0.5
    harm = data[0] + data[3] - mel
    states += [TrackState("melody", "m", "", sources=["vocals", "guitar"]),
               TrackState("harmony", "h", "", sources=["vocals", "guitar"])]
    data += [mel, harm]
    assert conflicts(states, ["melody", "guitar"]) == [("melody", "guitar")]
    with pytest.raises(ValueError):
        export_stems(states, data, ["melody", "guitar"], str(tmp_path / "x"), 44100)
    # Melodía + resto: sigue reconstruyendo (las derivadas no cuentan dos veces en el total).
    r = export_stems(states, data, ["melody", "drums"], str(tmp_path / "ok"), 44100)
    total = sum(read(p) for p in r["files"])
    assert np.max(np.abs(total - mix)) < 1e-5


def test_nothing_to_export(tmp_path):
    states, data, _ = setup()
    with pytest.raises(ValueError):
        export_stems(states, data, [], str(tmp_path), 44100, include_rest=False)
