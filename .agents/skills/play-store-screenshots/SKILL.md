---
name: play-store-screenshots
description: Create or refresh localised Play Store / App Store screenshots and the feature graphic for one of the owner's apps from REAL app captures, with the Script4Me generator (`app_store_promo_generator.py`, run via `s4m`). Storyboard, per-app theme, per-locale copy, headless-Chrome typesetting, automated QA, contact sheets, export, then (with approval) upload. Use for "store screenshots", "Play Store assets", "feature graphic", "localise the screenshots", "redo the listing visuals".
---

# Store screenshots (real UI, automated, localised)

The generator only typesets and composes what you give it. Nothing is AI-generated:
the app's real screens are the proof, and the config gives one visual identity per app.

- Script: `scripts/app_store_promo_generator.py` next to this file (source of truth,
  versioned in the FlutterForge repo). `~/.script4me/scripts/app_store_promo_generator.py`
  is a symlink to it, so `s4m` and the Script4Me app run this copy. New machine:
  `ln -s <this skill>/scripts/app_store_promo_generator.py ~/.script4me/scripts/`.
- Run: `s4m run app_store_promo_generator.py <promo.json> [--param k=v]... --output-dir <dir>`.
  Params: `locales=fr-FR,de-DE`, `slides=hook,cards`, `devices=phone,tablet10`,
  `output_format=png|jpg`, `skip_feature_graphic=true`, `export=true`, `strict=true`,
  `keep_html=true`, `browser=chrome|chromium|<path>`.
- Output: `<output-dir>/app_store_promo_generator/<slug>/<run>/` with
  `<locale>/<device>/NN_<slide>.png`, `<locale>/feature_graphic.png`, `contact_*.jpg`,
  `qa_report.md|json`. The last stdout line is `PROMO_RESULT {json}`. Exit 1 on QA errors
  (or on warnings with `strict`).
- Renderer: Playwright driving the installed Google Chrome (falls back to Playwright's
  Chromium). The first run installs `playwright` into the Script4Me env (~2 min).

## Scripted pipeline: `fshots.sh` (App Store sets from an integration-test harness)

For apps with a capture harness, everything after the storyboard is scripted. The script
lives in FlutterForge and is not copied into apps; run it from the app root:
`<flutterforge>/scripts/fshots.sh <cmd>` (`--root DIR` from elsewhere, `-h` for flags).
Each command prints only `ERR`/`WARN` lines and one `FSHOTS <cmd> ok|fail k=v…` line.
Exit codes: 0 ok, 1 problems, 2 config, 3 simulator busy.

- **Config** `store_shots.yaml` at the app root. It holds the version, harness, extra
  defines, shot ids and devices (`ASC 6.9` iPhone 1320×2868, `ASC 13` iPad 2064×2752, each
  with its promo json). Locales map each store locale to the app code and a tier from
  [target-languages.md §7](../app-store-aso/references/target-languages.md):
  - **R:** real captures.
  - **C:** captions over the fallback captures.
  - **P:** a copy of the parent's set.

  The full reference is the docstring at the top of `scripts/fshots.py`. Examples:
  comic_bubble (two devices, 9 R + 6 P) and la_cabine (iPhone, 16 R + 6 P).
- **Commands:**
  - `capture`: one simulator at a time. It refuses (exit 3) if a non-ASC simulator is
    booted, and always shuts its own simulator down. It is resumable: a `.done` marker is
    written per locale and device, and `--fresh` ignores the markers. A watchdog kills a
    silent run, and the remaining locales are retried once. Logs go to
    `build/store_shots/logs/<device>/<code>.log`.
  - `render`: stages the captures and runs the generator for R and C locales. It ignores
    only the Play-only "aspect ratio above 2:1" error and installs
    `assets/appstore/<version>/<locale>/<folder>/NN-<slide>.png`.
  - `copy-parents`: fills the P locales.
  - `qa`: checks size, alpha, blank frames, shot count, missing locales and the
    status-bar band.
  - `accept` / `diff` / `sheet`: perceptual diff against the accepted baseline
    (`assets/appstore/<version>/accepted.json`, falling back to the newest other version).
    `sheet` makes a small JPEG of the changed shots only.
  - `copy-check`: the caption gate (§ Caption translation).
  - `kit`: installs the Dart harness kit.
  - `status`: what is captured, rendered and accepted.
  - `refresh`: capture → render → copy-parents → qa → diff → sheet. Locales whose
    `.done` marker exists are not recaptured. A plain `refresh` therefore re-renders the
    existing captures (new captions, new theme), and it never touches a simulator when
    everything is captured. Use `refresh --fresh` after a UI change or for a new app
    version, and `capture --shots a,b` to redo single shots.
  - Any booted simulator, ASC ones included, means another run is in progress. `fshots`
    always shuts down the simulators it booted. So `capture` exits 3 instead of sharing
    or shutting down someone else's simulator. Use `--shutdown-others` only for a
    leftover. A simulator that does not boot within 5 minutes is restarted once, then
    reported.
  - A device entry with `target: macos` (and no `udid`) runs the harness on the desktop
    with an emulated phone surface; no simulator is touched.
