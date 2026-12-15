"""The film's soundtrack: score + the app's own voice and foley (placed by the
edit's regions) + ambient beds + designed hits, ducked and mastered to
-14 LUFS. Writes <work>/soundtrack.wav.

    (cd <film>/video && npx -y tsx scripts/edl.ts > ../work/edl.json)
    uv run --with numpy --with soundfile --with scipy --with pedalboard \
        --with pyloudnorm python -I pipeline/mixfilm.py --film <dir>

Inputs: <work>/edl.json ({sections, regions, hits}), <film>/music/score.wav,
<clips>/<tag>_voice.wav / _foley.wav, <film>/video/src/data/events.json, and
the app's ambient beds (<bedsDir>/<bed>.wav). film.json `sectionDb` sets the
music level per section id (dB, default 0).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pyloudnorm as pyln
import soundfile as sf
from pedalboard import (Compressor, HighpassFilter, HighShelfFilter, Limiter,
                        LowpassFilter, Pedalboard, PeakFilter, Reverb)
from scipy.signal import butter, sosfilt

import sys as _sys

_sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I drops it
from filmcfg import FPS, FilmConfig, cli

SR = 48000
rng = np.random.default_rng(3)

def load(path):
    a, sr = sf.read(path, dtype="float32", always_2d=True)
    if sr != SR:
        from scipy.signal import resample_poly
        g = np.gcd(sr, SR)
        a = resample_poly(a, SR // g, sr // g, axis=0).astype(np.float32)
    if a.shape[1] == 1:
        a = np.repeat(a, 2, axis=1)
    return a


def at(frame):
    return int(round(frame / FPS * SR))


def place(track, clip, i, gain=1.0):
    if i < 0:
        clip, i = clip[-i:], 0
    n = min(len(clip), len(track) - i)
    if n > 0:
        track[i:i + n] += clip[:n] * gain


def ramp(n, fade):
    g = np.ones(n, dtype=np.float32)
    f = min(fade, n // 2)
    if f > 0:
        g[:f] = np.linspace(0, 1, f)
        g[-f:] = np.linspace(1, 0, f)
    return g[:, None]


# ---------------------------------------------------------------- designed sfx
def bandnoise(n, lo, hi):
    sos = butter(4, [lo, hi], btype="band", fs=SR, output="sos")
    return sosfilt(sos, rng.standard_normal(n)).astype(np.float32)


def whoosh(dur=0.9):
    n = int(dur * SR)
    t = np.linspace(0, 1, n)
    env = np.sin(np.pi * t) ** 2.2
    # a cutoff sweep: blend a low and a high band across the swell
    lo = bandnoise(n, 200, 900)
    hi = bandnoise(n, 1500, 6000)
    x = (lo * (1 - t) + hi * t * 0.6) * env
    pan = t
    out = np.stack([x * (1 - 0.5 * pan), x * (0.5 + 0.5 * pan)], axis=1)
    return out / (np.abs(out).max() + 1e-9) * 0.5


def boom(dur=3.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 52 * np.exp(-t * 0.35) + 30
    ph = 2 * np.pi * np.cumsum(f) / SR
    body = np.sin(ph) * np.exp(-t * 1.6)
    click = bandnoise(n, 60, 2500) * np.exp(-t * 40) * 0.6
    x = (body + click).astype(np.float32)
    out = np.stack([x, x], axis=1)
    return out / np.abs(out).max() * 0.8


def riser(dur=2.5):
    n = int(dur * SR)
    t = np.linspace(0, 1, n)
    env = t ** 2.4
    noise = bandnoise(n, 800, 9000) * env * 0.5
    f = 180 + 900 * t ** 2
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * env * 0.25
    x = (noise + tone).astype(np.float32)
    out = np.stack([x, np.roll(x, 240)], axis=1)
    return out / np.abs(out).max() * 0.55


def shimmer(dur=3.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = np.zeros(n, dtype=np.float32)
    for k, f in enumerate([1174.66, 1479.98, 1760.0, 2349.32, 2959.96, 3520.0]):
        d = k * 0.045
        tt = np.clip(t - d, 0, None)
        x += (np.sin(2 * np.pi * f * tt) * np.exp(-tt * 1.6) * (t >= d) * (0.9 ** k)).astype(np.float32)
    out = np.stack([x, x], axis=1)
    out = Pedalboard([Reverb(room_size=0.9, wet_level=0.5, dry_level=0.6)])(out.T, SR).T
    return out / np.abs(out).max() * 0.35


def pop(dur=0.16):
    """A bubble popping in: a quick upward pitch glide with a soft click."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 520 + 900 * (1 - np.exp(-t * 40))
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) * np.exp(-t * 26) + 0.25 * bandnoise(n, 2000, 6000) * np.exp(-t * 220)
    out = np.stack([x, x], axis=1)
    return out / np.abs(out).max() * 0.5


