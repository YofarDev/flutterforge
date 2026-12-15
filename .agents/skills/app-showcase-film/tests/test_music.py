import json
import random
import shutil
from pathlib import Path

import numpy as np
import pyloudnorm as pyln
import pytest
import soundfile as sf

import compose
import engine
import filmcfg
import mix
from make_take import film_dir
from styles import storybook

FIX = Path(__file__).parent / "fixtures"


def dump(stems):
    return {name: [{"program": i.program, "drum": i.is_drum, "name": i.name,
                    "notes": [[n.pitch, round(n.start, 6), round(n.end, 6), n.velocity] for n in i.notes],
                    "cc": [[c.number, c.value, round(c.time, 6)] for c in i.control_changes]}
                   for i in pm.instruments] for name, pm in stems.items()}


def build(sections, seed=7):
    eng = engine.Engine(bpm=96, rng=random.Random(seed))
    return storybook.build(sections, eng)


def test_storybook_matches_reference():
    ref = json.loads((FIX / "storybook_reference.json").read_text())
    assert dump(build(ref["sections"])) == ref["stems"]


def test_storybook_deterministic():
    ref = json.loads((FIX / "storybook_reference.json").read_text())
    assert dump(build(ref["sections"], 3)) == dump(build(ref["sections"], 3))
    assert dump(build(ref["sections"], 3)) != dump(build(ref["sections"], 4))


def sections_of(*specs):
    out, start, frm = [], 1, 0
    for sid, bars in specs:
        out.append({"id": sid, "bars": bars, "from": frm, "dur": bars * 150, "startBar": start})
        start += bars
        frm += bars * 150
    return out


def test_unknown_section_id_falls_back():
    stems = build(sections_of(("intro", 2), ("demo", 4), ("finale", 4)))
    assert sum(len(i.notes) for pm in stems.values() for i in pm.instruments) > 0


def test_explicit_role_wins():
    a = sections_of(("cold", 4), ("x", 3))
    b = sections_of(("cold", 4), ("y", 3))
    b[1]["role"] = "climax"
    assert dump(build(a)) != dump(build(b))


def test_roles_optional():
    # a film without a title hit or a climax still composes
    stems = build(sections_of(("listen", 4), ("finale", 4)))
    assert stems["keys"].instruments


@pytest.mark.skipif(not shutil.which("fluidsynth") or not filmcfg.DEFAULT_SOUNDFONT.exists(),
                    reason="needs fluidsynth and the soundfont at ~/.cache/app-showcase-film/sf")
def test_compose_and_mix_length(tmp_path):
    film = film_dir(tmp_path)
    (film / "music").mkdir()
    (film / "music" / "sections.json").write_text(json.dumps(sections_of(("cold", 4), ("finale", 2))))
    cfg = filmcfg.load(film)
    wavs = compose.main(cfg)
    assert len(wavs) == 7
    out = mix.main(cfg)
    a, sr = sf.read(out)
    assert abs(len(a) / sr - (6 * 2.5 + 1.0)) < 0.5
    assert abs(pyln.Meter(sr).integrated_loudness(a) - (-16.0)) < 1.0