- **Harness kit.** `kit/store_kit.dart` (see `kit/README.md`) holds the generic driver:
  - retried steps, and finders scoped to the open sheet or dialog;
  - waits for loading indicators (indeterminate ones only: a progress bar with a value
    is part of the screen) and image decode, and capture from the render-view layer;
  - `storeLocale(code)` for app codes: never `Locale('zh_Hant')`;
  - a check for a clean screen (no dialog, sheet, broken_image or error_outline);
  - scroll-into-view before a tap, so taps don't land on a floating nav;
  - the `STORE …` protocol lines that `capture` parses.

  `fshots.sh kit` copies it to `integration_test/support/store_kit.dart`, and
  `kit --check` reports drift. An app's own harness is only its storyboard plus its fake
  world.
- **Tests:** `uv run --no-project --with pytest --with pillow --with 'pyyaml>=6' --with fonttools pytest -q tools/test_fshots.py`
  (in FlutterForge).

### Model routing (what each job costs)

| Job | Who | Input |
|---|---|---|
| **Refresh** (new version, new copy, UI change) | **No agent.** The orchestrator runs `fshots.sh refresh > build/store_shots/refresh.log 2>&1` in the background. Then it reads `tail -8` of the log, plus `build/store_shots/sheet.jpg` only when `diff` lists changes. If all is well, `fshots.sh accept`. | about 8 lines and one small JPEG |
| **Flaky step** (`ERR capture <device>/<code>`) | Haiku, or zcode (GLM flash, low effort). | Only `build/store_shots/logs/<device>/<code>.log` and the failing storyboard function. Brief: "make this step deterministic with the kit helpers (`waitForIdle`, `inTop`, `tap` scrolls first, `attempt`); re-run `fshots.sh capture --locales <one> --devices <one>`". |
| **Building an app's harness** (first time) | Sonnet, medium effort. | `kit/README.md`, the storyboard, and the app's DI or fakes entry points. It writes the fake world and the storyboard only. Done = `flutter analyze` is clean, and `fshots.sh capture --locales en-US --devices iphone` then `qa` pass. The orchestrator reviews the en captures. |
| **Caption translation** | Haiku (low effort) or zcode, one locale batch per agent. | § Caption translation. A stronger model only for the strings that still fail the gate. |
| **Storyboard and en/fr copy** | The orchestrator, with the owner. | Facts from the code and listing (Workflow §1–2). |

Never babysit a capture in an agent's context. Run it in the background and read the
summary line. Per-locale logs exist so that a fix needs only one of them.

**Measured cost:** see § Measured cost at the end of this file.

### Caption translation (`assets/appstore/promo/copy/<locale>.json`)

The same conventions as the `app-localization` skill (glossary `l10n/glossary.yaml`, cheap
translators, a blocking gate):

1. The orchestrator writes `en-US` and `fr-FR` (the sources; `copy.sources` in
   `store_shots.yaml`). Every claim must be checked against the app first (Workflow §1).
2. Brief one translator per batch of locales:
   - **Sources:** both source copy files. Give the slide's role and its screen, so the
     translator knows what the image shows.
   - **Glossary:** `do_not_translate` and `terms`.
   - **Style:** adapt, don't translate literally. Short, benefit-first. Keep `*accent*`
     markers around the equivalent word.
   - **Structure:** keep every field the source has (`kicker`, `headline`, `sub`,
     `labels`).
   - **Done:** `fshots.sh copy-check --locales <batch>` exits 0. Paste its last line.
