import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import android
import build
import filmcfg
import macos
import prepare
import takes
from make_take import film_dir, make_take


def config(tmp_path, backend="android"):
    return filmcfg.load(film_dir(tmp_path, extra={"capture": {
        "backend": backend, "device": "fake", "package": "example.film", "harness": ["fake"]}}))


def test_offline_android_and_failed_pull_leave_original(tmp_path, monkeypatch):
    cfg = config(tmp_path)
    (cfg.cap / "take").mkdir(parents=True)
    files = [cfg.cap / p for p in ("take.mkv", "take.recstart", "take/timeline.json")]
    for path in files:
        path.write_text("original")
    monkeypatch.setattr(android, "adb", lambda *a, **k: SimpleNamespace(stdout="offline", returncode=1, stderr=""))
    with pytest.raises(SystemExit, match="offline"):
        android.capture(cfg, "take", None, [])
    with pytest.raises(SystemExit, match="refusing"):
        android.pull(cfg, "take", None)
    assert all(f.read_text() == "original" for f in files)


def test_macos_preflight_and_recorder_failure(tmp_path, monkeypatch):
    cfg = config(tmp_path, "macos")
    cfg.cap.mkdir(parents=True)
    original = cfg.cap / "t.mov"
    original.write_text("approved")
    monkeypatch.setattr(macos.subprocess, "Popen", lambda *a, **kw: SimpleNamespace(terminate=lambda: None))
    monkeypatch.setattr(macos, "start_recorder", lambda *a: None)
    assert macos.capture(cfg, "t", None, []) == 1
    assert original.read_text() == "approved"
    cfg.raw["capture"]["harness"] = []
    with pytest.raises(ValueError, match="harness"):
        macos.capture(cfg, "t", None, [])
    with pytest.raises(ValueError, match="harness"):
        build.doctor(cfg)


def test_take_manifest_selects_explicit_run_and_preserves_versions(tmp_path):
    cfg = config(tmp_path)
    def good(stage, tag, run, extra):
        for file in ("t.mkv", "t.recstart", "t/wow/other/timeline.json", "t/wow/b/timeline.json",
                     "clips/t.json", "clips/t.mp4"):
            path = stage.cap / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("test")
        return 0
    assert takes.capture(cfg, "t", "other", [], "android", good) == 0
    previous = takes.recording(cfg, "t")
    assert takes.run_dir(cfg, "t").name == "other"
    assert takes.capture(cfg, "t", "other", [], "android", lambda *args: 1) == 1
    assert previous == takes.recording(cfg, "t")
    assert takes.capture(cfg, "t", "b", [], "android", good) == 0
    assert previous.exists() and previous != takes.recording(cfg, "t")
    assert takes.run_dir(cfg, "t").name == "b"
    takes.recording(cfg, "t").rename(takes.active(cfg, "t").cap / "t.mov")
    with pytest.raises(ValueError, match="renamed"):
        takes.recording(cfg, "t")
    with pytest.raises(ValueError):
        takes.capture(cfg, "../oops", None, [], "android", good)


def test_prepare_invalidates_inputs_and_missing_outputs(tmp_path, monkeypatch):
    cfg = config(tmp_path)
    run = make_take(cfg.cap, "t", offset_ms=800, rect=(260, 80, 120, 200))
    calls = []
    def sync(stage, tag):
        calls.append(tag)
        (stage.clips / "t.mp4").write_bytes(b"clip")
        (stage.clips / "t.json").write_text('{"duration":4}')
    monkeypatch.setattr(prepare.sync, "main", sync)
    prepare.main(cfg)
    prepare.main(cfg)
    assert len(calls) == 1
    for target in [cfg.clips / "t.mp4", cfg.clips / "t_voice.wav", cfg.clips / "t_foley.wav"]:
        target.unlink()
        prepare.main(cfg)
        assert target.exists()
    assert len(calls) == 4
    for target in [run / "timeline.json", cfg.film_dir / "film.json", cfg.cap / "t.recstart",
                   run / "audio/01.wav", cfg.cap / "t.mov"]:
        with target.open("ab") as stream:
            stream.write(b" ")
        prepare.main(cfg)
    assert len(calls) == 9
    (cfg.cap / "t.mov").unlink()
    prepare.main(cfg)
    assert json.loads((cfg.film_dir / "video/src/data/events.json").read_text()) == {}


def test_promotion_rolls_back(tmp_path):
    old, candidate = tmp_path / "master", tmp_path / "new"
    old.write_text("approved")
    candidate.write_text("candidate")
    with pytest.raises(RuntimeError, match="empty"):
        build.promote([(candidate, old), (tmp_path / "missing", tmp_path / "web")], tmp_path)
    assert old.read_text() == "approved"


@pytest.mark.parametrize("fail_at,code", [("check_film.py", 1), ("readcheck.py", 2),
                                         ("readcheck.py", 1), ("readcheck.py", 137)])
def test_failed_checks_preserve_outputs_and_write_report(tmp_path, monkeypatch, fail_at, code):
    cfg = config(tmp_path)
    film = cfg.film_dir
    for sub in ("out", "video/node_modules/.bin", "video/public"):
        (film / sub).mkdir(parents=True)
    (film / "video/node_modules/.bin/remotion").touch()
    outputs = [film / "out/fixture-film.mp4", film / "fixture-film.mp4", film / "out/contact.jpg"]
    for path in outputs:
        path.write_bytes(b"approved")
    calls = []
    def command(cmd, **kwargs):
        calls.append(str(cmd))
        data = {"sections": [{"dur": 300}], "regions": []}
        if str(cmd[0]) == "ffmpeg":
            Path(cmd[-1]).write_bytes(b"candidate")
        return subprocess.CompletedProcess(cmd, code if fail_at in str(cmd) else 0, json.dumps(data), "")
    monkeypatch.setattr(build.subprocess, "run", command)
    monkeypatch.setattr(sys, "argv", ["build", "--film", str(film)])
    assert build.main() == 1
    report = json.loads((film / "out/quality.json").read_text())
    assert report["status"] == "failed"
    assert f"exited {code}" in report["error"]
    assert fail_at in calls[-1]
    assert all(p.read_bytes() == b"approved" for p in outputs)


def test_retro_isolates_preexisting_dirty_and_staged_files(tmp_path):
    import retro
    repo = tmp_path / "repo"
    repo.mkdir()
    git = lambda *args: retro.git(repo, *args)
    git("init", "-q")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    git("config", "commit.gpgsign", "false")
    (repo / "known").write_text("one")
    git("add", "known")
    git("commit", "-qm", "base")
    (repo / "known").write_text("prior edits")
    (repo / "elsewhere").write_text("unrelated")
    git("add", "elsewhere")
    state = tmp_path / "before.json"
    retro.snapshot(repo, state)
    (repo / "lesson").write_text("new lesson")
    with pytest.raises(ValueError):
        retro.commit(repo, state, "demo", ["known"])
    retro.commit(repo, state, "demo", ["lesson"])
    assert git("diff", "--cached", "--name-only").strip() == "elsewhere"
    assert git("diff", "--name-only").strip() == "known"
    assert git("show", "--format=", "--name-only", "HEAD").strip() == "lesson"
