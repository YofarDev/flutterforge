import json

import filmcfg
import macos
from make_take import film_dir

HARNESS = ["flutter", "test", "integration_test/capture_test.dart", "-d", "macos",
           "--dart-define=RUN={run}", "--dart-define=WIN_POS={{x},{y}}",
           "--dart-define=WIN_SIZE={{w},{wh}}", "--dart-define=KOKORO_SRC=/a b/c",
           "--dart-define=SHOW_OUT={out}"]


def cfg_for(tmp_path, cap_dir=None):
    film = film_dir(tmp_path, content=(576, 1024), record=(1920, 1080),
                    extra={"capture": {"backend": "macos", "screenDevice": "2:none", "displayX": 1920,
                                       "displayWidth": 1920, "harness": HARNESS}})
    return filmcfg.load(film, cap=cap_dir)


def test_capture_args_quote_spaces(tmp_path):
    cfg = cfg_for(tmp_path, cap_dir=tmp_path / "my caps")
    argv = macos.build_argv(cfg, "scene_beach", run="scene", extra=["--dart-define=SCENE=beach"])
    assert "--dart-define=KOKORO_SRC=/a b/c" in argv
    assert f"--dart-define=SHOW_OUT={tmp_path / 'my caps' / 'scene_beach'}" in argv
    assert argv[-1] == "--dart-define=SCENE=beach"


def test_capture_args_placeholders(tmp_path):
    argv = macos.build_argv(cfg_for(tmp_path), "t", run="film_hello", extra=[])
    assert "--dart-define=RUN=film_hello" in argv
    # centred on the second display, under the menu bar; window = content + title bar
    assert "--dart-define=WIN_POS={2592,25}" in argv
    assert "--dart-define=WIN_SIZE={576,1052}" in argv


def test_capture_run_defaults_to_tag(tmp_path):
    argv = macos.build_argv(cfg_for(tmp_path), "film_hello", run=None, extra=[])
    assert "--dart-define=RUN=film_hello" in argv


def test_recorder_args(tmp_path):
    cfg = cfg_for(tmp_path)
    rec = macos.recorder_argv(cfg, tmp_path / "t.mov")
    assert rec[rec.index("-i") + 1] == "2:none"
    assert "-framerate" in rec and rec[rec.index("-framerate") + 1] == "60"
