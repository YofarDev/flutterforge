import json

import numpy as np
import pyloudnorm as pyln
import soundfile as sf

import filmcfg
import mixfilm
from make_take import film_dir

SR = 48000


def setup(tmp_path, voice=True):
    film = film_dir(tmp_path)
    cfg = filmcfg.load(film)
    cfg.clips.mkdir(parents=True)
    (film / "music").mkdir()
    secs = 12.0
    t = np.arange(int((secs + 1) * SR)) / SR
    score = 0.2 * np.sin(2 * np.pi * 330 * t)
    sf.write(film / "music" / "score.wav", np.stack([score, score], 1), SR)
    v = np.zeros((int(10 * SR), 2), dtype=np.float32)
    if voice:
        tt = np.arange(int(3 * SR)) / SR
        sig = 0.3 * np.sin(2 * np.pi * 180 * tt) * (1 + 0.5 * np.sin(2 * np.pi * 3 * tt))
        v[int(2 * SR):int(5 * SR)] = sig[:, None]
    sf.write(cfg.clips / "t_voice.wav", v, SR)
    edl = {"sections": [{"id": "a", "bars": 2, "from": 0, "dur": 300},
                        {"id": "b", "bars": 2, "from": 300, "dur": 420}],
           "regions": [{"tag": "t", "at": 60, "atMs": 0, "frames": 540, "voice": 1.0 if voice else 0, "foley": 0}],
           "hits": [{"at": 300, "kind": "whoosh", "gain": 0.8}]}
    cfg.work.mkdir(parents=True, exist_ok=True)
    (cfg.work / "edl.json").write_text(json.dumps(edl))
    return cfg


def test_mixfilm_loudness(tmp_path):
    out = mixfilm.main(setup(tmp_path))
    a, sr = sf.read(out)
    assert abs(pyln.Meter(sr).integrated_loudness(a) - (-14.0)) < 0.5
    assert abs(len(a) / sr - 12.0) < 0.05


def music_rms(path, t0, t1):
    a, sr = sf.read(path)
    seg = a[int(t0 * sr):int(t1 * sr), 0]
    spec = np.abs(np.fft.rfft(seg))
    f = np.fft.rfftfreq(len(seg), 1 / sr)
    return spec[(f > 320) & (f < 340)].max()


def test_mixfilm_ducks_under_voice(tmp_path):
    out = mixfilm.main(setup(tmp_path))
    # voice region: film 1 s (frame 60) + run 2..5 s → film 3..6 s
    inside = music_rms(out, 3.5, 5.5)
    outside = music_rms(out, 8.0, 10.0)
    assert 20 * np.log10(inside / outside) < -6


def test_mixfilm_section_db(tmp_path):
    cfg = setup(tmp_path, voice=False)
    flat = music_rms(mixfilm.main(cfg), 1.0, 4.0) / music_rms(cfg.work / "soundtrack.wav", 7.0, 11.0)
    raw = json.loads((cfg.film_dir / "film.json").read_text())
    raw["sectionDb"] = {"a": -6}
    (cfg.film_dir / "film.json").write_text(json.dumps(raw))
    cfg2 = filmcfg.load(cfg.film_dir)
    quiet = music_rms(mixfilm.main(cfg2), 1.0, 4.0) / music_rms(cfg2.work / "soundtrack.wav", 7.0, 11.0)
    assert 20 * np.log10(quiet / flat) < -4


def test_required_stem_cannot_be_masked_by_music(tmp_path):
    import pytest
    cfg = setup(tmp_path)
    stem = cfg.clips / "t_voice.wav"
    stem.unlink()
    with pytest.raises(SystemExit, match="missing voice"):
        mixfilm.main(cfg)
    sf.write(stem, np.zeros(SR * 10), SR)
    with pytest.raises(SystemExit, match="silent voice"):
        mixfilm.main(cfg)
