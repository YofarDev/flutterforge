---
name: app-icon
description: Design, critique or redo the launcher icon of one of the owner's mobile apps (Flutter, iOS + Android) as an agent - concept from the app's purpose and its store competitors, several directions drawn as hand-written SVG, a rendered review sheet the agent must look at (real pixel sizes, light/dark wallpapers, launcher masks, safe zone, grayscale, squint, themed icon, among peer icons), the user's pick, then platform export (opaque iOS 1024, Android adaptive foreground/background/monochrome, Play Store 512) wired with flutter_launcher_icons and checked on a device. Use for "make an app icon", "design a logo for the app", "my icon is ugly / not readable", "adaptive icon", "themed icon", "launcher icon", "Play Store icon", "icône d'app".
---

# App icon

An icon is a tiny logo, not a miniature screenshot. It must be recognised in a fraction of a second at the size of a fingertip, next to 20 other icons, on any wallpaper. Everything below serves that.

**Your handicap as an agent: you design blind.** An SVG that reads well as code can look wrong rendered. Never judge an icon you have not rendered and looked at (`Read` the PNG). Never present one to the user that you have not checked on the review sheet.

**Taste is the user's call.** You bring directions, evidence and a recommendation; the user picks. Do not ship an icon they have not approved.

## Tool

