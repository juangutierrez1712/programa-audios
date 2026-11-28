import json
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from separa import audio_io
from separa.engine.separator import Cancelled, Request, classify, run, run_melody

BASE = ["vocals", "drums", "bass", "guitar", "piano", "other"]


def _load(res):
    return {t.id: sf.read(t.path, dtype="float32", always_2d=True) for t in res.tracks}


def test_classify():
    assert classify(-12, -10) == "ok"
    assert classify(-45, -10) == "weak"
    assert classify(-70, -10) == "empty"


def test_separates_all_six_and_reconstructs(song, oracle, tmp_path):
    res = run(Request(song["path"], str(tmp_path)), backend_factory=oracle)
    assert [t.id for t in res.tracks] == BASE
    data = _load(res)
    for x, sr in data.values():
        assert sr == song["sr"] and x.shape == song["mix"].shape
    total = sum(x for x, _ in data.values())
    assert np.max(np.abs(total - song["mix"])) < 1e-5
    # Con separador perfecto, cada pista es exactamente su instrumento.
    assert np.max(np.abs(data["bass"][0] - song["stems"]["bass"])) < 1e-6


def test_absent_instrument_is_flagged_not_hidden(song, oracle, tmp_path):
    """La canción sintética no tiene nada en «other»: se guarda igual y se marca."""
    res = run(Request(song["path"], str(tmp_path)), backend_factory=oracle)
    st = {t.id: t.status for t in res.tracks}
    assert st["other"] == "empty" and st["bass"] == "ok"
    assert any("Otros" in n for n in res.notes)


def test_weak_stem_flagged(song, tmp_path):
    from tests.conftest import OracleBackend

    stems = dict(song["stems"])
    stems["guitar"] = song["stems"]["guitar"] * 0.1   # sangrado leve (≈ -50 dBFS)
    stems["other"] = song["stems"]["guitar"] * 0.9
    res = run(Request(song["path"], str(tmp_path)), backend_factory=lambda d: OracleBackend(stems))
    st = {t.id: t.status for t in res.tracks}
    assert st["guitar"] == "weak"
    total = sum(x for x, _ in _load(res).values())
    assert np.max(np.abs(total - song["mix"])) < 1e-5


def test_report_and_folder(song, oracle, tmp_path):
    res = run(Request(song["path"], str(tmp_path)), backend_factory=oracle)
    rep = json.loads((Path(res.folder) / "informe_separacion.json").read_text(encoding="utf-8"))
    assert [t["id"] for t in rep["tracks"]] == BASE and "status" in rep["tracks"][0]
    assert Path(res.folder).name == "Mi canción (demo)"
    assert not list(Path(res.folder).glob("*.tmp*"))


def test_mono_and_other_samplerate(song, oracle, tmp_path):
    mono = song["mix"].mean(axis=1)
    p = tmp_path / "mono 48k.wav"
    y = audio_io.resample(mono[:, None], 44100, 48000)
    sf.write(p, y, 48000)
    res = run(Request(str(p), str(tmp_path / "out")), backend_factory=oracle)
    for t in res.tracks:
        info = sf.info(t.path)
        assert info.samplerate == 48000 and info.channels == 1 and info.frames == len(y)


def test_cancel(song, oracle, tmp_path):
    calls = {"n": 0}

    def cancelled():
        calls["n"] += 1
        return calls["n"] > 2

    with pytest.raises(Cancelled):
        run(Request(song["path"], str(tmp_path)), backend_factory=oracle, cancelled=cancelled)


def test_mp3_input(tmp_path, oracle, song):
    p = tmp_path / "entrada.mp3"
    sf.write(p, song["mix"], 44100, format="MP3")
    res = run(Request(str(p), str(tmp_path / "o")), backend_factory=oracle)
    assert len(res.tracks) == 6


# ----------------------------------------------------------------- melodía (paso aparte)

@pytest.fixture
def separated(song, oracle, tmp_path):
    return run(Request(song["path"], str(tmp_path)), backend_factory=oracle)


def test_melody_from_chosen_sources(separated, song):
    res = run_melody(separated.folder, ["vocals", "guitar", "piano"])
    ids = [t.id for t in res.tracks]
    assert ids == ["melody", "harmony"]
    assert all(t.sources == ["vocals", "guitar", "piano"] for t in res.tracks)
    mel, harm = (sf.read(t.path, dtype="float32", always_2d=True)[0] for t in res.tracks)
    src = song["stems"]["vocals"] + song["stems"]["guitar"] + song["stems"]["piano"]
    assert np.max(np.abs(mel + harm - src)) < 1e-4
    assert (Path(separated.folder) / "Melodia.mid").read_bytes()[:4] == b"MThd"
    voice = song["stems"]["vocals"][:, 0]

    def corr(a, b):
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))

    assert corr(mel[:, 0], voice) > corr(harm[:, 0], voice)


def test_melody_instrumental(separated):
    res = run_melody(separated.folder, ["guitar", "piano"])
    assert any("instrumento predominante" in n for n in res.notes)


def test_melody_requires_sources(separated):
    with pytest.raises(ValueError):
        run_melody(separated.folder, ["drums"][:0])


def test_melody_midi_follows_true_melody(song):
    from separa.engine import melody

    pool = song["stems"]["vocals"] + song["stems"]["guitar"] + song["stems"]["piano"]
    _, _, notes = melody.extract(pool, 44100, lead=song["stems"]["vocals"])
    true = {69, 72, 74, 67, 65, 64}
    dur_ok = sum(e - s for s, e, p in notes if p in true)
    dur_all = sum(e - s for s, e, p in notes)
    assert dur_all > 3.0 and dur_ok / dur_all > 0.85


def test_instrumental_fallback_runs(song):
    from separa.engine import melody

    pool = song["stems"]["guitar"] + song["stems"]["piano"]
    mel, harm, notes = melody.extract(pool, 44100)
    assert np.max(np.abs(mel + harm - pool)) < 1e-5 and len(notes) > 0
