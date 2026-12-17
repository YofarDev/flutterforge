---
name: store-screenshots
description: Create or refresh localised App Store and Google Play screenshots (phone, tablets, iPad), the Play feature graphic and the App Store header and search results assets for one of the owner's apps from REAL app captures - storyboard, simulator or device captures through an integration-test harness (`fshots.sh`), per-app theme, per-locale captions with a blocking caption gate, headless-Chrome typesetting (`app_store_promo_generator.py`), automated QA, contact sheets, export, then (with approval) upload. Use for "App Store screenshots", "Play Store screenshots", "store screenshots", "tablet screenshots", "feature graphic", "product page header", "search results asset", "refresh the screenshots for the new version", "simulator captures", "screenshot harness", "localise / translate the screenshot captions", "redo the listing visuals". Not for listing text or keywords (play-store-aso, app-store-aso), in-app strings (app-localization), the app icon (app-icon), preview videos, or a whole listing (store-listing).
---

# Store screenshots (real UI, automated, localised)

Nothing is AI-generated: the app's real screens are the proof. A generator typesets
captions and composes captures, with one visual identity (theme) per app.

`<flutterforge>` is the FlutterForge template checkout (the folder holding
`scripts/fshots.sh`); in the template repository itself it is `.`.

## Scope: every device class by default

"Screenshots" means all of these, unless the owner asked for less. Say the list before
starting, and never drop one silently:

- **Play:** phone, **tablet7, tablet10**, feature graphic.
- **App Store:** iPhone 6.9", **iPad 13" when `TARGETED_DEVICE_FAMILY` includes 2**, and for a
  new or changed look the header and search results asset (`creative_assets`). iPhone Duo is
  optional, and required from April 2027 for apps built with the iOS 27.1 SDK or later.

