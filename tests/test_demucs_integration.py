"""Integración con la arquitectura real de Demucs (HTDemucs, 6 fuentes) usando
pesos aleatorios: comprueba formas, segmentación de canciones largas,
progreso, alineación y vuelta al formato de entrada. La CALIDAD con los pesos
reales se verifica en Windows con scripts/evaluate.py."""
import numpy as np
import pytest
import soundfile as sf

torch = pytest.importorskip("torch")
pytest.importorskip("demucs")


@pytest.fixture(scope="module")
def tiny_model():
    from demucs.htdemucs import HTDemucs

    torch.manual_seed(0)
    # Configuración por defecto de HTDemucs (la de htdemucs_6s) con segmentos de 4 s.
    m = HTDemucs(sources=["drums", "bass", "other", "vocals", "guitar", "piano"], segment=4.0)
    m.eval()
    return m


def test_backend_shapes_and_progress(tiny_model):
    from separa.engine.separator import DemucsBackend

    be = DemucsBackend(device="cpu", model=tiny_model)
    assert be.sources == ["drums", "bass", "other", "vocals", "guitar", "piano"]
    wav = (np.random.default_rng(0).standard_normal((44100 * 9, 2)) * 0.1).astype(np.float32)
    seen = []
    out = be.separate(wav, seen.append)
    assert set(out) == set(be.sources)
    for y in out.values():
        assert y.shape == wav.shape and np.isfinite(y).all()
    assert seen and seen[-1] == pytest.approx(1.0) and len(seen) >= 3  # segmentos de 4 s


def test_full_pipeline_with_demucs_architecture(tiny_model, song, tmp_path):
    from separa.engine.separator import DemucsBackend, Request, run

    res = run(Request(song["path"], str(tmp_path)),
              backend_factory=lambda d: DemucsBackend(device="cpu", model=tiny_model))
    ids = [t.id for t in res.tracks]
    assert ids == ["vocals", "drums", "bass", "guitar", "piano", "other"]
    total = sum(sf.read(t.path, dtype="float32")[0] for t in res.tracks)
    assert np.max(np.abs(total - song["mix"])) < 1e-4  # las seis suman la mezcla
