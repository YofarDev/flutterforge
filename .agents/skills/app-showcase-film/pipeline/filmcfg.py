"""Loads and validates a film's settings, <app>/film/film.json.

Every pipeline, music, QA and capture script takes `--film <dir>` (plus the
optional `--work` / `--cap` overrides) and reads its paths and numbers from
the FilmConfig built here.
"""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

from takes import EXTS as RECORDING_EXTS, recording as recording_of

FPS = 60
OUTPUT_SIZE = (1920, 1080)
DEFAULT_SOUNDFONT = Path.home() / ".cache" / "app-showcase-film" / "sf" / "MuseScore_General.sf3"
MUSIC_STYLES = ("storybook", "gayageum", "dropin")
DEFAULT_KEEP = (
    "typing", "send", "start", "stop", "preroll", "caption", "gesture",
    "gestureDone", "poke", "gullPoke", "drag", "dragStart", "dragEnd",
    "sceneEvent", "journey", "dragPoint", "turn", "turnEnd", "foley", "presenceDone",
)


@dataclass(frozen=True)
class FilmConfig:
    app: str
    film_dir: Path
    repo_root: Path
    work: Path
    cap: Path
    clips: Path
    fps: int
    grab_pxr: float
    content_size: tuple[int, int]
    display_origin: tuple[int, int]
    record_size: tuple[int, int]
    keep_events: frozenset[str]
    bpm: float
    music_style: str
    seed: int
    soundfont: Path
    beds_dir: Path | None
    raw: dict


def _pair(data: dict, key: str, default=None) -> tuple[int, int]:
    v = data.get(key, default)
    if v is None:
        raise ValueError(f"film.json: missing {key} ([w, h])")
    if not (isinstance(v, (list, tuple)) and len(v) == 2):
        raise ValueError(f"film.json: {key} must be [w, h], got {v!r}")
    return int(v[0]), int(v[1])


def load(film_dir: Path, work: Path | None = None, cap: Path | None = None) -> FilmConfig:
    film_dir = Path(film_dir).resolve()
    data = json.loads((film_dir / "film.json").read_text())
    if "app" not in data:
        raise ValueError("film.json: missing app (the app's short name)")
    if not isinstance(data["app"], str) or not data["app"].strip() or any(
            x in data["app"] for x in ("/", "\\", "\n", "\r", "\0")):
        raise ValueError("invalid film.json app name")
    if data.get("fps", FPS) != FPS or tuple(data.get("outputSize", OUTPUT_SIZE)) != OUTPUT_SIZE:
        raise ValueError("showcase profile requires 1920x1080 at 60 fps")
    bpm = float(data.get("bpm", 96))
    if not math.isfinite(bpm) or bpm <= 0 or min(_pair(data, "clipAspect", [9, 16])) <= 0:
        raise ValueError("invalid bpm or clipAspect")
    content = _pair(data, "contentSize")
    record = _pair(data, "recordSize", OUTPUT_SIZE)
    if min(*record, *content) <= 0 or not 0 < float(data.get("grabPxr", 0.25)) <= 1:
        raise ValueError("invalid recording dimensions or grabPxr")
    # where the content's top-left lands in the recording; default: centred
    # horizontally, under the menu (25) and title (28) bars
    origin = _pair(data, "displayOrigin", [(record[0] - content[0]) // 2, 60])
    style = data.get("musicStyle", "storybook")
    if style not in MUSIC_STYLES:
        raise ValueError(f"film.json: musicStyle must be one of {MUSIC_STYLES}, got {style!r}")
    repo = (film_dir / data.get("repoRoot", "..")).resolve()
    work_dir = Path(work).resolve() if work else film_dir / "work"
    beds = data.get("bedsDir")
    return FilmConfig(
        app=data["app"],
        film_dir=film_dir,
        repo_root=repo,
        work=work_dir,
        cap=Path(cap).resolve() if cap else work_dir / "cap",
        clips=work_dir / "clips",
        fps=FPS,
        grab_pxr=float(data.get("grabPxr", 0.25)),
        content_size=content,
        display_origin=origin,
        record_size=record,
        keep_events=frozenset(data.get("keepEvents", DEFAULT_KEEP)),
        bpm=bpm,
        music_style=style,
        seed=int(data.get("seed", 7)),
        soundfont=(film_dir / Path(data["soundfont"]).expanduser()).resolve() if "soundfont" in data else DEFAULT_SOUNDFONT,
        beds_dir=(repo / beds) if beds else None,
        raw=data,
    )


def cli(description: str, positional: tuple[str, ...] = ()) -> tuple[FilmConfig, argparse.Namespace]:
    """Parses `--film <dir> [--work] [--cap]` plus positional args."""
    ap = argparse.ArgumentParser(description=description)
    ap.add_argument("--film", required=True, type=Path)
    ap.add_argument("--work", type=Path)
    ap.add_argument("--cap", type=Path)
    for p in positional:
        ap.add_argument(p, nargs="?" if p.startswith("opt_") else None)
    ns = ap.parse_args()
    return load(ns.film, ns.work, ns.cap), ns


def write_settings(cfg: FilmConfig):
    """Export only public design fields for Remotion. Never bundle capture settings."""
    data = cfg.raw
    settings = {"fps": cfg.fps, "bpm": cfg.bpm, "size": OUTPUT_SIZE,
                "aspect": data.get("clipAspect", [9, 16]), "wordmark": data.get("wordmark") or cfg.app,
                "lang": data.get("lang", "en"), "hook": data.get("hook", ""),
                "suffix": data.get("brandSuffix", ""), "endLine": data.get("endLine", "")}
    path = cfg.film_dir / "video/src/data/settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
