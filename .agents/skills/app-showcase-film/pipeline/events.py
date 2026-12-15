"""Indexes every synced run's timeline for the edit: the kept event types
(film.json keepEvents, with FIELDS plus film.json eventFields), journey
phase changes from the samples, and the
spoken sentences, keyed by run tag, into <film>/video/src/data/events.json.

    uv run python -I pipeline/events.py --film <dir>
"""

from __future__ import annotations

import json
from pathlib import Path

import sys as _sys

_sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I drops it
from filmcfg import FilmConfig, cli
from sync import run_dir_of
import takes

FIELDS = ("ms", "type", "text", "name", "label", "kind", "i", "to", "from", "prop", "x", "y", "id")


def fields_of(cfg: FilmConfig) -> tuple[str, ...]:
    """FIELDS plus film.json `eventFields`: the extra event keys a film's
    cuts read (e.g. a combat event's `source`, a phase's `boss`)."""
    return FIELDS + tuple(str(f) for f in cfg.raw.get("eventFields", []))


def main(cfg: FilmConfig) -> dict:
    out = cfg.film_dir / "video" / "src" / "data" / "events.json"
    data = {}
    for tag in takes.tags(cfg):
        if not (cfg.clips / f"{tag}.json").exists():
            continue  # not synced yet
        try:
            run = run_dir_of(cfg, tag)
            tl = json.loads((run / "timeline.json").read_text())
        except (IndexError, FileNotFoundError):
            continue  # being re-captured
        keep = fields_of(cfg)
        events = [{k: v for k, v in e.items() if k in keep}
                  for e in tl["events"] if e["type"] in cfg.keep_events]
        last = None
        for s in tl["samples"]:
            ph = s.get("journey")
            if ph != last:
                events.append({"ms": s["ms"], "type": "phase", "name": ph or "none"})
                last = ph
        events.sort(key=lambda e: e["ms"])
        clip = json.loads((cfg.clips / f"{tag}.json").read_text())
        data[tag] = {"events": events, "duration": clip["duration"],
                     "audio": [a["text"] for a in tl["audio"]]}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, indent=1))
    print("indexed", sorted(data))
    return data


if __name__ == "__main__":
    c, _ = cli(__doc__)
    main(c)
