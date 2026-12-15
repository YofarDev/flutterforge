"""Compares a rebuilt film with the reference master (the regression gate).

    uv run --with numpy python -I regress/compare.py <master.mp4> <new.mp4> \
        --master-edl … --new-edl … --master-sections … --new-sections … --master-sync <clips/> --new-sync <clips/>

Pass: duration within one frame; edl.json and sections.json identical; each
take's sync offset within one frame; integrated loudness within 0.5 LU; mean
PSNR ≥ 35 dB over 20 evenly spaced frames.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qa"))
from check_film import loudness  # noqa: E402

FRAME = 1 / 60 + 1e-3


def _duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration",
                          "-of", "default=nw=1:nk=1", str(p)], capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def _frame(p: Path, t: float, w: int = 960, h: int = 540) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(p), "-frames:v", "1",
                          "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(h, w, 3).astype(np.float64)


def psnr(a: Path, b: Path, n: int = 20) -> float:
    dur = min(_duration(a), _duration(b))
    vals = []
    for k in range(n):
        t = dur * (k + 0.5) / n
        mse = ((_frame(a, t) - _frame(b, t)) ** 2).mean()
        vals.append(99.0 if mse == 0 else 10 * np.log10(255 ** 2 / mse))
    return float(np.mean(vals))


def compare(master: Path, new: Path, *, master_edl: Path, new_edl: Path, master_sections: Path,
            new_sections: Path, master_sync: Path, new_sync: Path) -> list[str]:
    errs: list[str] = []
    dm, dn = _duration(master), _duration(new)
    if abs(dm - dn) > FRAME:
        errs.append(f"duration {dn:.3f}s vs master {dm:.3f}s")
    if json.loads(Path(master_edl).read_text()) != json.loads(Path(new_edl).read_text()):
        errs.append("edl.json differs from the master's")
    if json.loads(Path(master_sections).read_text()) != json.loads(Path(new_sections).read_text()):
        errs.append("sections.json differs from the master's")
    for mj in sorted(Path(master_sync).glob("*.json")):
        nj = Path(new_sync) / mj.name
        if not nj.exists():
            errs.append(f"{mj.stem}: not synced in the rebuild")
            continue
        om, on = json.loads(mj.read_text())["offset"], json.loads(nj.read_text())["offset"]
        if abs(om - on) > FRAME:
            errs.append(f"{mj.stem}: sync offset {on:.4f}s vs master {om:.4f}s")
    lm, ln = loudness(master), loudness(new)
    if not abs(lm - ln) <= 0.5:
        errs.append(f"loudness {ln:.1f} vs master {lm:.1f} LUFS")
    p = psnr(master, new)
    if p < 35:
        errs.append(f"mean PSNR {p:.1f} dB < 35")
    print(f"duration {dn:.3f}/{dm:.3f}s, loudness {ln:.2f}/{lm:.2f} LUFS, PSNR {p:.1f} dB")
    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("master", type=Path)
    ap.add_argument("new", type=Path)
    for k in ("master-edl", "new-edl", "master-sections", "new-sections", "master-sync", "new-sync"):
        ap.add_argument("--" + k, type=Path, required=True)
    ns = ap.parse_args()
    errs = compare(ns.master, ns.new, master_edl=ns.master_edl, new_edl=ns.new_edl,
                   master_sections=ns.master_sections, new_sections=ns.new_sections,
                   master_sync=ns.master_sync, new_sync=ns.new_sync)
    for e in errs:
        print("FAIL", e)
    print("REGRESSION PASS" if not errs else "REGRESSION FAIL")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
