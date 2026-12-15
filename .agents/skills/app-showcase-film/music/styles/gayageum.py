"""Gayageum: the storybook cue re-voiced for a Korean-themed app (first used by
the Ridangul film). Same roles, chords and arrangement as `storybook`, but:

- the melodic leads (flute, clarinet, celesta arps) are a plucked koto, the
  General MIDI stand-in for a gayageum;
- every melody is folded onto the pyeongjo pentatonic on D (D E G A B):
  F# -> E, C# -> D, so the tunes sit on the same five notes as the app's own
  combo-ladder plucks (tools/audio/sfx.py in the Ridangul repo);
- the intro opens on that ladder (D5 E5 G5 A5 B5), rising.

Chords stay D major: pentatonic lines over them read bright, not modal.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_SRC = Path(__file__).with_name("storybook.py")
_spec = importlib.util.spec_from_file_location("styles._storybook_for_gayageum", _SRC)
_sb = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _sb
_spec.loader.exec_module(_sb)

KOTO = 107  # GM "Koto" (0-based program)
_FOLD = {"F#": "E", "C#": "D"}


def _fold(note: str) -> str:
    for src, dst in _FOLD.items():
        if note.startswith(src):
            octave = note[len(src):]
            return f"{dst}{octave}"
    return note


def _fold_bars(bars: dict) -> dict:
    return {k: [(b, _fold(n), d) for (b, n, d) in line] for k, line in bars.items()}


_sb.FLUTE = KOTO
_sb.CLARINET = KOTO
_sb.CELESTA = KOTO
_sb.THEME = _fold_bars(_sb.THEME)
_sb.THEME2 = _fold_bars(_sb.THEME2)
_sb.INTRO = [[(b, _fold(n)) for (b, n) in line] for line in _sb.INTRO]
# The app's five-pluck ladder opens the film.
_sb.INTRO[0] = [(0, "D5"), (0.5, "E5"), (1, "G5"), (1.5, "A5"), (2, "B5"), (3, "A5"), (3.5, "D6")]

ROLE_OF = _sb.ROLE_OF
TAIL = _sb.TAIL


def build(sections: list[dict], eng) -> dict:
    return _sb.build(sections, eng)
