import json

import filmcfg
import sync
from make_take import film_dir, make_take

PARKED = (260, 80)  # where film.json says the content is parked


def setup(tmp_path, rect, tag="t"):
    film = film_dir(tmp_path, origin=PARKED)
    cfg = filmcfg.load(film)
    make_take(cfg.cap, tag, offset_ms=1300, rect=rect)
    return cfg


def test_sync_parked_window(tmp_path):
    cfg = setup(tmp_path, (PARKED[0], PARKED[1], 120, 200))
    res = sync.main(cfg, "t")
    assert abs(res["offset"] - 1.3) <= 0.017
    assert res["rect"][:2] == list(PARKED)
    assert (cfg.clips / "t.mp4").exists()


def test_sync_finds_moved_window(tmp_path):
    cfg = setup(tmp_path, (40, 140, 120, 200))
    res = sync.main(cfg, "t")
    assert res["rect"][:2] == [40, 140]
    assert abs(res["offset"] - 1.3) <= 0.017


def test_sync_json_is_plain(tmp_path):
    cfg = setup(tmp_path, (PARKED[0], PARKED[1], 120, 200))
    sync.main(cfg, "t")
    data = json.loads((cfg.clips / "t.json").read_text())
    assert isinstance(data["rect"][0], int)
    assert isinstance(data["offset"], float)


def test_sync_duration_clamped_to_short_recording(tmp_path, capsys):
    film = film_dir(tmp_path, origin=PARKED)
    cfg = filmcfg.load(film)
    make_take(cfg.cap, "t", offset_ms=800, rect=(PARKED[0], PARKED[1], 120, 200), run_s=4.0, record_s=3.6)
    res = sync.main(cfg, "t")
    import subprocess
    real = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                 "default=nw=1:nk=1", str(cfg.clips / "t.mp4")], capture_output=True,
                                text=True).stdout)
    assert res["duration"] <= real + 0.02
    assert "shorter than the run" in capsys.readouterr().out


def test_sync_reads_mp4_recording(tmp_path):
    film = film_dir(tmp_path, origin=PARKED)
    cfg = filmcfg.load(film)
    make_take(cfg.cap, "t", offset_ms=800, rect=(PARKED[0], PARKED[1], 120, 200), ext="mp4")
    assert abs(sync.main(cfg, "t")["offset"] - 0.8) <= 0.017


def test_sync_no_warning_when_recording_covers_the_run(tmp_path, capsys):
    # the recording ends 0.5 s after the run: inside the 1 s pad, not short
    cfg = setup(tmp_path, (PARKED[0], PARKED[1], 120, 200))
    sync.main(cfg, "t")
    assert "shorter than the run" not in capsys.readouterr().out