`scripts/icon_tool.py` (in this skill's folder, run with `uv run`):

```bash
uv run <skill>/scripts/icon_tool.py sheet  --icon icon.svg [--fg fg.svg --bg bg.svg|#RRGGBB] [--mono mono.svg] [--peers a.png b.png ...] [--out build/app_icon/sheet.png]
uv run <skill>/scripts/icon_tool.py export --icon icon.svg [--fg ... --bg ... --mono ...] [--out assets/icon]
uv run <skill>/scripts/icon_tool.py glyph  --font Font.ttf --text "A" [--wght 800] [--height 0.55] [--lift 0.01] [--fill #FFFFFF] [--bg #RRGGBB] --out a.svg
uv run <skill>/scripts/icon_tool.py trace  --in art.png --out art.svg [--colors 6] [--bw [--invert]]
```

Sources are SVG with `viewBox="0 0 1024 1024"` (or a square PNG), full bleed, **square corners**: every platform applies its own mask. `sheet` writes one PNG to look at. `export` writes `assets/icon/*.png`, prints the `flutter_launcher_icons` config, and exits 1 on a blocking problem (transparent iOS icon, foreground outside the Android safe zone, multi-colour monochrome, Play icon over 1 MB). `glyph` turns letters of a real font into an exact SVG path (see Monograms). `trace` vectorises raster art with vtracer: a few flat colours, or one colour with `--bw` (`--invert` when the symbol is light on dark). Last line: `ICON <cmd> ok|fail`.

## Rules for the design

1. **One idea.** One object, symbol, character or single letter. Not a summary of the features. If you need "and" to describe it, it is two ideas.
2. **Silhouette first.** It must stay identifiable in grayscale and blurred (sheet: `grayscale`, `squint`). Filled shapes beat outlines.
3. **Contrast.** Subject clearly apart from the background, in luminance, not only hue. Two or three colours, one dominant.
4. **Weight.** Nothing thinner than ~6 % of the canvas (≈60 px at 1024): thin strokes vanish at 29-40 px. Gaps between shapes as generous as the shapes.
5. **Size and placement.** The symbol fills about 55-70 % of the canvas width, optically centred (often a touch above the geometric centre). Too small looks timid in a grid; touching the edges gets clipped.
6. **Depth, sparingly.** A soft gradient, one overlap or one light/shadow plane is fine. No fake glass, bevels, lens flares, drop shadows on the canvas edge (iOS 26 and launchers add their own lighting).
7. **No words.** No app name, no slogan: illegible, redundant with the label under the icon, and it does not localise. A single letter is allowed when it *is* the brand.
8. **No screenshots, no photos, no UI** (fake badges, checkmark bubbles, play buttons that read as video apps).
9. **Distinct in its category.** Look at the top icons of the app's store category first. If they are all blue, do not be blue. Avoid the category cliché (a note for notes apps, a dumbbell for fitness) unless you give it a twist that makes it yours.
10. **Store rules.** Play forbids rankings, prices, "free/new/sale" or store badges in the icon; Apple forbids Apple hardware and its own icons. No third-party trademarks.

**Clichés an LLM reaches for — reject them unless the user asks:** a checkmark in a rounded square, a lightning bolt, a gradient blob, a sparkle/star for "AI", a letter in a circle, a brain, a rocket, a generic leaf. They say nothing about this app.

## Workflow

### 0. Intake (one short message for what you cannot find)

- What the app does, for whom, its name, its tone (playful, serious, premium, kids).
- Existing brand: read the theme colours in `lib/` (e.g. `ColorScheme`, `app_colors.dart`), any logo in `assets/`, the current icon in `ios/Runner/Assets.xcassets/AppIcon.appiconset/` and `android/app/src/main/res/mipmap-*`.
- Competitors: the 5-10 top apps of its store category. Viewing the store pages is fine; saving their icons as files is a download, so ask, or use one screenshot of a search results page as the peer reference.
- Constraints the user insists on (a mascot, a colour, keep the old shape).

### 1. Concept

Write a one-line brief: *"<app> helps <who> <do what>; it should feel <tone>; competitors look <x>."* Then list 8-10 candidate metaphors, cross out the clichés and anything competitors use, and keep **3-4 directions of different kinds**: an object, an abstract mark, a monogram, a character. Say in one line why each one belongs to this app.

### 2. Draw

For each direction, write `assets/icon/src/<direction>.svg` by hand:

- Geometric primitives and paths, few nodes; no `<text>` (fonts differ per renderer). Letters come from `glyph`, never drawn by hand.
- Full-bleed background rect (opaque), symbol on top, rules above respected.
- Two or three colours from the brief; check subject/background contrast in grayscale.

Hand-written SVG is good at geometric marks and simple flat objects. It is weak at detailed characters and illustration. If the concept needs that, tell the user: they can commission or generate a PNG. Run the same checks on it (`--icon art.png`), and `trace` it when you need layers: `--colors 3-6` for a flat vector master you can split into foreground and background, `--bw` for the monochrome layer and the notification icon. Read the traced result on a sheet: tracing rounds corners and drops thin details, and more than ~30 paths means the art is too busy for an icon.

**Monograms.** A letter drawn by hand looks wrong; take it from a font. Pick a font whose licence allows logo use (SIL OFL fonts, e.g. from Google Fonts, do; the system fonts of macOS do not), in the app's own font if it has one (`fonts/`, `pubspec.yaml`). Downloading a font file needs the user's OK. Then:

```bash
uv run <skill>/scripts/icon_tool.py glyph --font fonts/X.ttf --text "M" --wght 800 --bg '#1F3A5F' --out assets/icon/src/monogram.svg
```

Heavy weights read better small (`--wght` on a variable font, or the Bold/Black file). `--height` sets the ink height (0.5-0.6 for a full icon), `--lift 0.01-0.02` moves it to the optical centre, `--tracking -0.04` tightens two letters (no kerning is applied). Then make it yours: edit the path (cut a counter, join two letters, add one mark) rather than shipping a plain typed letter.

### 3. Look and iterate

```bash
uv run <skill>/scripts/icon_tool.py sheet --icon assets/icon/src/<direction>.svg --peers <peer icons> --out build/app_icon/<direction>.png
```

`Read` the sheet and answer, in writing, for each direction:

- At 40 px and 29 px, can I still name the subject? (If not: thicker, bigger, fewer parts.)
- In grayscale and in the squint probe, is there one clear shape?
- On dark wallpaper, do the edges disappear? (A dark icon may need a lighter background or a rim of contrast.)
- Among the peers, does it stand out, and does it look like it belongs to this app rather than a competitor?
- What can I remove without losing recognition? Remove it.

Iterate at most 3 rounds per direction; drop the weak ones rather than polishing them. Keep `build/` out of git.

### 4. User choice

Show the user 2-3 finalists: the sheets, one line each on the idea, your recommendation and why. Ask them to pick (or to combine). Iterate on their feedback with the same sheet.

### 5. Platform variants of the chosen icon

- **Android adaptive** (API 26+): `fg.svg` = the symbol on transparent; `bg` = a flat colour or a simple SVG. The layer is 108 dp; a mask shows at most the inner 72 dp and every mask keeps the central **66 dp circle** - keep the symbol inside it (sheet: `safe zone`, `export` checks it). Launchers move the layers for parallax, so the background must extend to the edges.
  For a monogram, regenerate the layer with `glyph` without `--bg`, smaller: start at `--height 0.4 --max-width 0.45`.
- **Android themed** (13+): `mono.svg` = the same silhouette in one flat colour on transparent, same safe zone. Android tints it; details made of colour differences disappear, so design it as a shape.
- **iOS**: the 1024 icon must be **opaque**. iOS 18+ shows dark and tinted appearances and iOS 26 adds Liquid Glass and clear modes; from a flat PNG the system derives them. Check how it fares: a symbol on a solid background usually survives; one that relies on its background colour does not. Optional upgrade, done by the user in Xcode 26: a layered `.icon` from Icon Composer (background / foreground layers taken from the same SVGs).

Sheet them all together:

```bash
uv run <skill>/scripts/icon_tool.py sheet --icon icon.svg --fg fg.svg --bg '#RRGGBB' --mono mono.svg --peers ...
```

### 6. Export and wire

```bash
uv run <skill>/scripts/icon_tool.py export --icon icon.svg --fg fg.svg --bg '#RRGGBB' --mono mono.svg --out assets/icon
flutter pub add dev:flutter_launcher_icons
```

Put the printed config in `pubspec.yaml` (or `flutter_launcher_icons.yaml`), check its keys against the package's current README (it also supports iOS dark/tinted images), then `dart run flutter_launcher_icons`. Commit the SVG sources (`assets/icon/src/`) with the PNGs: they are the master.

Neighbours that also use the icon - check them, they are often forgotten:

- **Android notification small icon**: a white silhouette on transparent (a `drawable`), not the launcher icon, which shows as a white square. Derive it from `mono.svg` if the app sends notifications.
- **Android 12+ splash**: shows the icon in a circle (`flutter_native_splash` `android_12` section). The same safe zone applies.
- **Play Store**: `play_store_512.png` (32-bit PNG, ≤ 1 MB, square corners: Play applies its mask and shadow). Upload it with the store listing (see the `play-store-aso` skill), with the user's approval. The App Store icon comes from the build.

### 7. Verify on a device

Build, install, and screenshot the real home screen: Android (emulator or device) with a circle-mask launcher, themed icons on, light and dark wallpaper; iOS Simulator home screen in light, dark and tinted (`Edit` > `Customize` on the home screen). `Read` the screenshots. App code changed (pubspec, generated resources): run `./scripts/fverify.sh --fix` before finishing.

## Done means

- The user picked the icon.
- `icon_tool.py export` ends `ICON export ok`.
- Home-screen screenshots exist for Android (adaptive + themed) and iOS (light + dark), and you looked at them.
- SVG sources committed next to the exported PNGs; `fverify` green.
