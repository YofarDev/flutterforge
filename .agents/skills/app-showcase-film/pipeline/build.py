"""Film build. Only promote a complete, validated set of deliverables."""
import argparse
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / sub) for sub in ("pipeline", "qa")]
import filmcfg
import prepare
import takes


def doctor(cfg):
    capture = cfg.raw.get("capture", {})
    tools = ["ffmpeg", "ffprobe", "node", "npm", "npx"]
    backend = capture.get("backend")
    if backend == "android":
        tools.extend(["adb", "scrcpy"])
        sdk = Path(os.environ.get("ANDROID_HOME", Path.home() / "Library/Android/sdk"))
        if not list((sdk / "build-tools").glob("*/aapt")):
            tools.append("aapt (Android SDK build-tools)")
    elif backend == "macos":
        tools.append("caffeinate")
    command = takes.harness(cfg)
    tools.append(command[0])
    tools = list(dict.fromkeys(tools))
    if cfg.music_style != "dropin":
        tools.append("fluidsynth")
    missing = [tool for tool in tools if not shutil.which(tool, path=f"{cfg.repo_root}:{os.environ['PATH']}")]
    required = cfg.film_dir / "music/score.wav" if cfg.music_style == "dropin" else cfg.soundfont
    if not required.is_file() or required.stat().st_size == 0:
        missing.append(str(required))
    if backend == "android":
        missing.extend("capture." + field for field in ("device", "package", "build") if not capture.get(field))
    if backend == "macos" and not capture.get("screenDevice"):
        missing.append("capture.screenDevice")
    if "node" not in missing:
        ver = subprocess.check_output(["node", "--version"], text=True).strip()
        major, minor = map(int, ver.lstrip("v").split(".")[:2])
        if not (major >= 24 or major == 22 and minor >= 13 or major == 20 and minor >= 19):
            missing.append(f"compatible Node (found {ver})")
    print("tools:", ", ".join(tools), "free GiB:", shutil.disk_usage(cfg.work).free // 2**30)
    if missing:
        raise RuntimeError("missing dependencies: " + ", ".join(missing))


def promote(pairs, stage):
    """Same-filesystem atomic replacements. Keep previous files until all succeed."""
    with contextlib.ExitStack() as undo:
        for i, (src, dest) in enumerate(pairs):
            if not src.is_file() or src.stat().st_size == 0:
                raise RuntimeError(f"empty deliverable: {src}")
            if dest.is_symlink():
                raise RuntimeError(f"refusing output symlink: {dest}")
            if dest.exists():
                backup = stage / f"previous-{i}"
                os.link(dest, backup)
                undo.callback(os.replace, backup, dest)
            else:
                undo.callback(dest.unlink, missing_ok=True)
            os.replace(src, dest)
        undo.pop_all()


def build(cfg, mode, stage, report):
    film, work = cfg.film_dir, cfg.work
    # a translated film (<film>/fr) may link to the first film's video folder
    video, out = (film / "video").resolve(), film / "out"
    args = ["--film", film, "--work", work, "--cap", cfg.cap]

    def step(label, action):
        print("==", label, flush=True)
        record = {"name": label, "status": "failed"}
        report["checks"].append(record)
        result = action()
        record["status"] = "passed"
        return result

    def run(label, *cmd, cwd=film, json_out=None):
        def execute():
            result = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
                                    if json_out is None else subprocess.PIPE, text=True)
            if result.returncode or json_out is None:
                print(result.stdout[-3500:], flush=True)
                if result.stderr:
                    print(result.stderr[-2000:])
            for line in result.stdout.splitlines():
                if "warning" in line.lower() or "tempo is not steady" in line.lower():
                    report["warnings"].append(line[:400])
            if result.returncode:
                raise RuntimeError(f"{label} exited {result.returncode}: {result.stdout[-500:]}")
            if json_out:
                data = json.loads(result.stdout)
                json_out.write_text(result.stdout)
                return data
            report["checks"][-1]["detail"] = result.stdout[-600:].strip()
        return step(label, execute)

    if mode == "doctor":
        step("dependencies", lambda: doctor(cfg))
        return
    filmcfg.write_settings(cfg)
    link = video / "public/clips"
    link.parent.mkdir(exist_ok=True)
    if link.is_symlink() and link.resolve() != cfg.clips:
        link.unlink()
    if not link.is_symlink():
        if link.exists():
            raise RuntimeError(f"not a clips symlink: {link}")
        link.symlink_to(os.path.relpath(cfg.clips, link.parent))
    step("active takes, sync, stems and events", lambda: prepare.main(cfg))
    if not (video / "node_modules/.bin/remotion").exists():
        run("npm ci", "npm", "ci", "--no-audit", "--no-fund", cwd=video)
    for name, path in [("sections", film / "music/sections.json"), ("edl", work / "edl.json")]:
        edl = run(name, "npx", "--no-install", "tsx", f"scripts/{name}.ts", cwd=video, json_out=path)
    sections = edl["sections"]
    duration = sum(s["dur"] for s in sections) / cfg.fps
    report.update(duration=duration, fps=cfg.fps, bpm=cfg.bpm, takes=takes.tags(cfg))

    def script(label, path):
        run(label, sys.executable, "-I", ROOT / path, *args)

    render = ["npx", "--no-install", "remotion", "render", "Film"]
    options = ["--concurrency=6", "--log=error"]
    ff = ["ffmpeg", "-v", "error", "-y"]
    unknown = {r["tag"] for r in edl["regions"]} - set(report["takes"])
    if unknown:
        raise RuntimeError(f"missing active takes: {sorted(unknown)}")
    if mode == "readcheck":
        script("readability and layout", "qa/readcheck.py")
        return
    if mode == "stills":
        stills = stage / "stills"
        frames = ",".join(str(s["from"] + s["dur"] // 2) for s in sections)
        run("stills", *render, stills, "--frames=" + frames, "--image-format=jpeg", *options, cwd=video)
        run("stills sheet", *ff, "-pattern_type", "glob", "-i", stills / "*.jpeg", "-vf",
            f"scale=480:-1,tile=4x{(len(sections)+3)//4}", "-frames:v", "1", stage / "stills.jpg")
        if (out / "stills").exists():
            (out / "stills").rename(stage / "old-stills")
        stills.rename(out / "stills")
        (stage / "stills.jpg").replace(out / "stills.jpg")
        return

    if cfg.music_style == "dropin":
        if cfg.raw.get("beatCheck", True):
            script("beat grid", "pipeline/beatgrid.py")
        else:
            report["warnings"].append("Beat check disabled in film.json")
    else:
        script("compose", "music/compose.py")
        script("score", "music/mix.py")
    script("voice stems and mix", "pipeline/mixfilm.py")
    preview = mode == "preview"
    silent = stage / "video.mp4"
    master = stage / "master.mp4"
    if not preview:
        # minutes cheaper than the render: text that is too short fails here
        script("readability and layout", "qa/readcheck.py")
    run("render", *render, silent, "--codec=h264", "--muted", *options,
        *(["--scale=0.5", "--crf=25"] if preview else ["--crf=14"]), cwd=video)
    run("mux", *ff, "-i", silent, "-i", work / "soundtrack.wav", "-map", "0:v", "-map", "1:a",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", master)
    if preview:
        master.replace(out / "preview.mp4")
        return
    run("master QA", sys.executable, "-I", ROOT / "qa/check_film.py", master, "--expected",
        str(duration), "--edl", work / "edl.json")
    web, sheet = stage / "web.mp4", stage / "contact.jpg"
    run("web encode", *ff, "-i", master, "-c:v", "libx264", "-preset", "slow", "-crf", "22",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", web)
    run("contact sheet", *ff, "-i", master, "-vf", f"fps=16/{duration},scale=480:-1,tile=4x4",
        "-frames:v", "1", sheet)
    filename = cfg.app + "-film.mp4"
    step("deliverables", lambda: promote([(master, out / filename), (web, film / filename),
                                         (sheet, out / "contact.jpg")], stage))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--film", type=Path, required=True)
    parser.add_argument("--work", type=Path)
    parser.add_argument("--cap", type=Path)
    parser.add_argument("mode", nargs="?", choices=["build", "render", "doctor", "stills", "preview", "readcheck"],
                        default="build")
    ns = parser.parse_args()
    cfg = filmcfg.load(ns.film, ns.work, ns.cap)
    out = cfg.film_dir / "out"
    for folder in (cfg.work, out, cfg.film_dir / "music"):
        folder.mkdir(parents=True, exist_ok=True)
    report = {"mode": ns.mode, "time": datetime.now(timezone.utc).isoformat(),
              "status": "failed", "checks": [], "warnings": []}
    filename = "quality.json" if ns.mode in ("build", "render") else f"{ns.mode}.json"
    with takes.lock(cfg), tempfile.TemporaryDirectory(dir=out) as folder:
        stage = Path(folder)
        try:
            build(cfg, ns.mode, stage, report)
            report["status"] = "passed"
        except Exception as exc:
            report["error"] = str(exc)
            print("FAIL:", exc, file=sys.stderr)
            return 1
        finally:
            tmp = stage / filename
            tmp.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
            tmp.replace(out / filename)
            print("Report:", out / filename)
    return 0


if __name__ == "__main__":
    sys.exit(main())
