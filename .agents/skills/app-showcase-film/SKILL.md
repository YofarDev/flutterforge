---
name: app-showcase-film
description: Produce an app showcase video, portfolio film, demo, trailer or launch film with scripted live app footage, event-based editing, music and QA. Targets approximately two minutes at 1920×1080 and 60 fps. For raw recordings and store-specific previews, use the relevant capture or store workflow.
---

# App showcase film

Turns one of the owner's apps into a ~2-minute 1920×1080 / 60 fps film where every app frame is the
real app, captured live, with its own voice and sounds. The bar is the yofardev_ai film, summarised in
`references/editing.md`.

`S=~/.claude/skills/app-showcase-film` below.

## What is proven

| Part | Status |
|---|---|
| Capture: macOS window (`capture/macos.py`) | proven: yofardev_ai, comic_bubble, unrot |
| Capture: Android real phone (`capture/android.py`, scrcpy) | proven: who-made-this-movie, ridangul |
| Capture: web app, headless Chrome + HAR fixtures (`capture/web.md`) | proven: smarter-purple-tv |
| Capture: iOS simulator, Flutter (`capture/ios_sim.py`) | proven: la-cabine |
| Capture: Flutter web | UNTESTED |
| Harness: Flutter integration_test, Playwright (web) | proven |
| Pipeline: sync, run audio, events, score (`storybook`), mix, render, stills, `check_take`, `check_film` | proven |
| Score style `gayageum` | used once (ridangul); re-judge on the next fitting film |
| `readcheck`, `beatgrid` on a real drop-in | proven: la-cabine |
| Edit rules, motion toolbox, outside motion, editable timeline | UNTESTED (`references/editing.md`) |

UNTESTED items are followed like the rest, but Retro (phase 9) must settle each one used: held, changed
or dropped, and this table updated.

## Read first, write as you go

1. **Before anything:** read `$S/LESSONS.md` (open lessons) and `$S/TOOLS.md` in full. They are what
   past films paid for. `$S/LESSONS-archive.md` holds the lessons already turned into checks, defaults
   and guides: open it only when one of those looks wrong.
2. **The moment a problem is solved** (not at the end: a compaction can lose it): add or update a lesson
   in `LESSONS.md` (format in its header; a repeat gets another `seen:` line), and a row in `TOOLS.md`
   when a tool was tried, kept or dropped. Run `uv run python -I $S/scripts/lint_memory.py`.
3. A lesson with two `seen:` lines is **promoted** into the machinery (a preflight line below, a check in
   `qa/`, a template default or a capture/harness guide), marked `promoted: <where>` and moved to the
   archive. The linter fails otherwise. Prefer a check or a default over a preflight line: a script runs
   every time, a line has to be read.

## Never

- Fake the app: no UI redrawn in Remotion, no mockups or stills passed off as live footage. Overlays,
  callouts and framing around the real app are fine, and so are non-app beats (title / end cards, a
  diagram of how the system works) made with another tool and imported as clips.
- A real LLM, network or paid API call inside the capture harness. Scripts and canned responses only:
  takes must be repeatable and free.
- Commit captures, raw media, HAR fixtures or generated music to the app repo (`film/work/`, `film/out/`,
  `music/stems/`, `music/*.wav` are git-ignored). The web encode and a poster may be committed, with the
  owner's yes.
- Record before the owner approved the story outline (Gate 1).
- Push, publish the video, or delete captures without the owner's yes.

## Phases

### 0 · Scope and recon

If the request could mean something smaller ("a demo video", "a quick video"), say what this makes (a
~2-minute produced film, a capture harness added to the app, a long capture session on a free display) and confirm
before going on. A store preview video or a raw screen recording is another job.

Read the memory (above). Read the app: README, agent docs (AGENTS.md / CLAUDE.md), the features worth
showing, the platforms it builds for, its design system (colours, fonts), its own sounds and voice. Pick
the capture backend from the proven ones (table above; guides in `$S/capture/`).

### 1 · Pitch → GATE 1

Scaffold: `$S/scripts/new_film.sh <app_repo> --app <name>` (creates `<app>/film/`: film.json, PLAN.md,
README.md, .gitignore, music/, video/ = the Remotion template). In `film/PLAN.md` describe the audience,
benefit, a real action in the first three seconds, early proof, narrative peak, ending and call to action.
Fill the art direction table (type, palette, lighting, framing, motion and sound). Include a beat sheet
in bars (96 BPM → 1 bar = 2.5 s = 150 frames), shot list (one harness run per row, the events
each cut hangs on), the backend and why, the music section → role map. **Stop and ask the owner.
Nothing is recorded until yes.**

Before the first change to the skill's memory, save the existing Git state once with
`uv run python -I "$S/scripts/retro.py" film/work/retro-before.json`. Keep it through the retro.

