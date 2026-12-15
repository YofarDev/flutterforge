"""Checks one capture take right after it was recorded, so a bad take is
re-shot at once instead of being found in the edit.

    uv run --with numpy --with pillow python -I qa/check_take.py --film <dir> [--cap <dir>] (<tag>... | --all)

Fails (exit 1) on: no recording; an app view that is not contentSize (the
window's title bar is not film.json's titleBar); a recording that ends before the run;
blank (black) frames inside the app's rect during the run; the app frozen in
the recording while the in-app grabs still change; start events ≠ spoken
sentences; a sentence marked with a voiceEffect but no NN_fx.wav; an error in
the recorder's log. See LESSONS.md for where each check came from.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from filmcfg import FilmConfig, load, recording_of  # noqa: E402
import takes
from sync import locate, run_dir_of  # noqa: E402



def _probe_duration(mov: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(mov)], capture_output=True, text=True)
    try:
        return float(out.stdout.strip())
    except ValueError:
        return 0.0


def _detect(mov: Path, t0: float, dur: float, crop: tuple[int, int, int, int], filt: str, key: str):
    x, y, w, h = crop
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-ss", f"{max(0.0, t0):.3f}", "-i", str(mov),
                        "-t", f"{dur:.3f}", "-vf", f"crop={w}:{h}:{x}:{y},{filt}", "-an", "-f", "null", "-"],
                       capture_output=True, text=True, check=True)
    starts = [float(v) for v in re.findall(rf"{key}_start:\s*([\d.]+)", r.stderr)]
    ends = [float(v) for v in re.findall(rf"{key}_end:\s*([\d.]+)", r.stderr)]
    ends += [dur] * (len(starts) - len(ends))
    return list(zip(starts, ends))


def _frame_size(mov: Path) -> tuple[int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height", "-of", "csv=p=0", str(mov)], capture_output=True, text=True)
    w, h = out.stdout.strip().split(",")[:2]
    return int(w), int(h)


def _grab(run_dir: Path, i: int, size: tuple[int, int]) -> np.ndarray:
    d = (run_dir / "frames" / f"{i:04d}.rgba").read_bytes()
    return np.asarray(Image.frombytes("RGBA", size, d).convert("L"), dtype=np.float32)


def check(cfg: FilmConfig, tag: str) -> list[str]:
    cfg = takes.active(cfg, tag)
    errs: list[str] = []
    mov = recording_of(cfg, tag)
    try:
        run_dir = run_dir_of(cfg, tag)
        tl = json.loads((run_dir / "timeline.json").read_text())
    except (FileNotFoundError, IndexError) as e:
        return [f"{tag}: no timeline ({e})"]

    # the app's logical size against contentSize (LESSONS: title bar taller
    # than the default): a mismatch means the window's title bar is not the
    # height film.json assumes, and the grabs no longer fit contentSize
    view = tl.get("view")
    if view and (round(view[0]), round(view[1])) != tuple(cfg.content_size):
        tb = int(cfg.raw.get("capture", {}).get("titleBar", 28))
        errs.append(f"{tag}: the app view is {view[0]:.0f}x{view[1]:.0f} but film.json contentSize is "
                    f"{cfg.content_size[0]}x{cfg.content_size[1]}: on macOS set capture.titleBar to "
                    f"{tb + cfg.content_size[1] - round(view[1])} (window height minus view height)")

    # audio bookkeeping (independent of the picture)
    starts = sum(1 for e in tl["events"] if e["type"] == "start")
    if starts != len(tl["audio"]):
        errs.append(f"{tag}: {starts} start events for {len(tl['audio'])} sentences")
    for a in tl["audio"]:
        source = Path(a["file"])
        if not any(p.is_file() for p in (source, run_dir / "audio" / source.name,
                                        run_dir / "audio" / (source.stem + "_fx.wav"))):
            errs.append(f"{tag}: missing sentence audio {source.name}")
        fx = a.get("voiceEffect")
        if fx and fx != "none":
            name = Path(a["file"]).stem + "_fx.wav"
            if not (run_dir / "audio" / name).exists():
                errs.append(f"{tag}: sentence {a.get('text', '')!r} has voiceEffect {fx} but no {name}")
    log = cfg.cap / f"{tag}.ffmpeg.log"
    if log.exists() and re.search(r"error", log.read_text(), re.I):
        errs.append(f"{tag}: ffmpeg log reports an error: {log}")

    if not mov.exists() or _probe_duration(mov) <= 0.1:
        return errs + [f"{tag}: no recording ({mov})"]
    rec_dur = _probe_duration(mov)
    rec_start = int((cfg.cap / f"{tag}.recstart").read_text().strip())
    size = _frame_size(mov)
    if size != tuple(cfg.record_size):
        return errs + [f"{tag}: recording is {size[0]}x{size[1]} but film.json recordSize is "
                       f"{cfg.record_size[0]}x{cfg.record_size[1]} (Retina capture? set recordSize, displayOrigin "
                       "and grabPxr in recording pixels)"]
    clip_json = cfg.clips / f"{tag}.json"
    # a sync from before a re-shoot describes the old take: use it only if newer
    fresh = clip_json.exists() and clip_json.stat().st_mtime >= mov.stat().st_mtime
    synced = json.loads(clip_json.read_text()) if fresh else None
    t0 = synced["offset"] if synced else (tl["clockStartEpochMs"] - rec_start) / 1000
    last_ms = tl["samples"][-1]["ms"] if tl["samples"] else tl["frames"][-1]["ms"]
    run_end = t0 + last_ms / 1000
    if rec_dur < run_end:
        errs.append(f"{tag}: recording ends before run ({rec_dur:.2f}s < {run_end:.2f}s)")
    gw, gh = int(tl["size"][0]), int(tl["size"][1])
    k = 1 / cfg.grab_pxr
    not_found: str | None = None
    if synced:
        crop = tuple(synced["rect"])
    else:
        score, x0, y0, _ = locate(cfg, mov, run_dir, tl, t0)
        if score < 0.5:  # not found: check the parked spot; report the specific cause if one shows
            not_found = (f"{tag}: app not found in the recording (best match {score:.2f}): wrong display, "
                         "window covered or not parked, or a blank take")
            x0, y0 = cfg.display_origin[0] * cfg.grab_pxr, cfg.display_origin[1] * cfg.grab_pxr
        crop = (round(x0 * k), round(y0 * k), round(gw * k), round(gh * k))
    span = max(0.0, min(rec_dur, run_end) - t0)
    if span <= 0:
        return errs + ([not_found] if not_found else [])
    n_before = len(errs)

    for a, b in _detect(mov, t0, span, crop, "blackdetect=d=0.5:pic_th=0.90:pix_th=0.03", "black"):
        errs.append(f"{tag}: blank frames inside the app at run {a:.2f}–{b:.2f}s (display asleep or waking?)")

    # frozen picture while the app itself (its grabs) kept changing
    frames = tl["frames"]
    for a, b in _detect(mov, t0, span, crop, "freezedetect=n=0.003:d=2", "freeze"):
        inside = [f for f in frames if a * 1000 + 100 <= f["ms"] <= b * 1000 - 100]
        if len(inside) < 2:
            continue
        g0 = _grab(run_dir, inside[0]["i"], (gw, gh))
        g1 = _grab(run_dir, inside[-1]["i"], (gw, gh))
        if np.abs(g0 - g1).mean() > 3:
            errs.append(f"{tag}: recording frozen at run {a:.2f}–{b:.2f}s while the app kept changing "
                        "(window covered or display asleep?)")
    if not_found and len(errs) == n_before:
        errs.append(not_found)
    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--film", required=True, type=Path)
    ap.add_argument("--work", type=Path)
    ap.add_argument("--cap", type=Path)
    ap.add_argument("--all", action="store_true")
    ap.add_argument("tags", nargs="*")
    ns = ap.parse_args()
    cfg = load(ns.film, ns.work, ns.cap)
    tags = ns.tags or (takes.tags(cfg) if ns.all else [])
    if not tags:
        ap.error("give tags or --all")
    bad = 0
    for tag in tags:
        errs = check(cfg, tag)
        print(f"{tag}: {'OK' if not errs else 'FAIL'}")
        for e in errs:
            print("  " + e)
        bad += bool(errs)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
