"""Records one harness run of the real app on an Android device (a phone on
USB or an emulator): a scrcpy recording of the device screen while the app's
capture harness (`flutter drive` on the device) plays one scripted run and
writes its timeline and sparse grabs into the app's storage, pulled with adb
when the run ends.

    uv run --with numpy --with pillow python -I capture/android.py --film <dir> [--cap <dir>] <tag> [--run <name>] [-- <extra harness args>]

film.json `capture` (backend "android"):
    device         adb serial (adb devices -l)
    package        the app id the harness build installs as (e.g. "fr.x.app.film"): the
                   built APK must carry it, or the take is refused before any install
    build          the APK build command (list); apk = its output (default
                   build/app/outputs/flutter-apk/app-profile.apk). Installed with
                   `adb install -r`, then the harness runs with --use-application-binary:
                   Flutter never installs or uninstalls anything on the device
    remoteOut      where the harness writes, on the device; {tag} {run} {package}
                   expand (default /sdcard/Android/data/{package}/files/film/{tag})
    harness        the harness command, one list element per argument; placeholders
                   {tag} {run} {out} {repo} {device} are replaced inside each element
                   ({out} = the tag: the harness writes <app external files>/film/<tag>)
    recordOn       a text the harness prints when the app is about to launch; the
                   recorder starts on that line (the harness must then wait ~4 s:
                   scrcpy needs ~2 s to deliver frames)
    scrcpy         extra scrcpy arguments (default: --max-fps=60 --video-bit-rate=40M)

Writes inside <cap>/.takes/<tag>/<id>/ as <tag>.mkv (VFR: frames only when the screen changes; the
pipeline resamples to fps), .recstart (the first frame's time on the DEVICE
clock, so it compares with the harness's clockStartEpochMs), .scrcpy.log,
.test.log and the pulled <cap>/<tag>/wow/<run>/ output, syncs the take and
runs qa/check_take.py on it (exit 1 on a bad take).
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

KEEP_LOG = ("FILM ", "WOW_DIR", "All tests passed", "Some tests failed", "EXCEPTION",
            "Error", "error:", "Test failed", "timed out", "[queue]")


def adb(cfg: FilmConfig, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    dev = cfg.raw["capture"]["device"]
    return subprocess.run(["adb", "-s", dev, *args], capture_output=True, text=True, check=check)


def clock_offset_ms(cfg: FilmConfig, samples: int = 9) -> int:
    """device clock − host clock, from the adb round trip with the least delay."""
    best: tuple[int, int] | None = None
    for _ in range(samples):
        t0 = time.time() * 1000
        out = adb(cfg, "shell", "date", "+%s%3N").stdout.strip()
        t1 = time.time() * 1000
        try:
            dev_ms = int(out)
        except ValueError:
            continue
        rtt = int(t1 - t0)
        off = int(dev_ms - (t0 + t1) / 2)
        if best is None or rtt < best[0]:
            best = (rtt, off)
    if best is None:
        raise SystemExit("cannot read the device clock (adb shell date)")
    print(f"clock: device − host = {best[1]} ms (adb round trip {best[0]} ms)")
    return best[1]


def build_argv(cfg: FilmConfig, tag: str, run: str | None, extra: list[str]) -> list[str]:
    c = cfg.raw.get("capture", {})
    harness = c.get("harness")
    if not harness:
        raise SystemExit("film.json capture.harness is missing (the harness command as a list)")
    vals = {"tag": tag, "run": run or tag, "out": tag, "repo": str(cfg.repo_root), "device": c["device"]}
    out = []
    for arg in harness:
        for k, v in vals.items():
            arg = arg.replace("{" + k + "}", v)
        out.append(os.path.expanduser(os.path.expandvars(arg)))
    return out + list(extra)


def aapt() -> str:
    sdk = Path(os.environ.get("ANDROID_HOME", Path.home() / "Library/Android/sdk"))
    tools = sorted((sdk / "build-tools").glob("*/aapt"))
    if not tools:
        raise SystemExit("aapt not found under $ANDROID_HOME/build-tools")
    return str(tools[-1])


def prepare(cfg: FilmConfig) -> Path:
    """Builds the harness APK, checks its app id is the film's own
    (capture.package), installs it with `adb install -r` (no uninstall path:
    LESSONS 'flutter drive uninstalled the owner's real app'). The device may
    ask its owner to accept the install. Returns the APK."""
    c = cfg.raw["capture"]
    apk = cfg.repo_root / c.get("apk", "build/app/outputs/flutter-apk/app-profile.apk")
    build = c.get("build")
    if not build:
        raise SystemExit("film.json capture.build is missing (the APK build command)")
    if os.environ.get("FILM_NO_BUILD") == "1" and apk.exists():
        print(f"build: skipped (FILM_NO_BUILD=1), reusing {apk.name}", flush=True)
    else:
        print("build:", " ".join(build), flush=True)
        r = subprocess.run(build, cwd=cfg.repo_root, capture_output=True, text=True)
        if r.returncode != 0:
            print(r.stdout[-3000:], r.stderr[-3000:])
            raise SystemExit("APK build failed")
    badging = subprocess.run([aapt(), "dump", "badging", str(apk)], capture_output=True, text=True).stdout
    line = badging.splitlines()[0] if badging else ""
    pkg = line.split("name='")[1].split("'")[0] if "name='" in line else ""
    if pkg != c["package"]:
        raise SystemExit(f"REFUSED: {apk.name} is {pkg or '?'} but film.json capture.package is {c['package']}")
    # Same APK already installed: no install (each one needs the owner's tap
    # on Xiaomi phones).
    import hashlib
    local = hashlib.sha256(apk.read_bytes()).hexdigest()
    path = adb(cfg, "shell", "pm", "path", pkg, check=False).stdout.strip().removeprefix("package:")
    if path:
        remote = adb(cfg, "shell", "sha256sum", path, check=False).stdout.split(" ")[0].strip()
        if remote == local:
            print(f"install {pkg}: same APK already on the device", flush=True)
            return apk
    print(f"install {pkg}: accept the install on the device if it asks", flush=True)
    r = adb(cfg, "install", "-r", str(apk), check=False)
    if r.returncode != 0 or "Success" not in r.stdout:
        raise SystemExit(f"adb install failed: {(r.stdout + r.stderr).strip()[-400:]}")
    return apk


def remote_out(cfg: FilmConfig, tag: str, run: str | None) -> str:
    c = cfg.raw["capture"]
    pattern = c.get("remoteOut", "/sdcard/Android/data/{package}/files/film/{tag}")
    return pattern.replace("{tag}", tag).replace("{run}", run or tag).replace("{package}", c["package"])


def recorder_argv(cfg: FilmConfig, out: Path) -> list[str]:
    c = cfg.raw["capture"]
    extra = c.get("scrcpy", ["--max-fps=60", "--video-bit-rate=40M"])
    return ["scrcpy", "-s", c["device"], "--no-playback", "--no-window", "--no-audio",
            "--no-control", "--no-power-on", *extra, f"--record={out}"]


def stop(proc: subprocess.Popen, wait_s: float = 15.0) -> None:
    """SIGINT lets scrcpy finalise the file; kill only if it hangs."""
    if proc.poll() is not None:
        return
    proc.send_signal(signal.SIGINT)
    try:
        proc.wait(wait_s)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def start_recorder(cfg: FilmConfig, tag: str, out: Path, offset_ms: int) -> subprocess.Popen | None:
    """Starts scrcpy and waits for its first frames; writes <tag>.recstart on
    the device clock. None = no frames."""
    log = open(cfg.cap / f"{tag}.scrcpy.log", "w")
    t_launch = time.time() * 1000
    rec = subprocess.Popen(recorder_argv(cfg, out), stdin=subprocess.DEVNULL, stdout=log, stderr=log)
    # The first frame is captured when the server starts encoding; the file
    # grows a moment later. Take the first growth, minus a typical 120 ms
    # encode + transfer latency (sync.py finds the true offset within ±1.2 s).
    # A still screen gives scrcpy few frames: wait up to 20 s for the first
    # bytes (LESSONS: scrcpy waits for screen changes).
    for _ in range(400):
        if out.exists() and out.stat().st_size > 0:
            first = time.time() * 1000 - 120
            (cfg.cap / f"{tag}.recstart").write_text(f"{int(first + offset_ms)}\n")
            print(f"REC started {int(first - t_launch)} ms after launching scrcpy")
            return rec
        if rec.poll() is not None:
            break
        time.sleep(0.05)
    stop(rec)
    print(f"REC FAILED: no frames from {cfg.raw['capture']['device']} (see {log.name})")
    return None


def pull(cfg: FilmConfig, tag: str, run: str | None) -> None:
    from takes import name
    dest = cfg.cap / name(tag)
    if dest.exists():
        raise SystemExit(f"refusing to overwrite {dest}")
    tmp = cfg.cap / f".pull-{tag}"
    tmp.mkdir(parents=True)
    src = remote_out(cfg, tag, run)
    r = adb(cfg, "pull", src, str(tmp), check=False)
    if r.returncode != 0:
        raise SystemExit(f"adb pull {src} failed: {r.stderr.strip() or r.stdout.strip()}")
    pulled = tmp / Path(src).name
    pulled.rename(dest)
    tmp.rmdir()
    print(f"pulled {src} -> {dest}")


def capture(cfg: FilmConfig, tag: str, run: str | None, extra: list[str]) -> int:
    import takes
    return takes.capture(cfg, tag, run, extra, "android", _record)


def _record(cfg: FilmConfig, tag: str, run: str | None, extra: list[str]) -> int:
    import check_take
    import sync

    c = cfg.raw.get("capture", {})
    if c.get("backend") != "android":
        raise SystemExit("film.json capture.backend is not android")
    cfg.cap.mkdir(parents=True, exist_ok=True)
    out = cfg.cap / f"{tag}.mkv"
    state = adb(cfg, "get-state", check=False).stdout.strip()
    if state != "device":
        raise SystemExit(f"device {c['device']} not ready ({state or 'absent'})")
    command = build_argv(cfg, tag, run, extra)
    if "--no-keep-app-running" in command or any(s.startswith("--use-application-binary") for s in command):
        raise SystemExit("use the capture script's verified APK and preserve the film app")
    apk = prepare(cfg)
    if "drive" in command and "--keep-app-running" not in command:
        extra = ["--keep-app-running", *extra]
    extra = [f"--use-application-binary={apk}", *extra]
    offset = clock_offset_ms(cfg)
    record_on = c.get("recordOn")
    rec: subprocess.Popen | None = None
    rec_failed = False
    rc = 1
    try:
        if not record_on:
            rec = start_recorder(cfg, tag, out, offset)
            if rec is None:
                return 1
        argv = build_argv(cfg, tag, run, extra)
        print("harness:", " ".join(argv))
        with open(cfg.cap / f"{tag}.test.log", "w") as tlog:
            h = subprocess.Popen(argv, cwd=cfg.repo_root, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True)
            assert h.stdout
            for line in h.stdout:
                tlog.write(line)
                tlog.flush()
                if any(k in line for k in KEEP_LOG):
                    print(line.rstrip(), flush=True)
                if record_on and rec is None and not rec_failed and record_on in line:
                    rec = start_recorder(cfg, tag, out, offset)
                    rec_failed = rec is None
            rc = h.wait()
    finally:
        if rec is not None:
            t_stop = time.time() * 1000
            stop(rec)
            # LESSONS: the muxer writes seconds after the first frame, so the
            # file's first growth is no start time: anchor on the stop
            # instead (the last frame is ~the stop; frames flow while the
            # app animates) minus the recording's length.
            dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                  "-of", "default=nw=1:nk=1", str(out)], capture_output=True, text=True).stdout
            try:
                first = t_stop - float(dur) * 1000
                (cfg.cap / f"{tag}.recstart").write_text(f"{int(first + offset)}\n")
                print(f"recstart from the stop: recording {float(dur):.2f} s", flush=True)
            except ValueError:
                pass
    if rec_failed or not out.exists():
        print(f"{tag}: FAIL (the recorder never ran: no '{record_on}' line or no frames)")
        try:
            pull(cfg, tag, run)  # the harness output still shows how far the take got
        except SystemExit as e:
            print(f"  {e}")
        return 1
    print(f"REC {out} {out.stat().st_size / 1e6:.0f} MB, harness exit {rc}")
    if rc != 0:
        print(f"{tag}: FAIL (harness exit {rc}; see {cfg.cap / (tag + '.test.log')})")
    try:
        pull(cfg, tag, run)
    except SystemExit as e:
        print(f"{tag}: FAIL ({e})")
        return 1
    if rc == 0:
        try:
            sync.main(cfg, tag)
        except Exception as e:
            print(f"  sync failed ({e})")
            return 1
    errs = check_take.check(cfg, tag)
    for e in errs:
        print("  " + e)
    ok = not errs and rc == 0
    print(f"{tag}: {'OK' if ok else 'FAIL'}")
    return 0 if ok else 1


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
