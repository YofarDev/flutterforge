import json

import filmcfg
import events
from make_take import film_dir, make_take


def test_events_keeps_configured_types(tmp_path):
    film = film_dir(tmp_path, extra={"keepEvents": ["send", "start"]})
    cfg = filmcfg.load(film)
    make_take(cfg.cap, "t", offset_ms=500, rect=(260, 80, 120, 200))
    cfg.clips.mkdir(parents=True)
    (cfg.clips / "t.json").write_text(json.dumps({"duration": 5.0}))
    data = events.main(cfg)
    types = {e["type"] for e in data["t"]["events"]}
    assert {"send", "start", "phase"} <= types
    assert "typing" not in types and "ignored" not in types
    assert data["t"]["duration"] == 5.0
    assert data["t"]["audio"] == ["sentence 0", "sentence 1"]
    assert (film / "video" / "src" / "data" / "events.json").exists()


def test_events_skips_unsynced(tmp_path):
    cfg = filmcfg.load(film_dir(tmp_path))
    make_take(cfg.cap, "t", offset_ms=500, rect=(260, 80, 120, 200))
    assert events.main(cfg) == {}


def test_events_picks_the_same_run_as_sync(tmp_path):
    cfg = filmcfg.load(film_dir(tmp_path))
    make_take(cfg.cap, "t", offset_ms=500, rect=(260, 80, 120, 200), extra_run=True)
    cfg.clips.mkdir(parents=True)
    (cfg.clips / "t.json").write_text(json.dumps({"duration": 5.0}))
    assert events.main(cfg)["t"]["audio"] == ["sentence 0", "sentence 1"]
