import json

import pytest

import filmcfg


def write(tmp_path, data):
    film = tmp_path / "film"
    film.mkdir()
    (film / "film.json").write_text(json.dumps(data))
    return film


def test_load_defaults(tmp_path):
    film = write(tmp_path, {"app": "x", "contentSize": [576, 1024]})
    cfg = filmcfg.load(film)
    assert cfg.fps == 60
    assert cfg.grab_pxr == 0.25
    assert cfg.bpm == 96
    assert cfg.music_style == "storybook"
    assert cfg.work == film / "work"
    assert cfg.cap == film / "work" / "cap"
    assert cfg.clips == film / "work" / "clips"
    assert cfg.content_size == (576, 1024)
    assert cfg.app == "x"


def test_load_overrides_work_and_cap(tmp_path):
    film = write(tmp_path, {"app": "x", "contentSize": [576, 1024]})
    cfg = filmcfg.load(film, work=tmp_path / "w", cap=tmp_path / "c")
    assert cfg.work == tmp_path / "w"
    assert cfg.cap == tmp_path / "c"
    assert cfg.clips == tmp_path / "w" / "clips"


def test_load_rejects_missing_content_size(tmp_path):
    film = write(tmp_path, {"app": "x"})
    with pytest.raises(ValueError, match="contentSize"):
        filmcfg.load(film)


def test_load_accepts_dropin_music(tmp_path):
    film = write(tmp_path, {"app": "x", "contentSize": [1, 1], "musicStyle": "dropin"})
    assert filmcfg.load(film).music_style == "dropin"


@pytest.mark.parametrize("bad", [{"fps": 30}, {"outputSize": [320, 180]}, {"clipAspect": [0, 16]},
                                  {"bpm": 0}, {"app": "../other"}])
def test_bad_delivery_config_rejected(tmp_path, bad):
    with pytest.raises(ValueError):
        filmcfg.load(write(tmp_path, {"app": "x", "contentSize": [300, 500], **bad}))