3. Render only those locales (`fshots.sh render --locales …`), then `diff` + `sheet`. Look at
   the longest locales (de, ru, fr) and at CJK.

`copy-check` blocks on:
- a slide or field missing (the generator would silently show the English);
- unbalanced `*`, or a `\n` at the start or end or next to a space;
- more lines than the theme's `max_lines`;
- a ja/zh headline run (between break points such as `、・，` or `\n`) wider than
  `copy.cjk_line_units` (default 22, i.e. 11 full-width characters). ja uses
  `keep-all`, so the whole headline shrinks; zh breaks mid-word. Add a `\n`.
- a width over budget (East Asian wide = 2 units; the default is 1.4× the widest source,
  per field; per-layout absolute caps go in `copy.budget_by_layout`);
- a dropped `do_not_translate` term;
- a glyph that no installed font has (tofu, checked with fontTools).

It warns on a glyph that only a system fallback font has (mixed fonts): add a `by_locale`
font for that script, for the field's font role (`headline`, `body` or `kicker`).

## Workflow

1. **Facts first.** Read the app's listing copy (`docs/play-store/listing-*-aso.txt`) and
   the code for every claim you'll put in a headline (counts, mechanics, modes). Numbers
   must match the listing.
2. **Storyboard (decide before capturing).** Usually 5–6 images, each with ONE message and
   a role. These roles are guidance, not slots to fill:
   1. `hook`: the strongest benefit with the most compelling real screen. It must sell the
      app on its own.
   2. `core`: how it works (main interaction or gameplay loop).
   3. `differentiator`: what competitors don't have, shown rather than told.
   4. `depth`: modes, content variety, customisation.
   5. `value`: why keep it (collection, progress, history).
   For games, images 1–3 are gameplay. Never invent a feature to fill a slot.
3. **Capture real screens per locale**, in the same state in every locale.
   On iOS, use `fshots.sh capture` with an app harness built on the kit (comic_bubble and
   la_cabine do; see § Scripted pipeline). Older harnesses follow.
   For Who Made This Movie it's `tool/capture_store_screens.sh` (see
   `docs/play-store/promo/CAPTURE.md`). On the owner's phone, follow the safe path: build
   the `.film` APK, check the id with aapt, `adb install -r`,
   `flutter drive --use-application-binary`. Never run a plain `flutter drive/run/install`
   against it. Prefer clean captures without the status bar (in-app grabs); otherwise
   crop it with `screens.<id>.crop`.
4. **Config + copy** in the app repo, e.g. `docs/play-store/promo/promo.json` +
   `copy/<locale>.json` + `screens/<locale>/<id>.png`. Copy is written per locale and
   adapted rather than translated literally; brand names stay as in the app.
5. **Render**, then read `qa_report.md` and LOOK at `contact_<locale>_phone.jpg`,
   `contact_all_phone.jpg` and a few full-size images, including the longest languages
   (de, ru, fr) and CJK (zh, ko). Fix the copy or the theme and re-render only what you
   touched with `slides=`/`locales=`.
6. **Show the owner** the contact sheets before anything goes to Play Console.
7. **Export** (`export=true` writes into `export_dir`) and commit only when asked.
8. **Upload** with `<flutterforge>/scripts/fplay.sh` (Play Developer API; see the
   `play-store-aso` skill §6a) only with explicit approval: `check`, `diff`, then
   `push --images-only --changes-not-sent-for-review` uploads every language's phone /
   tablet sets and feature graphic in one edit and skips identical sets. Its default
   layout is `<images>/<locale>/{phone,tablet7,tablet10}/*.png` + `feature_graphic.png`
   (upload order = file-name order). Chrome (Store listing → language → Phone screenshots /
   Feature graphic) is the fallback when there is no API key. Saving a draft is fine; sending for
   review needs its own yes (see the `play-store-aso` skill §6–7). Translated listings
   without their own screenshots show the default language's.

## Config reference (`promo.json`)

Paths are relative to the config file.

