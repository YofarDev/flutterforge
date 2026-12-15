"""A capture becomes active by replacing one manifest after sync and QA."""
import fcntl
import json
import re
import uuid
from contextlib import contextmanager
from dataclasses import replace

EXTS = ("mov", "mp4", "mkv", "webm")


def name(value):
    if not isinstance(value, str) or not re.fullmatch(r"[\w][\w.-]*", value):
        raise ValueError(f"invalid take or run name {value!r}")
    return value


def tags(cfg):
    raw = {p.stem for e in EXTS for p in cfg.cap.glob(f"*.{e}")}
    return sorted(raw | {p.stem for p in (cfg.cap / ".active").glob("*.json")})


def active(cfg, tag):
    manifest = cfg.cap / ".active" / f"{name(tag)}.json"
    if not manifest.exists():
        return cfg
    data = json.loads(manifest.read_text())
    folder = cfg.cap / ".takes" / tag / name(data["id"])
    if data["tag"] != tag or data != json.loads((folder / "take.json").read_text()):
        raise ValueError(f"{tag}: inconsistent take manifest")
    if data["recording"] not in [f"{tag}.{e}" for e in EXTS] or not (folder / data["recording"]).is_file():
        raise ValueError(f"{tag}: active recording missing or renamed")
    return replace(cfg, cap=folder)


def recording(cfg, tag):
    folder = active(cfg, tag).cap
    paths = [folder / f"{tag}.{e}" for e in EXTS if (folder / f"{tag}.{e}").is_file()]
    if len(paths) > 1:
        raise ValueError(f"{tag}: ambiguous recordings {paths}")
    return paths[0] if paths else folder / f"{tag}.mov"


def run_dir(cfg, tag):
    folder = active(cfg, tag).cap
    root = folder / tag / "wow"
    meta = folder / "take.json"
    if meta.exists():
        return root / name(json.loads(meta.read_text())["run"])
    runs = [p for p in root.iterdir() if p.is_dir()]
    if (root / tag).is_dir():
        return root / tag
    if len(runs) != 1:
        raise ValueError(f"{tag}: ambiguous legacy run, specify the run in a new take")
    return runs[0]


@contextmanager
def lock(cfg):
    cfg.work.mkdir(parents=True, exist_ok=True)
    with (cfg.work / ".film.lock").open("a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def capture(cfg, tag, run, extra, backend, record):
    with lock(cfg):
        return _capture(cfg, tag, run, extra, backend, record)


def harness(cfg):
    command = cfg.raw.get("capture", {}).get("harness")
    if not isinstance(command, list) or not command or not all(isinstance(s, str) and s.strip() for s in command):
        raise ValueError("film.json capture.harness needs a nonempty argument list")
    return command


def _capture(cfg, tag, run, extra, backend, record):
    harness(cfg)
    if cfg.raw.get("capture", {}).get("backend") != backend:
        raise SystemExit(f"expected capture.backend={backend}")
    data = {"id": uuid.uuid4().hex, "tag": name(tag), "run": name(run or tag), "backend": backend}
    folder = cfg.cap / ".takes" / tag / data["id"]
    folder.mkdir(parents=True)
    stage = replace(cfg, cap=folder, clips=folder / "clips")
    meta = folder / "take.json"
    meta.write_text(json.dumps(data, indent=2))
    print("take:", folder, flush=True)
    rc = record(stage, tag, run, extra)
    if rc:
        return rc
    for p in (recording(stage, tag), run_dir(stage, tag) / "timeline.json",
              folder / f"{tag}.recstart", stage.clips / f"{tag}.json", stage.clips / f"{tag}.mp4"):
        if not p.is_file() or not p.stat().st_size:
            raise RuntimeError(f"incomplete take: {p}")
    data["recording"] = recording(stage, tag).name
    meta.write_text(json.dumps(data, indent=2))
    dest = cfg.cap / ".active" / f"{tag}.json"
    dest.parent.mkdir(exist_ok=True)
    pending = folder / "publish.tmp"
    pending.write_bytes(meta.read_bytes())
    pending.replace(dest)
    return 0
