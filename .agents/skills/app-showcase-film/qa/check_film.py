"""Final checks on a rendered film (the master).

    uv run --with numpy python -I qa/check_film.py <master.mp4> --expected <seconds> [--edl edl.json]

Fails (exit 1) on: a black run ≥ 0.5 s; a frozen run ≥ 3 s outside sections
marked `hold`; a duration off by more than one frame; integrated loudness
outside −14 ± 0.5 LUFS; audio and video streams of different lengths (> 1
frame); an EDL voice region whose audio is silent (< −45 dBFS RMS).
"""

from __future__ import annotations

import argparse
from fractions import Fraction
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from filmcfg import FPS, OUTPUT_SIZE

TARGET_LUFS = -14.0


def _stream_durations(path: Path, errs: list[str], size: tuple[int, int]) -> dict[str, float]:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration,width,height,avg_frame_rate,r_frame_rate",
                          "-of", "json", str(path)], capture_output=True, text=True, check=True)
    d: dict[str, float] = {}
    for s in json.loads(out.stdout)["streams"]:
        if s["codec_type"] == "video":
            if (s["width"], s["height"]) != size:
                errs.append(f"resolution {s['width']}x{s['height']}, expected {size[0]}x{size[1]}")
            for field in ("avg_frame_rate", "r_frame_rate"):
                if s[field] == "0/0" or Fraction(s[field]) != FPS:
                    errs.append(f"{field} {s[field]}, expected {FPS} fps")
        if "duration" in s:
            d[s["codec_type"]] = float(s["duration"])
    return d


def _ranges(path: Path, filt: str, key: str) -> list[tuple[float, float]]:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vf", filt, "-an",
                        "-f", "null", "-"], capture_output=True, text=True, check=True)
    starts = [float(v) for v in re.findall(rf"{key}_start:\s*([\d.]+)", r.stderr)]
    ends = [float(v) for v in re.findall(rf"{key}_end:\s*([\d.]+)", r.stderr)]
    ends += [float("inf")] * (len(starts) - len(ends))
    return list(zip(starts, ends))


def loudness(path: Path) -> float:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "ebur128",
                        "-f", "null", "-"], capture_output=True, text=True, check=True)
    m = re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else float("nan")


def _audio(path: Path, sr: int = 48000) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def check(master: Path, *, expected_s: float, edl: Path | None, size=OUTPUT_SIZE) -> list[str]:
    errs: list[str] = []
    one = 1 / FPS + 1e-3
    d = _stream_durations(master, errs, size)
    v, a = d.get("video", 0.0), d.get("audio", 0.0)
    if abs(v - expected_s) > one:
        errs.append(f"duration {v:.3f}s, expected {expected_s:.3f}s")
    if "audio" not in d:
        errs.append("no audio stream")
    elif abs(v - a) > one:
        errs.append(f"audio {a:.3f}s vs video {v:.3f}s")
    for s, e in _ranges(master, "blackdetect=d=0.5:pic_th=0.98:pix_th=0.03", "black"):
        errs.append(f"black frames {s:.2f}–{e:.2f}s")
    sections = json.loads(edl.read_text())["sections"] if edl else []
    holds = [(x["from"] / FPS, (x["from"] + x["dur"]) / FPS) for x in sections if x.get("hold")]
    for s, e in _ranges(master, "freezedetect=n=-60dB:d=3", "freeze"):
        if e == float("inf"):
            e = v
        if not any(h0 <= s and e <= h1 for h0, h1 in holds):
            errs.append(f"frozen picture {s:.2f}–{e:.2f}s")
    lufs = loudness(master)
    if not abs(lufs - TARGET_LUFS) <= 0.5:
        errs.append(f"loudness {lufs:.1f} LUFS, target {TARGET_LUFS} ± 0.5")
    if edl and "audio" in d:
        sr = 48000
        audio = _audio(master, sr)
        for r in json.loads(edl.read_text()).get("regions", []):
            if r.get("voice", 0) <= 0:
                continue
            i0, i1 = int(r["at"] / FPS * sr), int((r["at"] + r["frames"]) / FPS * sr)
            seg = audio[i0:i1]
            if i0 < 0 or i1 > len(audio) + sr / FPS or len(seg) == 0:
                errs.append(f"invalid voice region {r['tag']}")
                continue
            rms = 20 * np.log10(np.sqrt(np.mean(seg.astype(np.float64) ** 2)) + 1e-12)
            if rms < -45:
                errs.append(f"silent voice region {r['tag']} at {r['at'] / FPS:.2f}s ({rms:.0f} dBFS)")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("master", type=Path)
    ap.add_argument("--expected", type=float, required=True)
    ap.add_argument("--edl", type=Path)
    ns = ap.parse_args()
    errs = check(ns.master, expected_s=ns.expected, edl=ns.edl)
    for e in errs:
        print("FAIL", e)
    print("film OK" if not errs else f"{len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
