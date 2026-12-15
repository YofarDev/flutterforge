"""Cuts a run's app content out of its screen recording, synced to the run's
timeline (ms 0 = the harness clock start).

    uv run --with numpy --with pillow python -I pipeline/sync.py --film <dir> <TAG>

Reads <cap>/<TAG>.mov (+ .recstart) and the run's timeline.json with its
sparse in-app grabs (PXR = grabPxr), finds the content rect and the recording
time of each grab by image matching, and writes <clips>/<TAG>.mp4 (content
only, 60 fps, timeline ms 0 at t = 0) plus <TAG>.json (offset, rect, fit).
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

import sys as _sys

_sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I drops it
import takes
from filmcfg import FilmConfig, cli, recording_of
from takes import run_dir as run_dir_of


def frames_at(cfg: FilmConfig, mov: Path, t0: float, dur: float, scale_w: int) -> np.ndarray:
    """Grey frames (float32) of the recording from t0, at fps, width scale_w."""
    rw, rh = cfg.record_size
    h = int(round(rh * scale_w / rw))
    # A variable-frame-rate recording (scrcpy) may hold no frame at all in a
    # 20 ms slice: read at least 0.5 s and keep the frames the caller asked for.
    want = max(1, int(round(dur * cfg.fps)))
    cmd = ["ffmpeg", "-loglevel", "error", "-ss", f"{t0:.3f}", "-i", str(mov),
           "-t", f"{max(dur, 0.5):.3f}", "-vf", f"fps={cfg.fps},scale={scale_w}:{h},format=gray",
           "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, dtype=np.uint8).reshape(-1, h, scale_w).astype(np.float32)
    return frames[:want] if dur < 0.5 else frames


def grab(run_dir: Path, i: int, size: tuple[int, int]) -> np.ndarray:
    w, h = size
    d = (run_dir / "frames" / f"{i:04d}.rgba").read_bytes()
    return np.asarray(Image.frombytes("RGBA", (w, h), d).convert("L"), dtype=np.float32)


def locate(cfg: FilmConfig, mov: Path, run_dir: Path, tl: dict, approx: float) -> tuple[float, int, int, dict]:
    """The app's content rect at grab scale: (score, x, y, probe grab). The
    window is parked at a known spot (displayOrigin); check it against several
    probe grabs, and search the whole frame only if it misses."""
    gw, gh = int(tl["size"][0]), int(tl["size"][1])
    frames = tl["frames"]
    small_w = int(round(cfg.record_size[0] * cfg.grab_pxr))  # the recording at grab scale

    def score_at(f, x, y, gz):
        p = f[y:y + gh, x:x + gw]
        if p.shape != (gh, gw) or p.std() < 1:
            return -1.0
        return float(((p - p.mean()) / p.std() * gz).mean())

    probes = [frames[int(len(frames) * q)] for q in (0.2, 0.35, 0.5, 0.65, 0.8)]
    exp = (int(cfg.display_origin[0] * cfg.grab_pxr), int(cfg.display_origin[1] * cfg.grab_pxr))
    best = (-1.0, exp[0], exp[1], probes[0])
    for pr in probes:
        g = grab(run_dir, pr["i"], (gw, gh))
        gz = (g - g.mean()) / (g.std() + 1e-6)
        for dt in (-0.3, 0.0, 0.3):
            fs = frames_at(cfg, mov, max(0, approx + pr["ms"] / 1000 + dt), 0.02, small_w)
            if len(fs) == 0:  # past the end of a short recording
                continue
            f = fs[0]
            H, W = f.shape
            for y in range(max(0, exp[1] - 3), min(H - gh, exp[1] + 3) + 1):
                for x in range(max(0, exp[0] - 3), min(W - gw, exp[0] + 3) + 1):
                    sc = score_at(f, x, y, gz)
                    if sc > best[0]:
                        best = (sc, x, y, pr)
    if best[0] < 0.75:  # not where expected: search the whole frame
        pr = probes[2]
        g = grab(run_dir, pr["i"], (gw, gh))
        gz = (g - g.mean()) / (g.std() + 1e-6)
        fs = frames_at(cfg, mov, max(0, approx + pr["ms"] / 1000), 0.02, small_w)
        if len(fs) == 0:  # a short recording: search at the first probe instead
            pr = probes[0]
            g = grab(run_dir, pr["i"], (gw, gh))
            gz = (g - g.mean()) / (g.std() + 1e-6)
            fs = frames_at(cfg, mov, max(0, approx + pr["ms"] / 1000), 0.02, small_w)
        f = fs[0] if len(fs) else np.zeros((1, 1), dtype=np.float32)
        H, W = f.shape
        for y in range(0, H - gh + 1):
            for x in range(0, W - gw + 1):
                sc = score_at(f, x, y, gz)
                if sc > best[0]:
                    best = (sc, x, y, pr)
        if best[0] < 0.75:
            print(f"warning: best rect score {best[0]:.2f} after a full search (is the app in the recording?)")
    return best


def main(cfg: FilmConfig, tag: str) -> dict:
    cfg = takes.active(cfg, tag)
    cfg.clips.mkdir(parents=True, exist_ok=True)
    mov = recording_of(cfg, tag)
    rec_start = int((cfg.cap / f"{tag}.recstart").read_text().strip())
    run_dir = run_dir_of(cfg, tag)
    tl = json.loads((run_dir / "timeline.json").read_text())
    gw, gh = int(tl["size"][0]), int(tl["size"][1])
    frames = tl["frames"]
    approx = (tl["clockStartEpochMs"] - rec_start) / 1000.0
    rw, rh = cfg.record_size
    k = 1 / cfg.grab_pxr  # recording px per grab px
    small_w = int(round(rw * cfg.grab_pxr))  # the recording at grab scale
    cw, ch = round(gw * k), round(gh * k)

    # 1) the content rect
    best = locate(cfg, mov, run_dir, tl, approx)
    _, x0, y0, mid = best
    t_mid = approx + mid["ms"] / 1000
    g = grab(run_dir, mid["i"], (gw, gh))
    print("coarse rect", round(x0 * k), round(y0 * k), "score", round(best[0], 3))

    # 2) refine at full scale: the rect's left/top within ±6 px
    cmd = ["ffmpeg", "-loglevel", "error", "-ss", f"{t_mid:.3f}", "-i", str(mov),
           "-frames:v", "1", "-vf", "format=gray", "-f", "rawvideo", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    ff = np.frombuffer(raw, dtype=np.uint8).reshape(rh, rw).astype(np.float32)
    gup = np.asarray(Image.fromarray(g.astype(np.uint8)).resize((cw, ch), Image.BILINEAR),
                     dtype=np.float32)
    gupz = (gup - gup.mean()) / gup.std()
    best2 = (-1e9, 0, 0)
    for dy in range(-6, 7):
        for dx in range(-6, 7):
            X, Y = round(x0 * k) + dx, round(y0 * k) + dy
            if X < 0 or Y < 0 or X + cw > rw or Y + ch > rh:
                continue
            p = ff[Y:Y + ch, X:X + cw]
            s = float(((p - p.mean()) / (p.std() + 1e-6) * gupz).mean())
            if s > best2[0]:
                best2 = (s, X, Y)
    _, X, Y = best2
    print("rect", X, Y, cw, ch, "score", round(best2[0], 3))

    # 3) time: each grab's best recording frame within ±1.2 s of the estimate
    sx, sy = X * cfg.grab_pxr, Y * cfg.grab_pxr
    offsets = []
    picks = frames[3:-3:max(1, len(frames) // 80)]
    span = int(round(2.4 * cfg.fps)) - 2  # ffmpeg may return a frame or two short
    total = np.zeros(span, dtype=np.float64)  # summed error per candidate offset
    used = 0
    for fr in picks:
        t_est = approx + fr["ms"] / 1000
        if t_est < 1.2:
            continue
        # read a little past the window: a VFR source (scrcpy) comes back a few frames short
        win = frames_at(cfg, mov, t_est - 1.2, 2.6, small_w)
        crop = win[:, int(round(sy)):int(round(sy)) + gh, int(round(sx)):int(round(sx)) + gw]
        if crop.shape[1] != gh or crop.shape[2] != gw or len(crop) < span:
            continue
        gg = grab(run_dir, fr["i"], (gw, gh))
        err = ((crop[:span] - gg[None]) ** 2).mean(axis=(1, 2))
        # every grab votes: its error curve, scaled to its own range (a static
        # screen gives a flat curve and so no say; a change gives a sharp dip)
        rng_ = float(err.max() - err.min())
        if rng_ > 1e-3:
            total += (err - err.min()) / rng_
            used += 1
        kk = int(np.argmin(err))
        # the old per-grab estimate, kept for the spread report
        if np.sort(err)[min(5, len(err) - 1)] >= err[kk] * 1.15:
            offsets.append(t_est - 1.2 + kk / cfg.fps - fr["ms"] / 1000)
    if used == 0:
        raise RuntimeError(f"{tag}: no grab matched the recording (blank or frozen take?)")
    # LESSONS: static UIs leave few distinct per-grab minima; the summed curve
    # of all grabs still has one sharp minimum at the true offset
    off = float(approx - 1.2 + int(np.argmin(total)) / cfg.fps)
    offs = np.array(offsets) if offsets else np.array([off])
    print(f"offset {off:.3f}s (approx {approx:.3f}), votes={used}, n={len(offs)}, "
          f"spread {np.percentile(offs, 75) - np.percentile(offs, 25):.3f}s")

    # 4) cut: from the clock start to the last sample, content only, optionally
    # cropped to clipAspect (e.g. [9, 16]: the window may be a few px off)
    aspect = cfg.raw.get("clipAspect")
    oh = ch - ch % 2
    ow = int(round(ch * aspect[0] / aspect[1] / 2) * 2) if aspect else cw - cw % 2
    ox = X + (cw - ow) // 2
    end_ms = tl["samples"][-1]["ms"] if tl["samples"] else frames[-1]["ms"]
    dur = end_ms / 1000 + 1.0
    out = cfg.clips / f"{tag}.mp4"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-ss", f"{off:.3f}", "-i", str(mov),
         "-t", f"{dur:.3f}", "-vf", f"crop={ow}:{oh}:{ox}:{Y},fps={cfg.fps},format=yuv420p",
         "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-g", "30",
         "-movflags", "+faststart", "-an", str(out)], check=True)
    # the recording may end before the run: the clip's real length is what the
    # edit may use (Clip freezes 1300 ms before it)
    real = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                 "-of", "default=nw=1:nk=1", str(out)], capture_output=True, text=True).stdout)
    if real < dur - 0.1:
        if real < end_ms / 1000:  # the 1 s pad may be missing; the run itself must not
            print(f"warning: recording shorter than the run: clip {real:.2f}s, "
                  f"run ends at {end_ms / 1000:.2f}s (re-shoot?)")
        dur = real
    res = {
        "offset": off, "approx": approx, "rect": [int(X), int(Y), int(cw), int(ch)],
        "n": len(offs), "offsets": [float(v) for v in offs.round(4)], "duration": float(dur),
        "run": str(run_dir),
    }
    (cfg.clips / f"{tag}.json").write_text(json.dumps(res, indent=1))
    print("wrote", out)
    return res


if __name__ == "__main__":
    c, ns = cli(__doc__, ("tag",))
    main(c, ns.tag)
