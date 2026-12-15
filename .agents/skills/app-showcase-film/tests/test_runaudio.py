import numpy as np
import soundfile as sf

import filmcfg
import runaudio
from make_take import film_dir, make_take


def cfg_for(tmp_path):
    return filmcfg.load(film_dir(tmp_path))


def dominant_hz(path, at_s, sr=48000):
    a, _ = sf.read(path)
    seg = a[int(at_s * sr):int((at_s + 0.2) * sr), 0]
    spec = np.abs(np.fft.rfft(seg))
    return np.fft.rfftfreq(len(seg), 1 / sr)[int(np.argmax(spec))]


def test_runaudio_uses_fx(tmp_path):
    cfg = cfg_for(tmp_path)
    make_take(cfg.cap, "t", offset_ms=500, rect=(260, 80, 120, 200), voice_effect="robocop")
    runaudio.main(cfg, "t")
    assert abs(dominant_hz(cfg.clips / "t_voice.wav", 0.85) - 880) < 20


def test_runaudio_dry_without_fx(tmp_path):
    cfg = cfg_for(tmp_path)
    make_take(cfg.cap, "t", offset_ms=500, rect=(260, 80, 120, 200))
    runaudio.main(cfg, "t")
    assert abs(dominant_hz(cfg.clips / "t_voice.wav", 0.85) - 220) < 20


def test_runaudio_count_mismatch(tmp_path, capsys):
    cfg = cfg_for(tmp_path)
    make_take(cfg.cap, "t", offset_ms=500, rect=(260, 80, 120, 200), starts=3, sentences=2)
    placed = runaudio.main(cfg, "t")
    assert len(placed) == 2
    assert "warning" in capsys.readouterr().out


def test_runaudio_finds_moved_audio(tmp_path):
    cfg = cfg_for(tmp_path)
    make_take(cfg.cap, "t", offset_ms=500, rect=(260, 80, 120, 200), audio_dir_moved=True)
    placed = runaudio.main(cfg, "t")
    assert len(placed) == 2
