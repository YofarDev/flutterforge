import check_take
import filmcfg
from make_take import film_dir, make_take

RECT = (260, 80, 120, 200)


def cfg_with(tmp_path, **kw):
    cfg = filmcfg.load(film_dir(tmp_path, origin=RECT[:2]))
    make_take(cfg.cap, "t", offset_ms=800, rect=RECT, **kw)
    return cfg


def test_take_ok(tmp_path):
    assert check_take.check(cfg_with(tmp_path), "t") == []


def test_take_short_recording(tmp_path):
    errs = check_take.check(cfg_with(tmp_path, record_s=2.5), "t")
    assert any("recording ends before run" in e for e in errs)


def test_take_no_recording(tmp_path):
    cfg = cfg_with(tmp_path)
    (cfg.cap / "t.mov").unlink()
    assert any("no recording" in e for e in check_take.check(cfg, "t"))


def test_take_blank(tmp_path):
    errs = check_take.check(cfg_with(tmp_path, blank_from_s=2.0), "t")
    assert any("blank frames" in e for e in errs)


def test_take_count_mismatch(tmp_path):
    errs = check_take.check(cfg_with(tmp_path, starts=3, sentences=2), "t")
    assert any("3 start events for 2 sentences" in e for e in errs)


def test_take_missing_fx(tmp_path):
    errs = check_take.check(cfg_with(tmp_path, voice_effect="robocop", write_fx=False), "t")
    assert any("_fx.wav" in e for e in errs)


def test_take_fx_present(tmp_path):
    assert check_take.check(cfg_with(tmp_path, voice_effect="robocop"), "t") == []


def test_take_ffmpeg_error(tmp_path):
    errs = check_take.check(cfg_with(tmp_path, ffmpeg_log="[avfoundation] Error opening input"), "t")
    assert any("ffmpeg log" in e for e in errs)


def test_take_frozen(tmp_path):
    errs = check_take.check(cfg_with(tmp_path, freeze_from_s=1.5), "t")
    assert any("frozen" in e for e in errs)


def test_take_ignores_stale_sync(tmp_path):
    import json
    import os
    cfg = cfg_with(tmp_path)
    cfg.clips.mkdir(parents=True)
    stale = cfg.clips / "t.json"
    stale.write_text(json.dumps({"offset": 0.0, "rect": [0, 0, 120, 200]}))
    os.utime(stale, (1, 1))  # older than the (re-shot) recording
    assert check_take.check(cfg, "t") == []


def test_take_finds_moved_window(tmp_path):
    cfg = filmcfg.load(film_dir(tmp_path, origin=RECT[:2]))
    make_take(cfg.cap, "t", offset_ms=800, rect=(40, 140, 120, 200))
    assert check_take.check(cfg, "t") == []


def test_take_dark_app_is_not_blank(tmp_path):
    assert check_take.check(cfg_with(tmp_path, dark=True), "t") == []


def test_take_mp4_recording(tmp_path):
    assert check_take.check(cfg_with(tmp_path, ext="mp4"), "t") == []


def test_take_record_size_mismatch(tmp_path):
    import json
    cfg = cfg_with(tmp_path)
    raw = json.loads((cfg.film_dir / "film.json").read_text())
    raw["recordSize"] = [1280, 720]
    (cfg.film_dir / "film.json").write_text(json.dumps(raw))
    errs = check_take.check(filmcfg.load(cfg.film_dir), "t")
    assert any("recordSize" in e for e in errs)
