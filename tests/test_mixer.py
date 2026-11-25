import numpy as np
import soundfile as sf

from separa import project
from separa.mixer import MixEngine, TrackState, effective_gains, export_mix, render_offline


def tracks(n=44100):
    t = np.arange(n) / 44100
    a = np.stack([np.sin(2 * np.pi * 220 * t)] * 2, 1).astype(np.float32) * 0.3
    b = np.stack([np.sin(2 * np.pi * 330 * t)] * 2, 1).astype(np.float32) * 0.3
    return [a, b]


def play_all(eng, block=512):
    out = []
    while eng.playing:
        out.append(eng.render(block))
    return np.concatenate(out)[: eng.length]


def test_gains_mute_solo():
    s = [TrackState("a", "A", ""), TrackState("b", "B", ""), TrackState("c", "C", "")]
    assert list(effective_gains(s)) == [1, 1, 1]
    s[1].solo = True
    assert list(effective_gains(s)) == [0, 1, 0]
    s[2].solo = True
    s[2].mute = True  # solo + mute → no suena
    assert list(effective_gains(s)) == [0, 1, 0]
    s[1].volume = 0.5
    assert list(effective_gains(s)) == [0, 0.5, 0]


def test_playback_is_sample_accurate_and_matches_export():
    data = tracks()
    eng = MixEngine(data, 44100)
    g = np.array([1.0, 0.5], np.float32)
    eng.set_gains(g)
    eng.current = g.copy()
    eng.playing = True
    out = play_all(eng)
    assert np.max(np.abs(out - render_offline(data, g))) < 1e-6
    assert eng.finished and not eng.playing


def test_mute_during_playback_does_not_stop_or_rewind():
    eng = MixEngine(tracks(), 44100)
    eng.playing = True
    eng.render(4096)
    pos = eng.position()
    eng.set_gains(np.array([0.0, 1.0], np.float32))
    blk = eng.render(512)
    assert eng.playing and eng.position() == pos + 512
    # Rampa: empieza con la ganancia anterior y termina cerca de la nueva (sin salto).
    assert np.abs(np.diff(blk[:, 0])).max() < 0.05


def test_seek_crossfade_no_click():
    data = tracks()
    eng = MixEngine(data, 44100)
    eng.playing = True
    eng.render(1000)
    eng.seek(30000)
    blk = eng.render(1024)
    assert eng.position() == 30000 + 1024
    assert np.abs(np.diff(blk[:, 0])).max() < 0.05  # sin discontinuidad audible
    # Tras el crossfade, la señal es exactamente la de la nueva posición.
    expected = render_offline([d[30512:31024] for d in data], np.ones(2, np.float32))
    assert np.max(np.abs(blk[512:] - expected)) < 1e-6


def test_pause_resume_keeps_position():
    eng = MixEngine(tracks(), 44100)
    eng.playing = True
    eng.render(2048)
    eng.playing = False
    assert np.all(eng.render(512) == 0)
    assert eng.position() == 2048
    eng.playing = True
    eng.render(512)
    assert eng.position() == 2560


def test_export_clip_handling(tmp_path):
    data = [np.full((1000, 2), 0.8, np.float32)] * 2
    g = np.ones(2, np.float32)
    r = export_mix(str(tmp_path / "m.wav"), data, g, 44100, on_clip="ask")
    assert r["needs_decision"] and not (tmp_path / "m.wav").exists()
    r = export_mix(str(tmp_path / "m.wav"), data, g, 44100, on_clip="reduce")
    x, _ = sf.read(tmp_path / "m.wav")
    assert x.max() < 1.0 and r["gain_applied_db"] < 0
    r = export_mix(str(tmp_path / "f.wav"), data, g, 44100, on_clip="float")
    assert sf.info(tmp_path / "f.wav").subtype == "FLOAT"
    assert np.allclose(sf.read(tmp_path / "f.wav")[0], 1.6, atol=1e-6)


def test_project_roundtrip_relative_paths(tmp_path):
    d = tmp_path / "Canción ñ"
    d.mkdir()
    for n in ("Bajo", "Otros"):
        sf.write(d / f"{n}.wav", np.zeros((10, 2)), 44100)
    states = [TrackState("bass", "Bajo", str(d / "Bajo.wav"), volume=0.7, mute=True),
              TrackState("other", "Otros", str(d / "Otros.wav"), solo=True)]
    project.save(d / "p.separa", "x.wav", 44100, states)
    moved = tmp_path / "movida"
    d.rename(moved)
    _, loaded = project.load(moved / "p.separa")
    assert loaded[0].path == str(moved / "Bajo.wav") and loaded[0].volume == 0.7 and loaded[0].mute
    assert loaded[1].solo