Capture the source locale on every class first, so a tablet problem shows up before the
translations. `uv run ../store-listing/scripts/listing_status.py --root <app>` (path from this
skill's folder) lists what is missing per locale: run it before calling the work done.

## Pick your path

| | App Store path (harness) | Play path |
|---|---|---|
| When | the app has `store_shots.yaml` and an integration-test harness, or you are building one | Play sets (1080×1920 phone, tablets, feature graphic) |
| Captures | `fshots.sh capture` on the ASC simulators | in-app grabs or an app script (e.g. who_made_this_movie's `tool/capture_store_screens.sh`, see its `docs/play-store/promo/CAPTURE.md`) |
| Config + copy | `assets/appstore/promo/promo.json` + `copy/<locale>.json` | `docs/play-store/promo/promo.json` + `copy/<locale>.json` + `screens/<locale>/` |
| Render | `fshots.sh render` / `refresh` | `s4m run app_store_promo_generator.py …` |
| Caption gate | `fshots.sh copy-check` | the same, with a small Play config (`references/fshots.md`, "Caption gate for a Play-only promo") |
| Afterwards | upload with `app-store-release` (validate with `asc-screenshot-resize`) | upload with `fplay.sh` (Workflow, "Upload") |

An app can have both. They share the storyboard and the claims, not the files.

References, read only when the step needs them:
- `references/apple-sizes.md` before selecting simulator and upload sets.
- `references/first-image.md` for the required pilot before localizing a new direction.
- `references/fshots.md`: `store_shots.yaml`, every `fshots` command, the kit, tests,
  measured cost.
- `references/generator.md`: running `s4m`, the `promo.json` / theme / slides reference,
  layouts and canvases.
- `references/harness-lessons.md`: simulators, fake world, flaky steps, generator traps.
- `kit/README.md`: the Dart harness kit.
- `references/purchase-shots.md`: App Review screenshots of the in-app purchases (not store images).

## Devices: rules that protect other work

- **Simulators:** only dedicated ASC simulators named in `store_shots.yaml` and selected
  with `references/apple-sizes.md`, one booted at a time (Android emulators included: `avd:`,
  see `fshots.md`). A second `capture` waits for the device slot; it exits 3 when a device is
  already booted, because that usually means another session is capturing. Never pass
  `--shutdown-others` on your own: first check that no other session is running a capture
  (`xcrun simctl list devices booted`, the other sessions in this app), and ask the owner
  when you can't tell. It shuts down every booted simulator, someone else's run included.
- **The owner's phone:** never `flutter run`, `flutter install` or a plain
  `flutter drive` against it. On a failed install `flutter drive` runs "Uninstalling old
  version…" on the real app id, and without `--keep-app-running` it uninstalls the app
  after the run: the owner's real install and its data are gone. Safe path: build the
  capture APK (its own app id), check the id with `aapt dump badging`, `adb install -r`
  (the owner accepts the prompt), then
  `flutter drive --use-application-binary=<apk> --keep-app-running`.
- Captures run in the background; never watch one inside an agent's context.

## Two rules that hold everywhere

- **Captions must match reality.** Check every number and claim against the shipped code
  and data, never against notes or the old listing. Every image proves its own headline;
  if a sub line promises something, it is on screen, otherwise drop it. Premium-only
  features get a localized "Premium" `kicker` (App Store Guideline 2.3). When you drop a
  claim, grep the listing description and promo text for it too.
- **No status bar.** Prefer captures without one (kit captures come from the render-view
  layer and have none). Crop a blank or real status-bar band with `screens.<id>.crop`;
  `fshots.sh qa` warns when a band has content and no crop.

## Workflow

1. **Facts first.** Read the app's listing copy (`docs/play-store/listing-*-aso.txt`, the
   App Store `metadata/`) and the code behind every claim you'll put in a headline
   (counts, mechanics, modes). Numbers must match the listing.
2. **Storyboard (decide before capturing).** Usually 5–6 images, each with ONE message and
   a role. The roles are guidance, not slots to fill:
   1. `hook`: the strongest benefit with the most compelling real screen. It sells the app
      on its own.
   2. `core`: how it works (main interaction or gameplay loop).
   3. `differentiator`: what competitors don't have, shown rather than told.
   4. `depth`: modes, content variety, customisation.
   5. `value`: why keep it (collection, progress, history).
   For games, images 1–3 are gameplay. Never invent a feature to fill a slot.
3. **Validate the first image, then capture the selected markets.** Start with real
   source-locale captures. For new designs or changes to the first image, follow
   `references/first-image.md` before batch capture or translation. Render 2–3 candidates,
   compare to five competitors at the measured store size with `scripts/compare_hooks.py`,
   score clarity, readability and differentiation, then record the choice. Use the same
   product state in every locale. Select locales with the ASO market and cost table.
   - App Store path: `fshots.sh capture` with a harness built on the kit (new harness:
     `kit/README.md` and `references/harness-lessons.md`).
   - Play path: the app's own capture script or in-app grabs; on the phone, follow
     "Devices" above.
4. **Copy.** Write the source locales (en and fr) yourself, from step 1's facts. Copy is
   adapted per locale rather than translated literally; brand names stay as in the app.
   Other locales: "Caption translation" below. Run `fshots.sh copy-check -v` for the complete
   set including feature graphic copy before final rendering. Use the Play config for Play.
5. **Render**, then read the QA report and LOOK at the images:
   - App Store path: `fshots.sh refresh` (or `render --locales …`), then "Refresh and
     accept" below.
   - Play path: `s4m run …` (`references/generator.md`), then `qa_report.md`,
     `contact_<locale>_phone.jpg`, `contact_all_phone.jpg` and a few full-size images,
     including the longest languages (de, ru, fr) and CJK (zh, ko). Fix the copy or theme
     and preview changes with `slides=`/`locales=`. Inspect `contact_feature_graphics.jpg`,
     `contact_creative.jpg` and the tablet sheets too.
6. **Show the owner** the source-locale sheets, all device classes, before translating, and the
   complete sheets before anything is uploaded.
7. **Export** complete sets only. Remove `slides=` before using `export=true`. A locale
   or device filter can narrow which full sets go to `export_dir`. QA errors block export,
   as do warnings in strict mode. Verify the final count and order. The App Store path
   installs into `assets/appstore/<version>/`. Commit only when asked.
8. **Upload, only with explicit approval.**
   - App Store: hand over to `app-store-release` (screenshots step). Upload the tier-P
     locales' copied sets too: an empty slot shows the primary language's screenshots.
     The `creative/` files go through the Asset Library instead
     (`asc-metadata-sync/references/asset-library.md`).
   - Play: `<flutterforge>/scripts/fplay.sh` (see `play-store-aso`'s
     `references/publishing.md`): `check -v`, `diff --images-only`, then inspect Publishing overview. Only after
     checking pending changes and scope, `push --images-only --pending-checked` saves selected
     languages' phone / tablet sets and feature graphic as a draft in one edit and skips
     identical sets. Default layout: `<images>/<locale>/{phone,tablet7,tablet10}/*.png` +
     `feature_graphic.png` (upload order = file-name order). Sending for review
     (`push --images-only --pending-checked --submit` with approved locale filters) needs its own yes (`play-store-aso`, "Submit for review"). Chrome
     (Store listing → language → Phone screenshots / Feature graphic) is the fallback
     without an API key. Translated listings without their own screenshots show the
     default language's.

## Refresh and accept (App Store path, no agent)

1. Create the log directory with `mkdir -p build/store_shots`. Run
   `<flutterforge>/scripts/fshots.sh refresh > build/store_shots/refresh.log 2>&1` in the
   background (`refresh --fresh` after a UI change or for a new app version). Expect
   minutes, not seconds: render takes ~4–9 min per app and capture ~30 s–3 min per locale
   per device, so a silent wait is not a hang.
2. Read `tail -8` of the log. Each stage prints one `FSHOTS <cmd> ok|fail …` line.
3. With `baseline=initial`, `refresh` skips `diff` and creates `sheet --all`. Inspect every
   image in `build/store_shots/sheet.jpg`. On later runs inspect the changed sheet and
   use `sheet --all` if any changes were omitted.
4. `fshots.sh accept` only when all of these hold, because `accept` checks nothing and
   records whatever is rendered as the new baseline:
   - `refresh` exited 0 and the log has no `ERR` line;
   - `qa` reported no problems (run `fshots.sh qa -v` and read any `WARN`);
   - on the initial run the complete sheet matches the storyboard. On subsequent runs
     `diff` lists only expected changes and `sheet.jpg` shows them correctly.
   - `copy-check` passes if any caption changed.
   Otherwise fix the cause (a flaky step: one locale log, see "Who does what") and
   re-run only that locale or device.

## Caption translation (`copy/<locale>.json`)

The same conventions as the `app-localization` skill (glossary `l10n/glossary.yaml`, cheap
translators, a blocking gate):

1. The orchestrator writes the sources (`copy.sources` in `store_shots.yaml`, default
   the promo's `fallback_locale`).
2. Brief one translator per batch of locales:
   - **Sources:** the source copy files, plus each slide's role and screen, so the
     translator knows what the image shows.
   - **Glossary:** `do_not_translate` and `terms`.
   - **Style:** adapt, don't translate literally. Short, benefit-first. Keep `*accent*`
     markers around the equivalent word. Keep every number the source writes in digits.
     No ranking, price, promotion or call-to-action words ("best", "#1", "free",
     "download now", "sale") in any language.
   - **Structure:** keep every field the source has (`kicker`, `headline`, `sub`,
     `labels`).
   - **Done:** `fshots.sh copy-check --locales <batch>` exits 0. Paste its last line.
3. Render only those locales (`fshots.sh render --locales …`), then `diff` + `sheet`. Look
   at the longest locales (de, ru, fr) and at CJK.

`copy-check` blocks (exit 1) on:
- a missing slide, feature graphic copy key or required field,
- unbalanced `*`, or a `\n` at the start or end or next to a space;
- more lines than the theme's `max_lines`;
- a ja/zh headline run (between break points such as `、・，` or `\n`) wider than
  `copy.cjk_line_units` (default 22, i.e. 11 full-width characters): ja uses `keep-all`,
  so the whole headline shrinks; zh breaks mid-word. Add a `\n`;
- a width over budget (East Asian wide = 2 units; configured ratio × the widest source per
  field; per-layout absolute caps in `copy.budget_by_layout`);
- a number of the first source missing from the translation (thousands separators and
  native digits are normalised; extra digits are fine, e.g. "3" for a spelled-out
  "Three");
- a dropped `do_not_translate` term;
- a glyph that no installed font has (tofu, checked with fontTools).

It warns on:
- policy wording (rankings, price, promotions, calls to action) from a per-language list
  in `scripts/fshots.py` (`BANNED_BY_LANG`, about 30 languages); extend it per app with
  `copy.banned_terms: {fr: ["imbattable"]}`. A warning, because context decides: "Beat
  your best" means a personal record. Read each one;
- a glyph that only a system fallback font has (mixed fonts): add a `by_locale` font for
  that script, for the field's font role (`headline`, `body` or `kicker`).

## Design rules

- One identity per app (theme), varied compositions: at least 3 layouts across 5 images,
  never the same phone angle twice in a row. QA warns.
- The app is the hero. No fabricated UI, no fake ratings or prices.
- Short, benefit-first headlines (1–2 lines), different structures across the set. A sub
  line only when it adds a fact.
- Put the biggest differentiator at image 2, right after the hook.
- Text sits on calm background, never over important UI. QA checks overlap and contrast
  (headline ≥ 3:1, sub ≥ 4.5:1).
- Feature graphic: with a promo video, Play draws a play button in the centre, so keep
  text out of the middle (QA warns).
- App Store header and search asset: the message stays inside Apple's art safe area (QA blocks
  text outside it). Header = one idea and a mood. Search = the interface, obvious at a glance.
  No price, URL, © or other platform's name (QA warns).
- Decoration supports the brand; it never fills space for its own sake.
- Never show the same main screen twice in a row, even with different layouts (QA warns).
  For a mechanic, enlarge the part that explains it: `custom` with several `zoom` layers
  over a dimmed phone (`dim`).
- Dense lists: zoom into a few rows rather than shrinking a whole screen. Crop regions are
  fixed fractions, so check them in EVERY locale: translated titles wrap and push content
  down. Start the crop a little above the first line.
- On dark backgrounds, set `device.halo` (e.g. `"rgba(167,123,243,0.28)"`) to separate
  dark frames from the background. Sub lines: `text.sub_size` ≥ 4 and a light `muted`.
- QA warns when the largest product UI covers less than 18% of the image.
- For Play tablets use the dedicated native capture sequence in `references/generator.md`.
  Show the full tablet interface without extra text. If a tablet capture fails, report it and
  ask the owner: only they can leave a device out. Then check the approved upload folders for
  older sets before running `fplay`.

## QA, and what it can't do

The generator's QA checks size, mode (no alpha), file size, Play's 2.3:1 ratio and
320–3840 px sides, images that fail to load, text overflow after auto-fit and headlines
shrunk to their minimum, headline size at Play's carousel scale, text near the edges or
over product UI, phones cropped without `bleed`, contrast, fonts (tofu is an error;
unexpected fallback and mixed fonts warn), layout variety, duplicate headlines, screens
that aren't localised, missing copy, and English policy words (`qa.banned_terms` in
`promo.json` replaces that list; `copy-check` covers the other languages).

