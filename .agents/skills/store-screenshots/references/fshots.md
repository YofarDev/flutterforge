# `fshots.sh` reference (scripted pipeline)

Loaded on demand from `SKILL.md`. `fshots` lives in FlutterForge and is not copied into
apps: run `<flutterforge>/scripts/fshots.sh <cmd>` from the app root (`--root DIR` from
elsewhere, `--config FILE` for another config, `-h` for flags). Each command prints only
`ERR`/`WARN` lines (`WARN` lines with `-v`; otherwise they are counted) and one final
`FSHOTS <cmd> ok|fail k=v…` line. Exit codes: 0 ok, 1 problems, 2 config, 3 simulator or emulator busy.

## Config: `store_shots.yaml` at the app root

The full, commented reference is the docstring at the top of `scripts/fshots.py`. It holds
the version, harness, extra dart-defines, shot ids and devices (each with its size, output
folder, promo json, and `simulator`/`udid` or `target`). Locales map each store locale to
the app's language code and a tier (see `app-store-aso`'s
`references/target-languages.md`, "Screenshot tiers"):

- **R:** real captures in that language.
- **C:** translated captions over the fallback locale's captures.
- **P:** a copy of the parent locale's set (`parent:`), e.g. en-GB from en-US.

Examples: comic_bubble (two devices, 9 R + 6 P), la_cabine (iPhone, 16 R + 6 P),
who_made_this_movie and unrot (iPhone, R + C).

### Caption gate for a Play-only promo

`copy-check` reads only `version`, `devices[*].promo`, `locales` and `copy`. The schema
still asks for `shots` and an `app` code per R/C locale; their values are unused here.
Keep this next to the Play promo, e.g. `docs/play-store/store_shots.yaml`:

```yaml
version: play
shots: [unused]
devices:
  phone: {size: [1080, 1920], folder: phone, promo: docs/play-store/promo/promo.json}
locales:              # every locale of the promo
  en-GB: {app: en, tier: R}
  fr-FR: {app: fr, tier: R}
copy: {sources: [en-GB, fr-FR]}
```

Run `fshots.sh --config docs/play-store/store_shots.yaml copy-check` (device paths are
relative to the app root).

### Android emulators

A device with `avd: <name>` (no `udid`) is an Android emulator that `capture` owns: it boots it
headless on port 5554, sets `wm size` to the device's `size` (and `wm density` to `density`,
optional), captures, resets both and kills it. Consecutive devices with the same `avd` share one
boot, so one tablet AVD serves the 7" and 10" sets:

```yaml
devices:
  tablet10: {avd: Tablet_API36, size: [1600, 2560], folder: tablet10, promo: ...}
  tablet7:  {avd: Tablet_API36, size: [1200, 1920], density: 320, folder: tablet7, promo: ...}
```

The emulator does not see the Mac's files. `capture` serves a bridge on the loopback and passes
`FSHOTS_BRIDGE`; the kit then writes each shot on the device and sends it. The harness reads
fixtures with `config.readRepo('integration_test/…')` (nothing outside that folder is served),
and calls `kit.deliver(file)` for any other file it writes in `outDir`. Needs the current kit
(`fshots.sh kit`) and `ANDROID_HOME` or the default SDK path.

`target: emulator-5554` still means an emulator you booted yourself.

### Foldable devices (iPhone Duo)

One simulator has both displays and an app runs on the one its pose shows, so give each
display its own device entry with the same `udid`, its own size, folder and promo
(`output.devices` takes a `WxH` canvas):

```yaml
devices:
  duo-outer: {simulator: "ASC Duo", udid: ..., size: [1398, 2034],
              folder: iphone-duo-outer, promo: assets/appstore/promo/promo-duo-outer.json}
  duo-inner: {simulator: "ASC Duo", udid: ..., size: [2007, 2853],
              folder: iphone-duo-inner, promo: assets/appstore/promo/promo-duo-inner.json}
```

`capture` sets the pose from `size` after each boot: the matching display, then portrait or
landscape (inner display only). It presses the Closed, Open and Rotate Right buttons of
Xcode's Device Hub, because neither `simctl` nor `devicectl` can fold a simulator, and checks
the result with `devicectl`. This needs:

- the Accessibility permission for the terminal (or app) that runs `fshots`;
- the Duo simulator in Device Hub's sidebar; `capture` opens Device Hub in the background.

List the outer display first: `capture` then keeps the simulator up and unfolds it for the
inner one, instead of booting twice. The boot is the slow, heavy part.

Do not copy the iPhone promo's `screens.*.crop` as is. The folded display has no top inset
(its camera and clock sit in a column on the right, left empty by the harness), so crop the
top at 0 and ignore the `statusbar` warnings of `qa`. Unfolded in portrait, the empty band
at the top is 246 px: crop 0.086.

If the pose cannot be set, `capture` stops for that device before running the harness and
says why. Simulator setup: `harness-lessons.md`, "Simulators". Sizes: `apple-sizes.md`.

## Commands

