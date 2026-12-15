"""Fails text that does not stay on screen long enough to be read.

Renders every Nth frame of the film's edit with REMOTION_READCHECK=1 and times
the text the components report (video/src/lib/readable.tsx). Needs: hold ≥
1.5 s + one second per 15 characters (spaces not counted), CJK characters at
4.5 a second.

    uv run python -I qa/readcheck.py --film <dir>
Exit 0 pass, 1 text too short, 2 could not run (nothing reported).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from filmcfg import cli  # noqa: E402

STEP = 12  # frames between samples: 0.2 s at 60 fps
LINE = re.compile(r'READ (\{"f":\d+,"text":"(?:[^"\\]|\\.)*"\})')
CJK = re.compile(r"[぀-ヿ㐀-鿿가-힯]")


def required(text: str) -> float:
    cjk = len(CJK.findall(text))
    other = len("".join(CJK.sub("", text).split()))
    return 1.5 + cjk / 4.5 + other / 15


def parse(log: str) -> dict[str, set[int]]:
    seen: dict[str, set[int]] = {}
    for m in LINE.finditer(log):
        d = json.loads(m.group(1))
        seen.setdefault(d["text"], set()).add(d["f"])
    return seen


def holds(frames: set[int], step: int, fps: int) -> list[tuple[int, float]]:
    """(first frame, seconds) of each unbroken stretch of sampled frames."""
    runs: list[list[int]] = []
    for f in sorted(frames):
        if runs and f - runs[-1][-1] <= step:
            runs[-1].append(f)
        else:
            runs.append([f])
    # a stretch seen on n samples may have lasted almost n+1 steps
    return [(r[0], (r[-1] - r[0] + step) / fps) for r in runs]


def failures(seen: dict[str, set[int]], step: int, fps: int) -> list[str]:
    out = []
    for text, frames in seen.items():
        # the best showing counts: a text repeated briefly later is a reminder
        at, held = max(holds(frames, step, fps), key=lambda h: h[1])
        need = required(text)
        if held + 1e-9 < need:
            out.append((at, f"{at / fps:7.2f}s  held {held:.1f}s, needs {need:.1f}s  {text!r}"))
    return [line for _, line in sorted(out)]


def layout_errors(log, total):
    issues = {}
    samples = set()
    for item in re.findall(r'LAYOUT (\{"frame":\d+,"issue":"[^"]+"\})', log):
        data = json.loads(item)
        if data["issue"] == "sampled":
            samples.add(data["frame"])
        else:
            issues.setdefault(data["issue"], data["frame"])
    errors = []
    missing = set(range(0, total, STEP)) - samples
    if missing:
        errors.append(f"missing layout checks on {len(missing)} samples, first frame {min(missing)}")
    for issue, frame in issues.items():
        message = f"frame {frame}: {issue}"
        if issue == "placeholder":
            errors.append(message)
        else:
            print("warning:", message)
    return errors


def main() -> int:
    cfg, _ = cli(__doc__)
    edl = json.loads((cfg.work / "edl.json").read_text())
    total = sum(s["dur"] for s in edl["sections"])
    video = cfg.film_dir / "video"
    if not (video / "src" / "lib" / "readable.tsx").exists():
        print("readcheck: this film's template predates it (no src/lib/readable.tsx)")
        return 2
    with tempfile.TemporaryDirectory() as tmp:
        run = subprocess.run(
            ["npx", "--no-install", "remotion", "render", "Film", tmp,
             "--frames=" + ",".join(str(f) for f in range(0, total, STEP)),
             "--image-format=jpeg", "--jpeg-quality=20", "--scale=0.25", "--concurrency=6", "--log=verbose"],
            cwd=video, env={**os.environ, "REMOTION_READCHECK": "1"}, capture_output=True, text=True,
        )
    log = run.stdout + run.stderr
    if run.returncode != 0:
        print(log[-3000:])
        print("readcheck: render failed")
        return 2
    seen = parse(log)
    if not seen:
        print("readcheck: no text was reported")
        return 2
    bad = failures(seen, STEP, cfg.fps)
    layout = layout_errors(log, total)
    for issue in layout:
        print("FAIL", issue)
    for line in bad:
        print(line)
    print(f"readcheck: {len(seen) - len(bad)}/{len(seen)} texts stay long enough")
    return 1 if bad or layout else 0


if __name__ == "__main__":
    sys.exit(main())
