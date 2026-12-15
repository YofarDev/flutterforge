"""Rebuild stale derived clips and stems, then index exactly the active runs."""
import hashlib
import json
import tempfile
from dataclasses import replace
from pathlib import Path

import events
import runaudio
import sync
import takes


def fingerprint(cfg, tag):
    cap = takes.active(cfg, tag).cap
    run = takes.run_dir(cfg, tag)
    tl = json.loads((run / "timeline.json").read_text())
    inputs = [takes.recording(cfg, tag), cap / f"{tag}.recstart", cfg.film_dir / "film.json",
              Path(sync.__file__), Path(runaudio.__file__), Path(__file__)]
    inputs += sorted(p for p in run.rglob("*") if p.is_file())
    inputs += [runaudio.sentence_file(run, a["file"]) for a in tl["audio"]]
    inputs += [cfg.repo_root / e["file"] for e in tl["events"] if e["type"] == "foley"]
    digest = hashlib.sha256()
    for path in dict.fromkeys(inputs):
        digest.update(str(path).encode() + b"\0")
        with path.open("rb") as source:
            while chunk := source.read(1024 * 1024):
                digest.update(chunk)
    return digest.hexdigest()


def prepare(cfg, tag):
    stamp = cfg.clips / f"{tag}.sha256"
    files = [tag + suffix for suffix in (".mp4", ".json", "_voice.wav", "_foley.wav")]
    key = fingerprint(cfg, tag)
    if stamp.exists() and stamp.read_text() == key and all(
            (cfg.clips / f).is_file() and (cfg.clips / f).stat().st_size for f in files):
        return
    print("refresh", tag, flush=True)
    with tempfile.TemporaryDirectory(dir=cfg.clips) as tmp:
        stage = replace(cfg, clips=Path(tmp))
        sync.main(stage, tag)
        runaudio.main(stage, tag)
        stamp.unlink(missing_ok=True)
        for f in files:
            (stage.clips / f).replace(cfg.clips / f)
        stamp.write_text(key)


def main(cfg):
    cfg.clips.mkdir(exist_ok=True, parents=True)
    for tag in takes.tags(cfg):
        prepare(cfg, tag)
    events.main(cfg)