It cannot judge whether the story persuades, whether the claims are true, or whether the
translations sound natural. Those are your job and the owner's.

## Who does what

Tiers: **cheap** = Haiku at low effort, or zcode (GLM flash, low effort); **mid** =
Sonnet; **strong** = Opus.

| Job | Who | Input and "done" |
|---|---|---|
| Refresh (new version, new copy, UI change) | No agent: the orchestrator | "Refresh and accept" above: about 8 log lines and one small JPEG. |
| Flaky step (`ERR capture <device>/<code>`) | cheap | Only `build/store_shots/logs/<device>/<code>.log` and the failing storyboard function. Brief: make the step deterministic with the kit helpers (`waitForIdle`, `inTop`, `tap` scrolls first, `attempt`). Done = `fshots.sh capture --locales <one> --devices <one>` passes. |
| First harness for an app | mid, medium effort | `kit/README.md`, `references/harness-lessons.md`, the storyboard, the app's DI or fakes entry points. It writes the fake world and the storyboard only. Done = `flutter analyze` clean, `fshots.sh capture --locales en-US --devices iphone` then `qa` pass. The orchestrator reviews the en captures. |
| Caption translation | cheap, one locale batch per agent | "Caption translation" above. Escalate to strong only the strings that still fail the gate. |
| Storyboard and source copy | the orchestrator, with the owner | Workflow steps 1–2. |
