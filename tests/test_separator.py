import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from separa import audio_io
from separa.engine.separator import Cancelled, Request, plan_outputs, run


def _load(res):
    return {t.id: sf.read(t.path, dtype="float32", always_2d=True) for t in res.tracks}


def test_plan_outputs():
    assert plan_outputs(["bass"]) == ["bass", "other"]
    assert plan_outputs(["vocals", "melody_harmony"]) == ["vocals", "melody", "harmony", "other"]


def test_only_bass_gives_bass_and_other_that_reconstruct(song, oracle, tmp_path):
    res = run(Request(song["path"], str(tmp_path), ["bass"]), backend_factory=oracle)
    ids = [t.id for t in res.tracks]
    assert ids == ["bass", "other"]
    data = _load(res)
    for x, sr in data.values():
        assert sr == song["sr"] and x.shape == song["mix"].shape  # misma duración y canales
    recon = data["bass"][0] + data["other"][0]
    assert np.max(np.abs(recon - song["mix"])) < 1e-5
    # «Otros» no contiene bajo: con separador perfecto es exactamente el resto.
    rest = song["mix"] - song["stems"]["bass"]
    assert np.max(np.abs(data["other"][0] - rest)) < 1e-5


def test_all_selected_skips_silent_other(song, oracle, tmp_path):
    res = run(Request(song["path"], str(tmp_path), ["vocals", "drums", "bass", "guitar", "piano"]),
              backend_factory=oracle)
    ids = [t.id for t in res.tracks]
    assert "other" not in ids, "«Otros» vacío no debe exportarse"
    assert any("silencio" in n for n in res.notes)
    total = sum(x for x, _ in _load(res).values())
    assert np.max(np.abs(total - song["mix"])) < 1e-4


def test_no_silent_files_and_report(song, oracle, tmp_path):
    res = run(Request(song["path"], str(tmp_path), ["drums", "guitar"]), backend_factory=oracle)
    for t in res.tracks:
        assert t.rms_db > -60
    rep = json.loads((Path(res.folder) / "informe_separacion.json").read_text(encoding="utf-8"))
    assert [t["id"] for t in rep["tracks"]] == ["drums", "guitar", "other"]
    # Carpeta con el nombre de la canción dentro de la carpeta elegida (rutas Unicode).
    assert Path(res.folder).name == "Mi canción (demo)"
    assert not list(Path(res.folder).glob("*.tmp*")), "no deben quedar temporales"


def test_melody_harmony_sum_and_midi(song, oracle, tmp_path):
    res = run(Request(song["path"], str(tmp_path), ["drums", "bass", "melody_harmony"]),
              backend_factory=oracle)
    ids = [t.id for t in res.tracks]
    assert ids[:4] == ["drums", "bass", "melody", "harmony"]
    data = _load(res)
    total = sum(x for x, _ in data.values())
    assert np.max(np.abs(total - song["mix"])) < 1e-4
    assert (Path(res.folder) / "Melodia.mid").read_bytes()[:4] == b"MThd"
    # La melodía debe parecerse más a la voz (la línea melódica de la canción) que la armonía.
    voice = song["stems"]["vocals"][:, 0]

    def corr(a, b):
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))

    assert corr(data["melody"][0][:, 0], voice) > corr(data["harmony"][0][:, 0], voice)


def test_mono_and_other_samplerate(song, oracle, tmp_path):
    mono = song["mix"].mean(axis=1)
    p = tmp_path / "mono 48k.wav"
    y = audio_io.resample(mono[:, None], 44100, 48000)
    sf.write(p, y, 48000)
    res = run(Request(str(p), str(tmp_path / "out"), ["drums"]), backend_factory=oracle)
    for t in res.tracks:
        info = sf.info(t.path)
        assert info.samplerate == 48000 and info.channels == 1 and info.frames == len(y)


def test_cancel(song, oracle, tmp_path):
    calls = {"n": 0}

    def cancelled():
        calls["n"] += 1
        return calls["n"] > 2

    with pytest.raises(Cancelled):
        run(Request(song["path"], str(tmp_path), ["bass"]), backend_factory=oracle, cancelled=cancelled)


def test_mp3_input(tmp_path, oracle, song):
    p = tmp_path / "entrada.mp3"
    sf.write(p, song["mix"], 44100, format="MP3")
    res = run(Request(str(p), str(tmp_path / "o"), ["vocals"]), backend_factory=oracle)
    assert [t.id for t in res.tracks] == ["vocals", "other"]


def test_melody_midi_follows_true_melody(song):
    """Las notas MIDI deben coincidir con la melodía real de la canción sintética."""
    from separa.engine import melody

    pool = song["stems"]["vocals"] + song["stems"]["guitar"] + song["stems"]["piano"]
    _, _, notes = melody.extract(pool, 44100, lead=song["stems"]["vocals"])
    true = {69, 72, 74, 67, 65, 64}  # alturas de la melodía usada en make_test_audio
    dur_ok = sum(e - s for s, e, p in notes if p in true)
    dur_all = sum(e - s for s, e, p in notes)
    assert dur_all > 3.0 and dur_ok / dur_all > 0.85


def test_instrumental_fallback_runs(song):
    from separa.engine import melody

    pool = song["stems"]["guitar"] + song["stems"]["piano"]
    mel, harm, notes = melody.extract(pool, 44100)
    assert np.max(np.abs(mel + harm - pool)) < 1e-5 and len(notes) > 0


def test_melody_with_everything_selected_does_not_invent_tracks(song, oracle, tmp_path):
    res = run(Request(song["path"], str(tmp_path),
                      ["vocals", "drums", "bass", "guitar", "piano", "melody_harmony"]), backend_factory=oracle)
    ids = [t.id for t in res.tracks]
    assert "melody" not in ids and "harmony" not in ids
    assert not (Path(res.folder) / "Melodia.mid").exists()
    assert any("No queda material melódico" in n for n in res.notes)


def test_silent_selected_stem_goes_to_other(song, tmp_path):
    """Si el modelo deja una pista seleccionada casi vacía (p. ej. guitarra que
    no reconoce), no se exporta y su residuo va a «Otros»: la suma sigue exacta."""
    from tests.conftest import OracleBackend

    stems = dict(song["stems"])
    stems["guitar"] = song["stems"]["guitar"] * 1e-4  # casi silencio
    stems["other"] = song["stems"]["guitar"] * (1 - 1e-4)
    res = run(Request(song["path"], str(tmp_path), ["guitar", "bass"]),
              backend_factory=lambda d: OracleBackend(stems))
    assert [t.id for t in res.tracks] == ["bass", "other"]
    assert any("Guitarra" in n for n in res.notes)
    total = sum(x for x, _ in _load(res).values())
    assert np.max(np.abs(total - song["mix"])) < 1e-5
