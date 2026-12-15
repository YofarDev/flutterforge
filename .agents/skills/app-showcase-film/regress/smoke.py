"""Local end-to-end render without hardware or a previous film.

uv run --with numpy --with pillow --with soundfile python -I regress/smoke.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests/fixtures"))
from make_take import make_take


def smoke(repo):
    app = "R&D"
    film = repo / "film"
    subprocess.run([ROOT / "scripts/new_film.sh", repo, "--app", app], check=True)
    config = film / "film.json"
    config.write_text(json.dumps({**json.loads(config.read_text()), "recordSize": [640, 360],
                                  "contentSize": [120, 200], "displayOrigin": [260, 80],
                                  "clipAspect": [3, 5], "hook": "Demo", "musicStyle": "dropin",
                                  "beatCheck": False}))
    make_take(film / "work/cap", "demo", offset_ms=800, rect=(260, 80, 120, 200))
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=7",
                    "-ar", "48000", "-ac", "2", film / "music/score.wav"], check=True)
    # A two-bar fixture with the template's actual opening, video and overlay instrumentation.
    src = film / "video/src"
    (src / "sections.ts").write_text("""
import { BAR } from "./lib/consts";
export const total = () => BAR * 2;
export const sections = () => [{ id: "cold", bars: 2, from: 0, dur: total(), startBar: 1 }];
""")
    (src / "audio.ts").write_text("""
import { demoPlan } from "./plans";
export const regions = () => demoPlan().segs.map(g => ({
  tag: g.tag, at: g.from, atMs: g.atMs, frames: g.dur, voice: 1, foley: 0
}));
export const hits = () => [];
""")
    cmd = [ROOT / "pipeline/build.sh", "--film", film]
    for mode in ("preview", "render"):
        subprocess.run([*cmd, mode], check=True)
    out = film / "out"
    assert (out / "preview.mp4").stat().st_size
    assert (film / f"{app}-film.mp4").stat().st_size
    assert (out / "contact.jpg").stat().st_size
    report = json.loads((out / "quality.json").read_text())
    assert report["status"] == "passed"
    assert not any("covered text" in line or "overflow" in line for line in report["warnings"])
    subprocess.run(["npm", "run", "lint"], cwd=film / "video", check=True)
    print("showcase smoke OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        smoke(Path(tmp))
