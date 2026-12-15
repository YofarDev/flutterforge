import json
import subprocess

import numpy as np
import pyloudnorm as pyln
import soundfile as sf

import check_film

SR = 48000


def make_film(tmp_path, *, secs=6.0, lufs=-14.0, black=None, silent=None, audio_secs=None):
    """testsrc2 video (moving), noise+tone audio at `lufs`; `black` = (t0, t1)
    blacks the picture; `silent` = (t0, t1) mutes the audio."""
    a_s = audio_secs if audio_secs is not None else secs
    t = np.arange(int(a_s * SR)) / SR
    rng = np.random.default_rng(1)
    a = 0.1 * np.sin(2 * np.pi * 220 * t) + 0.02 * rng.standard_normal(len(t))
    st = np.stack([a, a], 1)
    st = pyln.normalize.loudness(st, pyln.Meter(SR).integrated_loudness(st), lufs)
    if silent:
        st[int(silent[0] * SR):int(silent[1] * SR)] = 0
    wav = tmp_path / "a.wav"
    sf.write(wav, st, SR)
    vf = "null"
    if black:
        vf = f"drawbox=c=black:t=fill:enable='between(t,{black[0]},{black[1]})'"
    out = tmp_path / "film.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=640x360:r=60:d={secs}",
                    "-i", str(wav), "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-b:a", "192k", str(out)], check=True)
    return out


def edl(tmp_path, regions=()):
    p = tmp_path / "edl.json"
    p.write_text(json.dumps({"sections": [{"id": "a", "from": 0, "dur": 360}], "regions": list(regions), "hits": []}))
    return p


def test_film_ok(tmp_path):
    assert check_film.check(make_film(tmp_path), expected_s=6.0, edl=edl(tmp_path), size=(640, 360)) == []


def test_film_duration_off(tmp_path):
    errs = check_film.check(make_film(tmp_path), expected_s=5.5, edl=None)
    assert any("duration" in e for e in errs)


def test_film_black_gap(tmp_path):
    errs = check_film.check(make_film(tmp_path, black=(2.0, 3.0)), expected_s=6.0, edl=None)
    assert any("black" in e for e in errs)


def test_film_loudness_off(tmp_path):
    errs = check_film.check(make_film(tmp_path, lufs=-20.0), expected_s=6.0, edl=None)
    assert any("loudness" in e for e in errs)


def test_film_silent_voice_region(tmp_path):
    film = make_film(tmp_path, silent=(2.0, 4.0))
    e = edl(tmp_path, [{"tag": "t", "at": 120, "atMs": 0, "frames": 120, "voice": 1, "foley": 0}])
    errs = check_film.check(film, expected_s=6.0, edl=e)
    assert any("silent" in x for x in errs)


def test_film_av_gap(tmp_path):
    errs = check_film.check(make_film(tmp_path, audio_secs=5.0), expected_s=6.0, edl=None)
    assert any("audio" in e and "video" in e for e in errs)


def test_wrong_profile_fails_even_with_good_audio(tmp_path):
    film = make_film(tmp_path, secs=2)
    small = tmp_path / "small.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(film), "-vf", "scale=320:180,fps=30",
                    "-c:a", "copy", str(small)], check=True)
    errors = check_film.check(small, expected_s=2, edl=None)
    assert any("resolution" in e for e in errors)
    assert any("fps" in e for e in errors)