```json
{
  "app": {"name": "Who Made This Movie", "slug": "who-made-this-movie", "category": "game"},
  "locales": ["en-GB", "fr-FR"],
  "fallback_locale": "en-GB",
  "screens_dir": "screens",
  "screens": {"quiz": "quiz.png", "album": {"file": "album.png", "crop": [0, 0.03, 1, 1]}},
  "copy_dir": "copy",
  "export_dir": "../store-assets",
  "output": {"devices": ["phone"], "format": "png", "count": 6},
  "theme": { ... },
  "slides": [ ... ],
  "feature_graphic": {"layout": "feature_split", "screens": ["quiz", "legendary"], "copy": "feature"},
  "qa": {"banned_terms": ["regex", "..."]}
}
```

- **screens** map an id to a file looked up in `screens/<locale>/`. If it's missing there, the
  generator uses `screens/<fallback_locale>/` and warns that the screen isn't localised,
  then tries `screens/`. Absolute paths work too. `crop` is `[left, top, right, bottom]`
  as fractions.
- **copy/<locale>.json**: `{"<slide id>": {"kicker"?, "headline", "sub"?, "labels"?}}`.
  - `*word*` renders in the accent colour, and `\n` forces a line break. Otherwise
    lines are balanced automatically.
  - A panorama takes a list of two entries, one per image.
  - `labels` are the chips used by `before_after`.
  - The feature graphic reads the key named by `feature_graphic.copy` (default `feature`).
- **theme**: see the sub-blocks below; all optional, merged over neutral defaults.
  - `colors`: `background`, `text`, `accent`, `muted` (sub line), `surface`, `kicker`.
  - `background`: `color`, `gradient` (raw CSS), `image` (+ `image_mode` cover|strip,
    `image_opacity`), `continuous` + `shift` (one wide background panned across the set so
    neighbouring images flow), `grain` (0–0.1), `vignette` (0–0.5).
  - `fonts.headline|body|kicker`: `family`, `files` (bundled TTF/OTF), `weight`,
    `fallback`, `by_locale` (`{"ko": ["AppleMyungjo", "serif"], "zh": ["Songti SC"]}`
    replaces the stack for that language), `letter_spacing`, `line_height`, `transform`.
  - `text`: `position` top|bottom|none, `align`, `top`, `area` (fractions of the height),
    `width`. Sizes are in units of 1% of the short side: `headline_size` and
    `headline_min` (auto-fit shrinks between them), `sub_size` and `sub_min`,
    `kicker_size`. Also `max_lines`, `sub_max_lines`, `gap`, `shadow`. Any slide can
    override these under `"text"`.
  - `device`: `style` modern|flat, `frame`, `edge`, `bezel`, `radius`, `shadow`
    soft|strong|none|CSS, `camera`, `buttons`, `status_bar` (`{"time": "9:41"}`, only
    for captures without one).
  - `decor`: `{"type": "glow", "x", "y", "r", "color", "opacity", "strip": true}`
    (`strip` places it in the continuous background's coordinates, so it flows across
    images). For motifs, use `{"type": "svg", "svg": "<svg…>"}` or
    `{"type": "image", "file": …}` with `x`, `y`, `w`, `rotate`, `front`, `only`.
- **slides**: `{"id", "role", "layout", "screen" | "screens": [...], "region"?,
  "params"?, "text"?, "device"?, "bleed"?, "layers"?}`.
  - `params` override a layout's geometry. Layer coordinates are fractions of the stage
    (the area left by the text): `x` is the centre, `y` the top, and `h` or `w` the size.
  - `layers` are added on top of the preset: `device`, `card`, `zoom`, `image`,
    `arrow`. With `layout: "custom"` only `layers` are used.
    Right-to-left locales (ar, fa, he, ur) get `dir="rtl"` on caption lines.
    A `zoom` layer takes `region_by_locale` (`{"ar": [x, y, w, h]}`): an RTL UI is
    mirrored, so an off-centre region needs `[1 - x - w, y, w, h]`.

### Layouts

