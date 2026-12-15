# Editing, music and the bar

Read before phase 5 (Edit). The pipeline steps are in SKILL.md; this file holds the craft rules, which
change more often. Items marked UNTESTED are enforced like the rest but have not been judged on a
finished film yet: Retro (SKILL.md phase 9) settles each one.

## The bar: the yofardev_ai film (2026-11)

The first film and the reference for quality (`~/development/Projects/Flutter/yofardev_ai/film/`,
README + PLAN; `regress/yofardev.sh` rebuilds it from its captures).

- 1920×1080, 60 fps, 122.5 s = 49 bars at 96 BPM (1 bar = 2.5 s = 150 frames).
- Concept in one line: "Most AI assistants live in a text box. This one has a home." One evening with
  the avatar, in the app's own look (ink `#16121D`, Fraunces + Manrope, per-scene accents).
- Every app frame is the real macOS app recorded live; the voice is the app's own on-device TTS through
  its production pipeline, so lips match by construction; replies, weather and news are scripted.
- Shape: cold open (4 bars) → title hit → it listens and talks → real tools acted out (typing at 1.8×) →
  dress-up montage → a journey → the world montage (climax) → under the hood (numbers, stack, real
  source scrolling) → goodnight, end card on the last chord.
- Music: original score built from the section map (soft intro, hit at 10 s, light groove, build, climax,
  short breakdown, resolve), −14 LUFS master, plus a Suno-style prompt in the README for a drop-in.

A new film does not copy this shape; it matches its finish: real footage only, cuts on events and bars,
one clear concept, sound that follows the picture.

## Before cutting

Use the approved PLAN.md as a brief. Put a real action or its result in the first three seconds.
Choose the angle and crop that make the benefit legible at thumbnail size. Use the app's typography,
accents, lighting and sounds to guide transitions. The example uses a phone. Choose window framing
for desktop and wide footage. Replace its repeated demo with an opening shot and a distinct payoff.

Run `build.sh --film film preview` for each substantial edit. Watch `out/preview.mp4` muted once.
Write down the benefit and the first moment it becomes clear. Then listen through the cuts, check the
voice against the action, and trim dead time. Scrub every layout warning at its reported frame. Check
contrast over motion, occlusion and clipping at full resolution, including in-app text and short overlays
between samples. Keep intentional exceptions with their timecodes in PLAN.md.

## Edit rules (UNTESTED on a film)

Pacing:
- Text stays on screen at least 1.5 s + one second per 15 characters (spaces not counted; CJK: per 4.5);
  `build.sh --film film readcheck` measures it on the render, and a full build runs it too.
- A key moment (a result, the wordmark) rests ≥ 1 s before the cut.
- Vary the pace: one clear acceleration, one held breath. Cuts land on beats, but not every beat does
  something.
- Whole-picture hits, at most 3 a film: a `Punch` (scale pop), a flash, or one impact shake that decays
  within ~0.3 s. Other beat accents move one element.
- Never a continuous handheld shake or wobble. Tilt only moves in and settles; read text straight on.

Sound (`audio.ts`, `sectionDb`):
- One real near-silence before the peak.
- At least twice, bring the next scene's sound in before its cut.

## Motion toolbox (`video/src/lib/`), all around real footage

| Need | Use |
|---|---|
| section hand-over other than the blur push | `TRANSITIONS` in `Film.tsx`: `wipe`, `iris`, `slide` |
| push / pan across a capture | `Camera` (keyframes) |
| hit on a tap or result | `Punch` |
| device arriving at an angle | `TiltIn` |
| hurry through waiting, slow on the result | `speedRamp()` + `<Segments fade={0}>` |

Use two or three of these a film, not all: one consistent grammar. A new text component calls
`useReadable` so readcheck sees it.

## Outside motion (UNTESTED)

Remotion stays the composer; a non-app beat (title card, a diagram of how the system works) may come
from any HTML animation tool as a clip. Render it to a 60 fps mp4 at its final size, put it in
`film/video/public/`, place it with `<Video>` in its section. For `stageshow`: step its virtual
clock (`window.__stageshow.clock.step()`, `kit/clock.ts`) once per frame in Playwright, screenshot the
stage, encode with ffmpeg; its own `scripts/film.mjs` only writes PNG checks. Never for app frames, and
not for a TV app's 10-foot UI (the kit has no TV frame; a cursor reads wrong there).

## Music

The composed score is the default (`music/compose.py`, style from film.json: `storybook`, or `gayageum`
for a Korean-themed app). Also write a Suno-style prompt matching `music/sections.json` into
`film/README.md` so the owner can drop in a track (`"musicStyle": "dropin"`, `music/score.wav`); never
wait on one. A drop-in is checked against the edit's grid before the render (`pipeline/beatgrid.py`:
tempo within 0.2 %, a beat at t = 0; tested on synthetic clicks only, UNTESTED on a film): set `bpm`
(decimals allowed) in film.json from what it prints, or `"beatCheck": false` for music with no beat.

## Editable timeline (optional, UNTESTED)

Only when the owner asks to finish by hand in DaVinci Resolve / Premiere. Follow the `remotion-render`
skill's `opentimeline.md`. In this pipeline: the synced clips (`<Video>` in `Clip.tsx`) become
native clips; cards, callouts and transitions become rendered ProRes fallbacks; the audio is not in
Remotion (renders are `--muted`), so the sound is `work/soundtrack.wav` from `mixfilm.py` as one stem.
Output to `out/otio/`, media localized beside the `.otio`. The film stays one command to rebuild; the
timeline is a fork the owner owns.
