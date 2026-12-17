"""Records one harness run of the real app on an iOS simulator: `simctl io
recordVideo` of the simulator's screen while the harness (`flutter test -d
<udid>`) plays one scripted run and writes straight to the host.

    uv run --with numpy --with pillow python -I capture/ios_sim.py --film <dir> <tag> [--run <name>] [-- <extra harness args>]

film.json `capture` (backend "ios-sim"):
    device      the simulator's UDID. It must be booted (xcrun simctl boot) and
                used by nothing else: the script refuses a device that is off
    recordOn    a text the harness prints from inside the test body, then waits
                ~4 s (the recorder needs ~1 s); required
    harness     as in macos.py; {device} is also replaced

The recording is VFR at the device's pixel size; the pipeline resamples to
fps. Take folders, sync and checks are macos.py's.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

import argparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "pipeline"))
sys.path.insert(0, str(HERE.parent / "qa"))
import macos  # noqa: E402
from filmcfg import FilmConfig, load  # noqa: E402

_macos_argv = macos.build_argv


def build_argv(cfg: FilmConfig, tag: str, run: str | None, extra: list[str]) -> list[str]:
    device = cfg.raw["capture"]["device"]
    return [a.replace("{device}", device) for a in _macos_argv(cfg, tag, run, extra)]


def booted(device: str) -> bool:
    out = subprocess.run(["xcrun", "simctl", "list", "devices", "booted"], capture_output=True, text=True).stdout
    return device in out


def start_recorder(cfg: FilmConfig, tag: str, mov: Path) -> subprocess.Popen | None:
    """simctl prints "Recording started" on its first frame: that moment is
    the recording's start (sync.py then finds the true offset)."""
    log = cfg.cap / f"{tag}.simctl.log"
    with open(log, "w") as out:
        rec = subprocess.Popen(
            ["xcrun", "simctl", "io", cfg.raw["capture"]["device"], "recordVideo",
             "--codec=h264", "--mask=ignored", "--force", str(mov)],
            stdin=subprocess.DEVNULL, stdout=out, stderr=out)
    for _ in range(400):
        if "Recording started" in log.read_text():
            (cfg.cap / f"{tag}.recstart").write_text(f"{int(time.time() * 1000)}\n")
            return rec
        if rec.poll() is not None:
            break
        time.sleep(0.02)
    macos.stop(rec)
    print(f"REC FAILED: {log.read_text().strip()[-300:]}")
    return None


def capture(cfg: FilmConfig, tag: str, run: str | None, extra: list[str]) -> int:
    import takes
    c = cfg.raw.get("capture", {})
    if not c.get("device") or not c.get("recordOn"):
        raise SystemExit("film.json capture.device and capture.recordOn are required")
    if not booted(c["device"]):
        raise SystemExit(f"simulator {c['device']} is not booted")
    macos.KEEP_LOG = (*macos.KEEP_LOG, "FILM ", "Error", "Test failed")
    macos.build_argv = build_argv
    macos.start_recorder = start_recorder
    return takes.capture(cfg, tag, run, extra, "ios-sim", macos._record)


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