### 2 · Harness

Add a capture harness to the app, on a branch, following `$S/harness/flutter.md` (web: `capture/web.md`;
other stacks: same contract, write a guide when first needed) and `$S/harness/timeline.schema.json`. It
stays in the app after the film (merged to main) so re-shoots are one command; it must pass the app's own
tests and architecture rules. The harness's scripted content uses demo data only: no real names, emails,
accounts or tokens on screen.

Fill film.json (`contentSize`, `capture.harness` with `{tag} {run} {x} {y} {w} {h} {wh} {out} {repo}`
placeholders, `capture.screenDevice`, `displayX`, `displayWidth`, and, in recording pixels,
`recordSize`, `displayOrigin`, `grabPxr`; Retina and mobile recordings are not 1×, see the backend
guide). Set `keepEvents` to the event types your harness logs. The harness writes the layout in
harness/flutter.md (`<cap>/<tag>/wow/<run>/`); anything else reads as "no timeline".

### 3 · Capture

Run `$S/pipeline/build.sh --film film doctor` to check dependencies, the configured harness and audio
assets. See the generated film README for SoundFont setup. Run the preflight below. Then one test take and look at the `.mov` yourself. Then every take:
`$S/capture/macos.sh --film film <tag> [--run <script>] [-- extra defines]` (other backends: their guide).
Use a simple tag and an explicit run name when different. Each attempt goes under
`work/cap/.takes/<tag>/<id>/`. Only successful sync and QA replace `.active/<tag>.json`.
Failed attempts and previous versions remain available. Legacy single-take folders still work.
Each take ends with `qa/check_take.py`; a FAIL is re-shot at once. Unattended capture (owner away) is
fine after Gate 1: ask when the display is free.

### 4 · Sync and index · 5 · Edit · 6 · Score and mix · 7 · Render

All run from `$S/pipeline/build.sh --film film` (including the `render` alias, both refresh changed inputs):

| Step | Script | Notes |
|---|---|---|
| sync | `pipeline/sync.py` | finds the app rect + clock offset by matching the in-app grabs (±17 ms) → `work/clips/<tag>.mp4/.json` |
| run audio | `pipeline/runaudio.py` | voice WAVs at `start` events (`_fx.wav` wins), foley at its events |
| events | `pipeline/events.py` | → `video/src/data/events.json` (film.json `keepEvents`) |
| edit | `film/video` (Remotion 4.0.541) | scenes per section; every cut from events in `plans.ts`; sections round to bars in `sections.ts` (`role` picks the music); look in `lib/theme.ts` (+ scene accents in `lib/consts.ts`); clips freeze before a recording ends. Craft rules: `references/editing.md` |
| score | `music/compose.py` + `music/mix.py` | style from film.json (roles intro/hit/verse/verse2/groove/build/climax/breakdown/finale), seed from film.json; −16 LUFS. Drop-in tracks: `references/editing.md` |
| mix | `pipeline/mixfilm.py` | score ducked under voice, foley, beds (`bedsDir`), whoosh/boom/riser/shimmer hits from `audio.ts`, typing ticks, `sectionDb`; −14 LUFS |
| render | Remotion → mux → `qa/check_film.py` → `qa/readcheck.py` → web encode → `out/contact.jpg` | |
| stills | `build.sh --film film stills` | one frame mid-section → `out/stills/` + `out/stills.jpg` (~10 s); skips score, mix and full render |

Set `film.json` fields `hook`, `wordmark`, optional `brandSuffix` and `endLine`. The sample expects
a `demo` take. Adapt plans, scenes and audio regions to the approved shots. Use `voice: 0` for silent
regions. The build exports public settings (BPM, profile, aspect and branding) to Remotion.
Keep capture dimensions separate from the fixed 1080p60 output.

Run `build.sh --film film preview` for the 960×540 edit with mixed audio in `out/preview.mp4`.
Watch it muted, then with audio. Check the first result, pacing, transitions and sound cues as
described in `references/editing.md`. Preview never replaces final files.
Preview while editing: `cd film/video && npx remotion studio`. Look before every full render:
`build.sh --film film stills`, then read `out/stills.jpg` (and a single `out/stills/element-<frame>.jpeg`
at full size when a section looks off). A full render costs minutes; a stills pass about ten seconds.

### 8 · Review → GATE 2

