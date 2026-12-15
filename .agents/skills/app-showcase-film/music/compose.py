"""Composes the film's score from the edit's bar map, <film>/music/sections.json
(printed by the Remotion project's scripts/sections.ts): one MIDI + one WAV
stem per instrument group in <film>/music/stems/, rendered by fluidsynth.

    uv run --with pretty_midi --with numpy python -I music/compose.py --film <dir>

Style, tempo and seed come from film.json (musicStyle, bpm, seed).
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))

import engine  # noqa: E402
import styles  # noqa: E402
from filmcfg import FilmConfig, cli  # noqa: E402


def main(cfg: FilmConfig) -> list[Path]:
    if cfg.music_style == "dropin":
        raise SystemExit("musicStyle is dropin: the score is the owner's music/score.wav")
    sections = json.loads((cfg.film_dir / "music" / "sections.json").read_text())
    eng = engine.Engine(cfg.bpm, random.Random(cfg.seed))
    stems = styles.get(cfg.music_style).build(sections, eng)
    sf = engine.ensure_soundfont(cfg.soundfont)
    out = [engine.render(pm, name, cfg.film_dir / "music" / "stems", sf) for name, pm in stems.items()]
    for w in out:
        print("rendered", w)
    return out


if __name__ == "__main__":
    c, _ = cli(__doc__)
    main(c)
