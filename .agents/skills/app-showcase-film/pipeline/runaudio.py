"""Rebuilds a run's sound on its timeline (ms 0 = the harness clock start):
the TTS sentence WAVs at their playback `start` events (a sentence's
processed `NN_fx.wav`, when the harness kept one, wins over the dry file),
and the app's foley at the logged times. Writes <clips>/<TAG>_voice.wav and
<TAG>_foley.wav (48 kHz stereo float).

    uv run --with numpy --with soundfile --with scipy python -I pipeline/runaudio.py --film <dir> <TAG>
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

import sys as _sys

_sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I drops it
from filmcfg import FilmConfig, cli
from sync import run_dir_of

SR = 48000


def load(path: Path) -> np.ndarray:
    a, sr = sf.read(path, dtype="float32", always_2d=True)
    if sr != SR:
        g = np.gcd(sr, SR)
        a = resample_poly(a, SR // g, sr // g, axis=0).astype(np.float32)
    if a.shape[1] == 1:
        a = np.repeat(a, 2, axis=1)
    return a


def place(track: np.ndarray, clip: np.ndarray, ms: float, gain: float = 1.0) -> None:
    i = int(round(ms / 1000 * SR))
    if i < 0:
        clip, i = clip[-i:], 0
    n = min(len(clip), len(track) - i)
    if n > 0:
        track[i:i + n] += clip[:n] * gain


def sentence_file(run_dir: Path, logged: str) -> Path:
    """The logged path, or the same file name inside the run's audio/ (the
    capture may have moved since the timeline was written)."""
    f = Path(logged)
    local = run_dir / "audio" / f.name
    if local.exists() or not f.exists():
        f = local
    fx = f.with_name(f.stem + "_fx.wav")
    return fx if fx.exists() else f


def main(cfg: FilmConfig, tag: str) -> list[tuple]:
    cfg.clips.mkdir(parents=True, exist_ok=True)
    run_dir = run_dir_of(cfg, tag)
    tl = json.loads((run_dir / "timeline.json").read_text())
    clip = cfg.clips / f"{tag}.json"
    duration = json.loads(clip.read_text())["duration"] if clip.exists() else 0
    last = max((x["ms"] for key in ("samples", "events", "frames") for x in tl[key]), default=0)
    dur = max(last / 1000, duration) + 4
    voice = np.zeros((int(dur * SR), 2), dtype=np.float32)
    foley = np.zeros_like(voice)
    starts = [e for e in tl["events"] if e["type"] == "start"]
    audio = tl["audio"]
    if len(starts) != len(audio):
        print(f"warning: {len(starts)} starts for {len(audio)} sentences")
    log = []
    for e, a in zip(starts, audio):
        clip = load(sentence_file(run_dir, a["file"]))
        place(voice, clip, e["ms"])
        log.append((e["ms"], round(len(clip) / SR, 2), a["text"]))
    for e in tl["events"]:
        if e["type"] == "foley":
            p = cfg.repo_root / e["file"]
            if p.exists():
                place(foley, load(p), e["ms"], 0.8)
    sf.write(cfg.clips / f"{tag}_voice.wav", voice, SR, subtype="FLOAT")
    sf.write(cfg.clips / f"{tag}_foley.wav", foley, SR, subtype="FLOAT")
    for row in log:
        print(*row)
    return log


if __name__ == "__main__":
    c, ns = cli(__doc__, ("tag",))
    main(c, ns.tag)
