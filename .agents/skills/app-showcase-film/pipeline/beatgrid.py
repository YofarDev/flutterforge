"""Checks a drop-in score against film.json's bpm.

Fits an evenly spaced grid to librosa's beat times (its single tempo number
can be off by 1–2 %), then compares tempo and phase with the edit's grid,
which starts on a beat at t = 0.

    uv run --with librosa --with numpy python -I pipeline/beatgrid.py --film <dir>
Exit 0 fine, 1 the edit would drift off the music, 2 no usable beat.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from filmcfg import cli  # noqa: E402

TOLERANCE = 0.002  # 0.2 %: a quarter second over two minutes


def fit_grid(beats: np.ndarray) -> tuple[float, float, float]:
    """Least-squares even grid: (bpm, first beat s, worst residual s)."""
    i = np.arange(len(beats))
    period, t0 = np.polyfit(i, beats, 1)
    return float(60 / period), float(t0), float(np.abs(beats - (t0 + i * period)).max())


def match_octave(measured: float, expected: float) -> float:
    """Trackers often report half or double the tempo."""
    return min((measured / 2, measured, measured * 2), key=lambda b: abs(b - expected))


def analyse(path: Path) -> np.ndarray:
    import librosa

    y, sr = librosa.load(path, sr=None, mono=True)
    _, beats = librosa.beat.beat_track(y=y, sr=sr, tightness=400, units="time")
    return np.asarray(beats, dtype=float)


def report(beats: np.ndarray, expected: float) -> tuple[int, list[str]]:
    if len(beats) < 8:
        return 2, [f"beatgrid: only {len(beats)} beats found: no usable grid"]
    raw, t0, worst = fit_grid(beats)
    bpm = match_octave(raw, expected)
    period = 60 / bpm
    phase = (t0 + period / 2) % period - period / 2  # beat offset from t = 0
    lines = [f"beatgrid: {bpm:.2f} BPM (film.json {expected:g}), beats offset {phase * 1000:+.0f} ms, "
             f"worst residual {worst * 1000:.0f} ms"]
    if worst > 0.06:
        lines.append("  the tempo is not steady: cut a steadier excerpt, or check the cuts by ear")
    code = 0
    if abs(bpm - expected) / expected > TOLERANCE:
        code = 1
        lines.append(f'  FAIL tempo: set "bpm": {bpm:.2f} in film.json')
    if abs(phase) > 0.034:
        code = 1
        cut = phase % period
        lines.append(f"  FAIL phase: trim the score by {cut:.3f}s so it starts on a beat "
                     f"(-af atrim=start={cut:.3f},asetpts=PTS-STARTPTS); pick the downbeat by ear")
    return code, lines


def main() -> int:
    cfg, _ = cli(__doc__)
    score = cfg.film_dir / "music" / "score.wav"
    code, lines = report(analyse(score), cfg.bpm)
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