| layout | use it for | notes |
|---|---|---|
| `hero` | one strong screen, legible | `params.h/y/x/rotate`; `bleed:false` keeps the whole phone |
| `tilt` | dynamic hook | 3D tilt; `params.rotate/tilt_x/tilt_y` |
| `ui_card` | big UI, no bezel (lists, grids) | `params.w/y`, `shift` shows a lower part |
| `full_bleed` | immersive game/media screens | top scrim (left in landscape); `params.focus` |
| `zoom` | a detail that would be too small | phone + enlarged `region` [x,y,w,h] with an accent mark |
| `duo` | two related screens | `screens: [front, back]` |
| `trio` | variety, a collection | `screens: [centre, left, right]` |
| `before_after` | real transformations | `labels` in the copy |
| `panorama` | one phone across two images | portrait only; copy is a list of two |
| `custom` | anything else | `layers` only |
| `feature_split` | feature graphic, 1024×500 | text on the left, 1–2 tilted phones on the right |

Canvases: `phone` 1080×1920 (default), `phone_landscape` 1920×1080, `tablet7` 1200×1920,
`tablet10` 1600×2560, or `WxH`.

## Design rules

- One identity per app (theme), varied compositions: use at least 3 layouts across 5
  images and don't repeat a phone angle twice in a row. QA warns.
- The app is the hero. No fabricated UI, no fake ratings or prices, no "best / #1 /
  free / download now" (QA flags the English forms; check other languages by eye).
- Short, benefit-first headlines (1–2 lines), different structures across the set. Add a
  sub line only when it adds a fact.
- Text sits on calm background, never over important UI. QA checks overlap and contrast
  (headline ≥ 3:1, sub ≥ 4.5:1).
- Feature graphic: with a promo video, Play draws a play button in the centre, so keep
  text out of the middle (QA warns).
- Decoration supports the brand; it never fills space for its own sake.
- Every image proves its own headline. If the sub line promises something (e.g.
  trading), that thing is on screen; otherwise drop it from the copy.
- Put the biggest differentiator at image 2, right after the hook.
- Never show the same main screen twice in a row, even with different layouts (QA warns).
  For a mechanic, enlarge the part that explains it: use `custom` with several `zoom`
  layers over a dimmed phone (`dim`).
- Dense lists: zoom into a few rows rather than shrinking a whole screen. Crop regions
  are fixed fractions, so check them in EVERY locale: translated titles wrap and push
  content down. Start the crop a little above the first line.
- On dark backgrounds, set `device.halo` (e.g. `"rgba(167,123,243,0.28)"`) to separate
  dark frames from the background. Sub lines: `text.sub_size` ≥ 4 and a light `muted`.
- QA also warns when the largest product UI covers less than 18% of the image.
- Tablets (`tablet7`, `tablet10`) reuse the phone layouts. If you only have phone
  captures, the phones simply sit on tablet canvases. For Play's large-screen
  quality/featuring, real tablet captures are better, so say which one you shipped.

## QA, and what it can't do

It checks automatically:
- size, mode (no alpha), file size, the 2:1 ratio and the 320–3840 px sides
- images that fail to load
- text overflow after auto-fit, and headlines shrunk to their minimum
- headline size at Play's carousel scale
- text near the edges, text over product UI, and phones cropped without `bleed`
- contrast
- fonts: tofu is an error; unexpected fallback fonts and mixed fonts in a headline are
  warnings (fix with `by_locale`)
- layout variety, duplicate headlines, screens that aren't localised, missing copy and
  policy words

It cannot judge whether the story persuades, whether the claims are true, or whether
the translations sound natural. Those are your job and the owner's.

## Harness lessons (folded in from `app-store-release/LESSONS.md`, 2026-11-28)

- **Simulators:** use the dedicated ones only: "ASC 6.9" iPhone 17 Pro Max
  `7544B70D-A342-4A25-8456-E3D8EFFF7EA1` (1320×2868) and "ASC 13" iPad Pro 13"
  `45D6DD03-03B7-4C5A-8176-4BD1A9912DB1` (2064×2752). Boot one at a time (`capture`
  enforces this). Simulator screenshot pixels are 3× points on the iPhone and 2× on the
  iPad.
