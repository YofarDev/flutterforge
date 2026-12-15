"""Builds a tiny synthetic capture take in the layout the harness writes:

    <cap>/<tag>.mov            the screen recording (record_size, 60 fps)
    <cap>/<tag>.recstart       epoch ms when the recording's frame 0 was taken
    <cap>/<tag>/wow/<tag>/timeline.json, frames/NNNN.rgba, audio/NN.wav

The app content is a scrolling noise texture (so every frame is distinct)
drawn at `rect` (x, y in recording px); grabs are the content scaled by pxr.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
from PIL import Image

FPS = 60


def content_frame(k: int, w: int, h: int) -> np.ndarray:
    rng = np.random.default_rng(1234)
    tex = rng.integers(0, 256, size=(h * 2, w), dtype=np.uint8)
    tex = np.asarray(Image.fromarray(tex).resize((w // 4, h // 2), Image.BILINEAR).resize((w, h * 2), Image.BILINEAR))
    off = (k * 3) % h
    return tex[off:off + h]


def make_take(cap: Path, tag: str, *, offset_ms: int, rect: tuple[int, int, int, int],
              record_size: tuple[int, int] = (640, 360), pxr: float = 0.25,
              run_s: float = 4.0, record_s: float | None = None, n_grabs: int = 14,
              blank_from_s: float | None = None, freeze_from_s: float | None = None, voice_effect: str | None = None,
              starts: int = 2, sentences: int = 2, write_fx: bool | None = None,
              audio_dir_moved: bool = False, ffmpeg_log: str = "", dark: bool = False,
              ext: str = "mov", extra_run: bool = False) -> Path:
    """offset_ms: recording time of the run's clock 0 (ms after recstart)."""
    cap.mkdir(parents=True, exist_ok=True)
    x, y, cw, ch = rect
    rw, rh = record_size
    rec_s = record_s if record_s is not None else offset_ms / 1000 + run_s + 0.5
    n_rec = int(rec_s * FPS)
    run_dir = cap / tag / "wow" / tag
    (run_dir / "frames").mkdir(parents=True, exist_ok=True)
    (run_dir / "audio").mkdir(parents=True, exist_ok=True)
    gw, gh = int(cw * pxr), int(ch * pxr)

    proc = subprocess.Popen(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray",
         "-s", f"{rw}x{rh}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "10",
         "-pix_fmt", "yuv420p", "-g", "30", str(cap / f"{tag}.{ext}")], stdin=subprocess.PIPE)
    for f in range(n_rec):
        canvas = np.full((rh, rw), 40, dtype=np.uint8)
        run_ms = f * 1000 / FPS - offset_ms
        k = int(round(run_ms * FPS / 1000))
        if freeze_from_s is not None and f / FPS >= freeze_from_s:
            k = int(round((freeze_from_s * 1000 - offset_ms) * FPS / 1000))
        blank = blank_from_s is not None and f / FPS >= blank_from_s
        if 0 <= run_ms <= run_s * 1000 and not blank:
            c = content_frame(k, cw, ch)
            canvas[y:y + ch, x:x + cw] = (c // 10) if dark else c
        elif blank:
            canvas[:] = 0
        proc.stdin.write(canvas.tobytes())
    proc.stdin.close()
    proc.wait()
    (cap / f"{tag}.ffmpeg.log").write_text(ffmpeg_log)

    rec_start = 1_700_000_000_000
    (cap / f"{tag}.recstart").write_text(f"{rec_start}\n")
    frames = []
    step = run_s * 1000 / (n_grabs + 1)
    for i in range(n_grabs):
        ms = int(round((i + 1) * step))
        k = int(round(ms * FPS / 1000))
        c = content_frame(k, cw, ch)
        g = Image.fromarray((c // 10) if dark else c).resize((gw, gh), Image.BILINEAR).convert("RGBA")
        (run_dir / "frames" / f"{i:04d}.rgba").write_bytes(g.tobytes())
        frames.append({"i": i, "ms": ms})

    sr = 24000
    audio = []
    elsewhere = Path("/nonexistent/moved/worktree") / tag
    for i in range(sentences):
        t = np.arange(int(0.4 * sr)) / sr
        sf.write(run_dir / "audio" / f"{i:02d}.wav", 0.3 * np.sin(2 * np.pi * 220 * t), sr)
        fx = write_fx if write_fx is not None else voice_effect not in (None, "none")
        if fx:
            sf.write(run_dir / "audio" / f"{i:02d}_fx.wav", 0.6 * np.sin(2 * np.pi * 880 * t), sr)
        f = (elsewhere if audio_dir_moved else run_dir) / "audio" / f"{i:02d}.wav"
        a = {"text": f"sentence {i}", "file": str(f)}
        if voice_effect is not None:
            a["voiceEffect"] = voice_effect
        audio.append(a)
    events = [{"ms": 100, "type": "typing"}, {"ms": 400, "type": "send"}, {"ms": 450, "type": "ignored"}]
    events += [{"ms": 800 + 900 * i, "type": "start"} for i in range(starts)]
    samples = [{"ms": int(m), "journey": "open" if 1500 <= m < 2000 else None, "phase": "idle"}
               for m in np.arange(40, run_s * 1000, 100)]
    tl = {"size": [gw, gh], "frames": frames, "samples": samples, "events": events,
          "audio": audio, "clockStartEpochMs": rec_start + offset_ms}
    (run_dir / "timeline.json").write_text(json.dumps(tl))
    if extra_run:  # a second, later run dir in the same tag (sorts after the first)
        other = cap / tag / "wow" / f"{tag}~old"
        (other / "frames").mkdir(parents=True, exist_ok=True)
        (other / "timeline.json").write_text(json.dumps({**tl, "audio": [{"text": "OTHER", "file": "x.wav"}]}))
    return run_dir


def film_dir(tmp: Path, *, content=(120, 200), record=(640, 360), origin=None, extra=None) -> Path:
    film = tmp / "film"
    film.mkdir(parents=True, exist_ok=True)
    data = {"app": "fixture", "contentSize": list(content), "recordSize": list(record)}
    if origin is not None:
        data["displayOrigin"] = list(origin)
    data.update(extra or {})
    (film / "film.json").write_text(json.dumps(data))
    return film