- `capture`: runs the harness per locale and device, one simulator at a time. It is
  resumable: a `.done` marker is written per locale and device; `--fresh` ignores them and
  `--shots a,b` redoes single shots. A watchdog kills a silent run, and the remaining
  locales are retried once. A simulator that does not boot within 5 minutes is restarted
  once, then reported. One whose UDID can no longer boot (runtime removed) is replaced by the
  available simulator of the same name; with none, capture stops and prints the `simctl create` command. Logs: `build/store_shots/logs/<device>/<code>.log`.
  - Every capture must match the device's `size`. A locale whose captures differ (wrong
    simulator, or a foldable in the other pose) fails with the file and both sizes. It gets
    no marker and no retry.
  - One capture at a time on the machine: a second `capture`, from any project, waits for
    the device slot (`~/.cache/flutterforge/devices.lock`, freed when its process ends).
  - Busy rule: `fshots` always shuts down the devices it booted, so any booted simulator,
    or an emulator no selected device names as its `target`, means another run (another
    session) or a leftover. `capture` exits 3 rather than share or shut it down.
    `--shutdown-others` shuts all of them down; see SKILL.md, "Devices", before passing it.
  - A device with `target: macos` (no `udid`) runs the harness on the desktop with an
    emulated phone surface; no simulator is touched.
- `render`: stages the captures and runs the generator for R and C locales, with up to 4
  browsers (`--workers`), redrawing only what changed since the last render. It installs
  `assets/appstore/<version>/<locale>/<folder>/NN-<slide>.png` for every locale without a QA
  error; the others keep their previous set and are named in `not_installed=`.
  - `--assets creative` (or `screenshots`) renders and installs only that group.
  - `--slides a,b` is a preview: nothing is installed; open the images beside `report=`.
  The promo's `creative_assets` go to `<version>/<locale>/creative/<asset>.png`. `diff` and
  `sheet` leave them out: look at `contact_creative.jpg` in the generator run.
- `copy-parents`: fills the P locales.
- `qa`: size, alpha, blank frames, shot count, missing locales, the status-bar band.
- `accept` / `diff` / `sheet`: perceptual diff against the accepted baseline
  (`assets/appstore/<version>/accepted.json`, falling back to the newest other version).
  `sheet` makes a small JPEG of the changed shots only (`build/store_shots/sheet.jpg`).
  `accept` records whatever is rendered now: it checks nothing.
- `copy-check`: the caption gate (SKILL.md, "Caption translation").
- `kit`: copies `kit/store_kit.dart` to `integration_test/support/store_kit.dart`;
  `kit --check` reports drift.
- `status`: what is captured, rendered and accepted.
- `refresh`: capture → render → copy-parents → qa → diff → sheet. With no accepted version
  it skips diff and produces a full sheet for manual review before the first `accept`.
  Locales with a `.done`
  marker are not recaptured, so a plain `refresh` re-renders existing captures (new
  captions, new theme) and touches no simulator when everything is captured. Use
  `refresh --fresh` after a UI change or for a new app version.

## Harness kit (`kit/store_kit.dart`, see `kit/README.md`)

The generic driver an app's harness builds on:
- retried steps (`attempt`), and finders scoped to the open sheet or dialog (`inTop`,
  `inSheet`);
- waits for loading indicators (indeterminate ones only: a progress bar with a value is
  part of the screen) and image decode, then captures from the render-view layer;
- `storeLocale(code)` for app codes: never `Locale('zh_Hant')`;
- a clean-screen check (no dialog, sheet, broken_image or error_outline);
- scroll-into-view before a tap, so taps don't land on a floating nav;
- a failing locale does not stop the next ones; the test fails at the end and `capture`
  retries only the failed locales;
- `STORE_CALM` (opt-in, `defines: {STORE_CALM: "true"}`): the kit's pauses end when the app
  stops drawing instead of lasting their full time;
- the `STORE …` protocol lines that `capture` parses.

An app's own harness is only its storyboard plus its fake world.

## Tests (in FlutterForge)

`uv run --no-project --with pytest --with pillow --with 'pyyaml>=6' --with fonttools pytest -q tools/test_fshots.py`

## Render time (2026-12-17, la_cabine, 4 locales, 28 images)

Sequential 45 s, 4 workers 25 s, unchanged re-render 10 s. Images are within 1/255 of a
sequential render, which is also how two sequential renders compare.

## Measured cost (2026-11-29, comic_bubble + la_cabine migration)

- Before: building each app's harness took a mid-tier agent at high effort 350–440k
  tokens, mostly on flaky UI steps and on watching simulator runs inside its context. A
  refresh meant re-briefing an agent to run per-app scripts and read their logs.
- Now, a refresh needs no agent: the orchestrator starts `refresh` in the background, reads
  the summary (6 stage lines + 1 final, ~400 tokens), reads `sheet.jpg` only when `diff`
  lists changes (564×414 for 2 changed shots ≈ 310 image tokens, ≈ w×h/750; 48 thumbnails
  ≈ 5k), then runs `accept`. About 1–6k tokens against 100k+ for an agent run.
- Wall time: render about 9 min for 126 comic_bubble images, 4 min for 80 la_cabine
  images; capture about 175 s per locale per device plus ~170 s of build (comic_bubble),
  about 31 s per locale (la_cabine).
- Re-render check of the migration: comic_bubble 112 of 126 images pixel-identical, the
  other 14 within 2/255 (Chrome rasterization); la_cabine 78 of 80 identical, 2 within
  1/255 on 2–3 pixels.
- One-time build: `fshots.py` with 48 tests, one mid-tier agent at medium effort (169k
  tokens, 17 calls); the kit plus both harness migrations with one real capture run, one
  mid-tier agent at medium effort (137k tokens, 38 calls). A new app's harness should cost
  about one migration (storyboard and fake world), with flaky-step fixes going to the cheap
  tier with one locale log.