def tick():
    n = int(0.03 * SR)
    t = np.arange(n) / SR
    x = bandnoise(n, 1800, 7000) * np.exp(-t * 300)
    out = np.stack([x, x], axis=1)
    return out / np.abs(out).max() * 0.18




def main(cfg: FilmConfig) -> Path:
    global rng
    rng = np.random.default_rng(3)  # the same noise and ticks on every run
    sfx_bank = {"whoosh": whoosh(), "boom": boom(), "riser": riser(), "shimmer": shimmer(), "pop": pop()}
    bar_frames = round(4 * 60 / cfg.bpm * cfg.fps)
    edl = json.loads((cfg.work / "edl.json").read_text())
    total_frames = sum(s["dur"] for s in edl["sections"])
    n = at(total_frames) + SR
    score = load(cfg.film_dir / "music" / "score.wav")
    # LESSONS: drop-in score cut silent — a film once passed every check
    # with a silent score (its loudness came from the designed hits)
    if np.abs(score).max() < 10 ** (-50 / 20):
        raise SystemExit("music/score.wav is silent: check how it was cut (ffmpeg -ss after -i keeps the "
                         "source timestamps, so an afade out mutes everything after its end)")
    music = np.zeros((n, 2), dtype=np.float32)
    place(music, score, 0)
    section_db = cfg.raw.get("sectionDb", {})
    env = np.zeros(n, dtype=np.float32)
    for sct in edl["sections"]:
        a0, a1 = at(sct["from"]), at(sct["from"] + sct["dur"])
        env[a0:a1] = section_db.get(sct["id"], 0)
    env[at(total_frames):] = env[at(total_frames) - 1]
    k = int(0.6 * SR)  # 0.6 s glides between sections
    env = np.convolve(env, np.ones(k) / k, mode="same")
    music *= (10 ** (env / 20))[:, None]
    voice = np.zeros_like(music)
    foley = np.zeros_like(music)
    beds = np.zeros_like(music)
    sfx = np.zeros_like(music)

    ev_path = cfg.film_dir / "video" / "src" / "data" / "events.json"
    events = json.loads(ev_path.read_text()) if ev_path.exists() else {}
    cache = {}
    for r in edl["regions"]:
        tag = r["tag"]
        if tag not in cache:
            v = cfg.clips / f"{tag}_voice.wav"
            f = cfg.clips / f"{tag}_foley.wav"
            cache[tag] = (load(v) if v.exists() else None, load(f) if f.exists() else None)
        v, f = cache[tag]
        if r["at"] < 0 or r["atMs"] < 0 or r["frames"] <= 0 or r["at"] + r["frames"] > total_frames:
            raise SystemExit(f"invalid region for {tag}")
        if r["voice"] > 0 and v is None:
            raise SystemExit(f"missing voice stem for {tag}")
        # LESSONS: capture-time sync skipped the run audio
        if f is None and r.get("foley", 0) > 0:
            raise SystemExit(f"no run audio for {tag} ({tag}_foley.wav): run pipeline/runaudio.py --film <dir> {tag}")
        i0 = int(r["atMs"] / 1000 * SR)
        length = at(r["frames"])
        g = ramp(length, int(0.02 * SR))
        dst = at(r["at"])
        for src, track, gain in ((v, voice, r["voice"]), (f, foley, r["foley"])):
            if src is None or gain == 0:
                continue
            seg = src[max(0, i0):max(0, i0) + length]
            if track is voice:
                if len(seg) < length:
                    raise SystemExit(f"truncated voice stem for {tag}")
                rms = np.sqrt(np.mean(np.square(seg.astype(np.float64)))) * gain
                if not np.isfinite(rms) or rms < 10 ** (-45 / 20):
                    raise SystemExit(f"silent voice stem for {tag} at {r['atMs']} ms")
            place(track, seg * g[: len(seg)], dst, gain)
        if r.get("bed"):
            if cfg.beds_dir is None:
                raise SystemExit(f"region {tag} asks for bed {r['bed']!r} but film.json has no bedsDir")
            bed = load(cfg.beds_dir / f"{r['bed']}.wav")
            reps = int(np.ceil(length / len(bed))) + 1
            loop = np.tile(bed, (reps, 1))[:length]
            place(beds, loop * ramp(length, int(0.4 * SR)), dst, r["bedLevel"])
        # typing ticks: the user's keys between each typing and send
        evs = events.get(tag, {}).get("events", [])
        typings = [e["ms"] for e in evs if e["type"] == "typing"]
        sends = [e["ms"] for e in evs if e["type"] == "send"]
        spans = []
        for ty in typings:
            se = next((s for s in sends if s > ty), None)
            if se is not None:
                spans.append((ty + 380, se - 420, 82))
        # harnesses that type into a field log typeStart/typeEnd (+ text):
        # one tick per character
        starts = [e for e in evs if e["type"] == "typeStart"]
        ends = [e["ms"] for e in evs if e["type"] == "typeEnd"]
        for st in starts:
            en = next((x for x in ends if x > st["ms"]), None)
            if en is not None:
                chars = max(1, len(st.get("text") or "") )
                spans.append((st["ms"], en, max(40, (en - st["ms"]) / chars)))
        for a, b, step in spans:
            rate = r.get("rate", 1)
            for ms in np.arange(a, b, step):
                if r["atMs"] <= ms < r["atMs"] + r["frames"] / FPS * 1000 * rate:
                    j = dst + int((ms - r["atMs"]) / rate / 1000 * SR)
                    place(sfx, tick(), j, 0.5 + 0.3 * rng.random())

    for h in edl["hits"]:
        clip = sfx_bank[h["kind"]]
        start = at(h["at"])
        if h["kind"] == "riser":
            start -= len(clip)  # ends on the downbeat
            start += at(bar_frames)
        place(sfx, clip, start, h.get("gain", 1.0))

    # voice chain: clean + presence + a touch of room
    voice = Pedalboard([HighpassFilter(90), PeakFilter(3200, 2.0, 1.0), HighShelfFilter(9000, 1.0),
                        Compressor(threshold_db=-20, ratio=2.5, attack_ms=5, release_ms=120),
                        Reverb(room_size=0.25, wet_level=0.07, dry_level=0.95)])(voice.T, SR).T
    foley = Pedalboard([HighpassFilter(60), Reverb(room_size=0.3, wet_level=0.12, dry_level=0.9)])(foley.T, SR).T
    beds = Pedalboard([LowpassFilter(9000)])(beds.T, SR).T

    # duck the music under the voice (and a little under the beds)
    env = np.abs(voice).max(axis=1)
    win = int(0.02 * SR)
    env = np.sqrt(np.convolve(env ** 2, np.ones(win) / win, mode="same"))
    target = 1 - 0.58 * np.clip(env / 0.06, 0, 1)
    g = np.empty_like(target)
    att, rel = np.exp(-1 / (0.06 * SR)), np.exp(-1 / (0.45 * SR))
    y = 1.0
    for i in range(len(target)):
        x = target[i]
        c = att if x < y else rel
        y = c * y + (1 - c) * x
        g[i] = y
    music *= g[:, None]

    meter = pyln.Meter(SR)
    vl = meter.integrated_loudness(voice) if np.abs(voice).max() > 0 else -70
    print(f"voice {vl:.1f} LUFS (in-voice-regions)")

    mix = music * 1.0 + voice * 1.15 + foley * 0.9 + beds * 1.0 + sfx * 0.8
    mix = Pedalboard([Compressor(threshold_db=-18, ratio=1.6, attack_ms=20, release_ms=200)])(mix.T, SR).T
    lufs = meter.integrated_loudness(mix)
    mix *= 10 ** ((-14.0 - lufs) / 20)
    mix = Pedalboard([Limiter(threshold_db=-1.5, release_ms=100)])(mix.T, SR).T
    # The extra second is DSP padding. Master the exact samples that reach the muxer.
    mix = mix[: at(total_frames)]
    lufs = meter.integrated_loudness(mix)
    if not np.isfinite(lufs):
        raise SystemExit("silent or invalid final mix")
    mix *= 10 ** ((-14.0 - lufs) / 20)
    peak = np.abs(mix).max()
    if peak > 10 ** (-1.0 / 20):
        mix *= 10 ** (-1.0 / 20) / peak
    out = cfg.work / "soundtrack.wav"
    sf.write(out, mix, SR, subtype="PCM_24")
    print("soundtrack.wav", f"{meter.integrated_loudness(mix):.1f} LUFS",
          f"peak {20 * np.log10(np.abs(mix).max()):.1f} dBFS", f"{len(mix) / SR:.1f}s")
    return out


if __name__ == "__main__":
    c, _ = cli(__doc__)
    main(c)
