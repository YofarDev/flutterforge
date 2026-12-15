import numpy as np
import soundfile as sf

import beatgrid


def grid(bpm, t0=0.0, n=40):
    return t0 + np.arange(n) * 60 / bpm


def test_fit_recovers_tempo_and_first_beat():
    bpm, t0, worst = beatgrid.fit_grid(grid(113.4, 0.2))
    assert round(bpm, 2) == 113.4 and round(t0, 3) == 0.2 and worst < 1e-6


def test_matching_grid_passes():
    assert beatgrid.report(grid(96), 96)[0] == 0


def test_one_percent_tempo_error_fails():
    code, lines = beatgrid.report(grid(113.4), 112.35)
    assert code == 1 and "113.40" in "\n".join(lines)


def test_double_time_is_not_an_error():
    assert beatgrid.report(grid(192), 96)[0] == 0


def test_offset_beats_fail_with_the_trim():
    code, lines = beatgrid.report(grid(96, 0.2), 96)
    assert code == 1 and "atrim=start=0.200" in "\n".join(lines)


def test_too_few_beats():
    assert beatgrid.report(grid(96, n=3), 96)[0] == 2


def test_analyses_a_click_track(tmp_path):
    sr = 22050
    y = np.zeros(sr * 20)
    click = np.sin(2 * np.pi * 1000 * np.arange(600) / sr) * np.exp(-np.arange(600) / 100)
    for t in grid(120, 0.5, 38):
        i = int(t * sr)
        y[i:i + 600] += click
    path = tmp_path / "click.wav"
    sf.write(path, y, sr)
    bpm, _, _ = beatgrid.fit_grid(beatgrid.analyse(path))
    assert abs(beatgrid.match_octave(bpm, 120) - 120) < 0.5