`check_film` must pass (black/frozen frames, duration, −14 ± 0.5 LUFS, A/V length, silent voice regions),
and so must `readcheck` (reading time, placeholder detection and sample coverage). A missing or
failed check blocks delivery. Inspect `out/quality.json` for results and review sampled overlay
warnings (clipping, hidden text, safe margins, contrast and overlap). For older edits, merge the new
`lib/readable.tsx` and `lib/layout.ts`, expose WIDTH and HEIGHT from settings in consts.ts,
wrap Film in ReadClock, register held text with useReadable and install the template's pinned tsx.
Keep the film's custom scenes and theme. Review the footage manually using `out/contact.jpg`, and scrub the master (stills with `npx remotion still`, or ffmpeg
frames), for

- anything that is not the app over its window: a notification, a system prompt, another window;
- personal data: a real name, email, username in a path, a token, an account balance, another app's
  content. Any hit is a re-shoot or a re-edit, never a blur over live footage the owner has not approved.

Show the owner the master, contact sheet and quality report; fix and re-render on feedback (a timecode → the section
and the run event behind it).

A second language, once the first is approved: a folder `film/<lang>/` with its own film.json (`app`
`<name>-<lang>`, `lang`, `repoRoot` `../..`, translated `hook` / `endLine`, a locale define in the
harness) and relative links `video` and `music` to the first film's. Put the captions and their sizes
per `settings.lang` in `video/src/copy.ts`. Copy the takes without text, re-shoot the others, then
`build.sh --film film/<lang>`. One build at a time: they share video/src/data and public/clips.

Editable timeline for a hand finish in DaVinci Resolve / Premiere: only when the owner asks
(`references/editing.md`).

### 9 · Retro

1. Lessons: new ones and new `seen:` lines; promote anything at ≥ 2 and move it to the archive.
2. Tool verdicts in `TOOLS.md`.
3. Every UNTESTED item this film used (table at the top, `references/editing.md`, capture guides): held,
   changed or dropped. Update its label and the table.
4. Preflight: delete any line a script now checks (name the script in the lesson's `promoted:`). If the
   list passes 12 lines, propose to the owner which ones to turn into checks.
5. Run the memory linter and `$S/run_tests.sh`. Review each diff. Commit only the exact skill-relative
   files changed for this retro with `uv run python -I "$S/scripts/retro.py" film/work/retro-before.json --commit APP FILE...`.
   The helper excludes pre-existing edits, staged files and directory pathspecs. If a change cannot be
   isolated, leave it for review. Report `git -C "$S" status --short`.
6. Tell the owner what was learned and the size of `film/work/` (offer to delete it once the film is
   approved).

## Preflight (before the first take)

- [ ] Gate 1 passed (PLAN.md approved).
- [ ] The capture display (or phone / emulator / simulator) is free for the whole capture; the owner knows
      and is away or not using it.
- [ ] Notifications off for the capture: Focus / Do Not Disturb on the Mac (and on the phone for
      Android), for the whole capture.
- [ ] Screen Recording permission for the terminal; `screenDevice` checked with
      `ffmpeg -f avfoundation -list_devices true -i ""` and a test take.
- [ ] The harness makes zero network calls (it counts and fails on any).
- [ ] The harness keeps processed audio (`_fx.wav`) and logs visible-change events (walk-in done, not the
      request).
- [ ] Disk: ~1 GB per minute of macOS capture free under `film/work/`.
- [ ] The test take opened and looked at: right display, window alone, the app moving, sound files
      present, no system prompt or notification over the app (look at a contact sheet of the synced clip:
      QA does not see overlays).
- [ ] Right before the takes, one frame of the capture display grabbed and looked at
      (`ffmpeg -f avfoundation -i <screenDevice> -frames:v 1 x.png`): nothing where the window parks, no
      macOS privacy prompt (only the owner may click Allow).

## Files

- `LESSONS.md` (open), `LESSONS-archive.md` (promoted), `TOOLS.md`: the memory; `scripts/lint_memory.py`
  checks them
- `references/editing.md`: the bar, edit rules, motion toolbox, outside motion, music, editable timeline
- `pipeline/`: filmcfg (film.json), takes, prepare, sync, runaudio, events, mixfilm, beatgrid, build.py via build.sh
- `music/`: engine, styles (storybook, gayageum), compose, mix
- `capture/`: macos.py/.sh and android.py/.sh (proven), ios_sim.py/.sh + ios-sim.md (proven), web.md (proven headless)
- `harness/`: flutter.md, timeline.schema.json
- `qa/`: check_take.py, check_film.py, readcheck.py
- `templates/`: film/ (film.json, PLAN.md, README.md, .gitignore), remotion/
- `regress/yofardev.sh`: rebuilds the yofardev_ai film from its captures and compares (`compare.py`); run
  it after changing the pipeline or templates when the reference captures are available.
- `uv run --with numpy --with pillow --with soundfile python -I "$S/regress/smoke.py"` checks a
  synthetic preview, master, web copy, overlay timing and contact sheet without a device.
- `run_tests.sh`: the skill's pytest suite
