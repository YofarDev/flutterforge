"""Records one harness run of the real macOS app: a 60 fps screen capture of
the free display the window is parked on, while the app's capture harness
plays one scripted run and writes its timeline, sparse grabs and audio.

    uv run --with numpy --with pillow python -I capture/macos.py --film <dir> [--cap <dir>] <tag> [--run <name>] [-- <extra harness args>]

film.json `capture`:
    screenDevice   avfoundation input, e.g. "2:none" (list: ffmpeg -f avfoundation -list_devices true -i "")
    displayX       the free display's left edge in global coordinates (e.g. 1920)
    displayWidth   its width in points (e.g. 1920)
    menuBar        window top on that display (default 25)
    titleBar       window title bar height (default 28)
    harness        the harness command, one list element per argument; placeholders
                   {tag} {run} {x} {y} {w} {h} {wh} {out} {repo} are replaced inside each
                   element (so paths with spaces stay one argument), then ~ and $VARS expand
    recordOn       optional: a text the harness prints when its app is up (before its run
                   clock starts); the recorder starts on that line instead of before the
                   harness, so a harness that waits (a machine-wide test queue, a build)
                   records nothing idle. Without it the recorder starts first.

Writes inside <cap>/.takes/<tag>/<id>/ as <tag>.mov, .recstart, .ffmpeg.log, .test.log and the harness's
<cap>/<tag>/ output, syncs the take (pipeline/sync.py: the check needs the real
offset) and runs qa/check_take.py on it (exit 1 on a bad take).
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pipeline"))
sys.path.insert(0, str(HERE.parent / "qa"))
from filmcfg import FilmConfig, load  # noqa: E402

KEEP_LOG = ("LIVENESS", "WOW_DIR", "All tests passed", "Some tests failed", "EXCEPTION", "Error:")


def window_geometry(cfg: FilmConfig) -> dict[str, int]:
    c = cfg.raw.get("capture", {})
    w, h = cfg.content_size
    x = int(c.get("displayX", 0)) + (int(c.get("displayWidth", cfg.record_size[0])) - w) // 2
    return {"x": x, "y": int(c.get("menuBar", 25)), "w": w, "h": h, "wh": h + int(c.get("titleBar", 28))}


def build_argv(cfg: FilmConfig, tag: str, run: str | None, extra: list[str]) -> list[str]:
    harness = cfg.raw.get("capture", {}).get("harness")
    if not harness:
        raise SystemExit("film.json capture.harness is missing (the harness command as a list)")
    vals = {"tag": tag, "run": run or tag, "out": str(cfg.cap / tag), "repo": str(cfg.repo_root)}
    vals.update({k: str(v) for k, v in window_geometry(cfg).items()})
    out = []
    for arg in harness:
        for k, v in vals.items():
            arg = arg.replace("{" + k + "}", v)
        out.append(os.path.expanduser(os.path.expandvars(arg)))
    return out + list(extra)


def recorder_argv(cfg: FilmConfig, mov: Path) -> list[str]:
    dev = cfg.raw.get("capture", {}).get("screenDevice", "1:none")
    return ["ffmpeg", "-loglevel", "error", "-y", "-f", "avfoundation", "-capture_cursor", "0",
            "-framerate", str(cfg.fps), "-pixel_format", "nv12", "-i", dev,
            "-c:v", "h264_videotoolbox", "-b:v", "80M", "-realtime", "1", str(mov)]


def stop(proc: subprocess.Popen, wait_s: float = 10.0) -> None:
    """SIGINT lets ffmpeg finalise the file; kill only if it hangs."""
    if proc.poll() is not None:
        return
    proc.send_signal(signal.SIGINT)
    try:
        proc.wait(wait_s)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def start_recorder(cfg: FilmConfig, tag: str, mov: Path) -> subprocess.Popen | None:
    """Starts ffmpeg and waits for frames; writes <tag>.recstart. None = no frames."""
    with open(cfg.cap / f"{tag}.ffmpeg.log", "w") as flog:
        rec = subprocess.Popen(recorder_argv(cfg, mov), stdin=subprocess.DEVNULL, stdout=flog, stderr=flog)
    # wait for frames to flow (a busy screen device never opens)
    for _ in range(40):
        if mov.exists() and mov.stat().st_size > 200_000:
            (cfg.cap / f"{tag}.recstart").write_text(f"{int(time.time() * 1000)}\n")
            return rec
        time.sleep(0.5)
    stop(rec)
    print(f"REC FAILED: no frames from {cfg.raw.get('capture', {}).get('screenDevice')} "
          "(wrong device, display asleep, or screen recording not allowed)")
    return None


def capture(cfg: FilmConfig, tag: str, run: str | None, extra: list[str]) -> int:
    import takes
    return takes.capture(cfg, tag, run, extra, "macos", _record)


def _record(cfg: FilmConfig, tag: str, run: str | None, extra: list[str]) -> int:
    import check_take
    import sync

    cfg.cap.mkdir(parents=True, exist_ok=True)
    mov = cfg.cap / f"{tag}.mov"
    record_on = cfg.raw.get("capture", {}).get("recordOn")
    argv = build_argv(cfg, tag, run, extra)
    awake = subprocess.Popen(["caffeinate", "-d", "-u"])  # LESSONS: display slept mid-capture
    rec: subprocess.Popen | None = None
    rec_failed = False
    try:
        if not record_on:
            rec = start_recorder(cfg, tag, mov)
            if rec is None:
                return 1
        with open(cfg.cap / f"{tag}.test.log", "w") as tlog:
            h = subprocess.Popen(argv, cwd=cfg.repo_root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            assert h.stdout
            for line in h.stdout:
                tlog.write(line)
                tlog.flush()
                if any(k in line for k in KEEP_LOG) or "[queue]" in line:
                    print(line.rstrip(), flush=True)
                # LESSONS: recorder rolls while the harness waits in a queue
                if record_on and rec is None and not rec_failed and record_on in line:
                    rec = start_recorder(cfg, tag, mov)
                    rec_failed = rec is None
            rc = h.wait()
        if rec is not None:
            stop(rec)
    finally:
        if rec is not None:
            stop(rec)
        awake.terminate()
    if rec_failed or (record_on and not mov.exists()):
        print(f"{tag}: FAIL (the recorder never ran: no '{record_on}' line or no frames)")
        return 1
    size = mov.stat().st_size / 1e6 if mov.exists() else 0
    print(f"REC {mov} {size:.0f} MB, harness exit {rc}")
    if rc == 0 and mov.exists():
        # LESSONS: check_take reports a frozen stretch before sync (the recstart
        # offset is ~0.5 s off): sync first, so the check uses the real offset
        try:
            sync.main(cfg, tag)
        except Exception as e:
            print(f"  sync failed ({e})")
            return 1
    errs = check_take.check(cfg, tag)
    for e in errs:
        print("  " + e)
    print(f"{tag}: {'OK' if not errs and rc == 0 else 'FAIL'}")
    return 0 if not errs and rc == 0 else 1


def main() -> int:
    argv = sys.argv[1:]
    extra: list[str] = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--film", required=True, type=Path)
    ap.add_argument("--work", type=Path)
    ap.add_argument("--cap", type=Path)
    ap.add_argument("--run")
    ap.add_argument("tag")
    ns = ap.parse_args(argv)
    return capture(load(ns.film, ns.work, ns.cap), ns.tag, ns.run, extra)


if __name__ == "__main__":
    sys.exit(main())
