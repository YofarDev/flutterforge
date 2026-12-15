"""The score engine: bar/beat time, chord lookups and voicings, humanised
MIDI stems, and the fluidsynth render. A style (music/styles/<name>.py) sets
`eng.chords` and `eng.prog` (one chord name per bar) and writes the notes.

One bar = 4 beats; at 96 BPM a bar is 2.5 s = 150 frames at 60 fps.
"""

from __future__ import annotations

import random
import subprocess
import urllib.request
from pathlib import Path

import pretty_midi

N = {"C": 0, "C#": 1, "D": 2, "D#": 3, "E": 4, "F": 5, "F#": 6, "G": 7,
     "G#": 8, "A": 9, "A#": 10, "B": 11}
SOUNDFONT_URL = "https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/MuseScore_General.sf3"


class Stem:
    """One instrument group, written to its own MIDI and rendered to its own WAV."""

    def __init__(self, eng: "Engine", name: str):
        self.eng = eng
        self.name = name
        self.pm = pretty_midi.PrettyMIDI(initial_tempo=eng.bpm)
        self.parts: dict = {}

    def inst(self, program, key=None, drum=False):
        key = key or (program, drum)
        if key not in self.parts:
            i = pretty_midi.Instrument(program=program, is_drum=drum, name=str(key))
            self.pm.instruments.append(i)
            self.parts[key] = i
        return self.parts[key]

    def note(self, program, pitch, start, dur, vel, key=None, drum=False, human=True):
        if human:
            start += self.eng.rng.uniform(-0.008, 0.008)
            vel += self.eng.rng.randint(-5, 5)
        vel = max(1, min(127, int(vel)))
        start = max(0.0, start)
        self.inst(program, key, drum).notes.append(
            pretty_midi.Note(vel, int(pitch), start, start + dur))

    def cc(self, program, number, value, time, key=None):
        self.inst(program, key).control_changes.append(
            pretty_midi.ControlChange(number, int(value), time))


class Engine:
    def __init__(self, bpm: int, rng: random.Random):
        self.bpm = bpm
        self.rng = rng
        self.beat = 60 / bpm
        self.bar = 4 * self.beat
        self.chords: dict[str, tuple[str, list[int]]] = {}
        self.prog: list[str] = []

    def stem(self, name: str) -> Stem:
        return Stem(self, name)

    def t(self, bar: int, beat: float = 0.0) -> float:
        """Seconds at a 1-indexed bar and a 0-indexed beat."""
        return (bar - 1) * self.bar + beat * self.beat

    def root(self, bar: int, octave: int) -> int:
        name, _ = self.chords[self.prog[bar - 1]]
        return 12 * (octave + 1) + N[name]

    def tones(self, bar: int, octave: int) -> list[int]:
        name, offs = self.chords[self.prog[bar - 1]]
        base = 12 * (octave + 1) + N[name]
        return [base + o for o in offs]

    def voiced(self, bar: int, low: int = 55, high: int = 74) -> list[int]:
        out = set()
        for p in self.tones(bar, 3):
            q = p
            while q < low:
                q += 12
            while q > high:
                q -= 12
            out.add(q)
        return sorted(out)

    @staticmethod
    def pn(name: str) -> int:
        return pretty_midi.note_name_to_number(name)


def ensure_soundfont(path: Path) -> Path:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        print(f"downloading the soundfont to {path}")
        urllib.request.urlretrieve(SOUNDFONT_URL, path)
    return path


def render(pm: pretty_midi.PrettyMIDI, name: str, stems_dir: Path, soundfont: Path) -> Path:
    stems_dir.mkdir(parents=True, exist_ok=True)
    mid, wav = stems_dir / f"{name}.mid", stems_dir / f"{name}.wav"
    pm.write(str(mid))
    subprocess.run(["fluidsynth", "-ni", "-R", "0", "-C", "0", "-g", "0.5", "-r", "48000",
                    "-F", str(wav), str(soundfont), str(mid)], check=True, capture_output=True)
    return wav