- **Fake world:** no ads or consent, Premium owned through a fake entitlement source, no
  review prompt, no Firebase or network, fixed dates.
  - With an existing integration-test fake world, run the real `setupServiceLocator()`
    and re-register the remote services from the test. No switch is needed in `lib/`
    (la_cabine).
  - Otherwise use a `SCREENSHOT_MODE` dart-define, read only by the composition roots and
    false by default, with a unit test (comic_bubble).
  - Flags set with `defaults write` are reset by RevenueCat at launch.
  - Turn off sale or promo flags (strike-through prices, banners), and pre-set prefs
    (onboarding done, consent given).
- **Demo content:** distinct demo projects, not the same photo in every shot. Use only
  owned assets (mascot, paywall art) over procedural backgrounds; no stock images.
- **Flaky steps, all handled by the kit:**
  - Taps get lost to animations: use `attempt`.
  - Labels collide with screens behind a sheet (ja): use `inTop`/`inSheet`.
  - Synthetic taps under a floating bottom nav hit the nav: `tap` scrolls into view
    first.
  - Tabs keep their scroll offset across locale switches: scroll to top before tapping.
  - A raw sqflite connection shares the app's DB singleton: never close it.
- **Status bar:** captures come from the render-view layer, so they have no status bar.
  Crop the blank safe-area band with `screens.<id>.crop` (`qa` warns when the band has
  content and no crop).
- **Captions must match reality:** check every number and claim against the shipped data
  and code, never against notes. Premium-only features get a localized "Premium"
  `kicker` (Guideline 2.3). When a caption claim is dropped, grep the listing
  description and promo text for it too.
- **Generator:**
  - Font paths are relative to the promo folder. A missing font only warns and falls
    back silently, so read the renderer warnings.
  - The `full_bleed` headline scrim covers the top ~42%. Use `ui_card` or a crop when a
    face sits at the top.
  - Its "aspect ratio above 2:1" error is a Play rule (`render` ignores it for App Store
    sizes).
  - Unknown locales are a hard error, so every R/C locale must be in the promo
    `locales`.
  - Missing copy or screens fall back to `fallback_locale` with only a warning.
    `copy-check` and `qa` catch both.
- **Storage:** rendered sets are ~130–160 MB per app and gitignored
  (`assets/appstore/*/`). Only `assets/appstore/promo/` (config and captions) and
  `store_shots.yaml` are committed.
- **Shell:** BSD `sed -i` needs `''` on macOS. Prefer Python for edits.

## Measured cost (2026-11-29, comic_bubble + la_cabine migration)

**Before:**
- Building each app's harness took a Sonnet agent at high effort 350–440k tokens. Most of
  it went on flaky UI steps and on babysitting simulator runs inside the agent's context.
- A refresh meant re-briefing an agent to run per-app scripts and read their logs.

**Now:**
- **Refresh: 0 agents.** The orchestrator makes 3–4 tool calls:
  1. Start `fshots.sh refresh` in the background.
  2. Read the summary lines. Measured output: 6 stage lines + 1 final, ~1.3k characters,
     about 400 tokens.
  3. Only if `diff` lists changes, read `sheet.jpg`. Measured: 564×414 for 2 changed
     shots, about 310 image tokens (≈ w×h/750). The worst case, 48 thumbnails, is about
     5k tokens.
  4. `fshots.sh accept`.

  **Total: about 1–6k tokens, against an agent run of 100k+.** Wall time:
  - render: about 9 min for 126 comic images, 4 min for 80 la_cabine images;
  - capture: comic 175 s per locale per device plus about 170 s of build; la_cabine about
    31 s per locale.
- **Re-render check of the migration:** both apps' existing captures re-rendered with
  `fshots`.
  - comic_bubble: 112 of 126 images are pixel-identical; the other 14 differ by at most 2/255
    (Chrome rasterization).
  - la_cabine: 78 of 80 identical; the other 2 differ by 1/255 on 2–3 pixels.
- **One-time build cost of this pipeline:**
  - `fshots.py` with 48 tests: one Sonnet agent at medium effort, 169k tokens, 17 tool
    calls.
  - The kit plus both harness migrations, including one real comic capture run: one Sonnet
    agent at medium effort, 137k tokens, 38 tool calls.
  - A new app's harness should now cost about the same as one migration (the storyboard and
    the fake world), with flaky-step fixes going to Haiku or zcode with one locale log.
