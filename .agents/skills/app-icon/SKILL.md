---
name: app-icon
description: Design, critique or fix the launcher icon of a Flutter mobile app (iOS + Android) - concept from the app's purpose and store competitors, SVG directions reviewed on a rendered sheet, the user's pick, then export (opaque iOS 1024, Android adaptive + themed, Play Store 512) and a device check. Use whenever the user mentions an app icon or logo, a launcher / adaptive / themed icon, the Play Store or App Store icon, or says the icon is ugly, cropped, blurry or unreadable, even for a small fix. Also "icône d'app", "logo de l'appli". Not for in-app illustrations or icons, splash screens on their own, store screenshots, or desktop/web favicons.
---

# App icon

An icon is a tiny logo, not a miniature screenshot. It must be recognised in a fraction of a second at the size of a fingertip, next to 20 other icons, on any wallpaper. Everything below serves that.

**Your handicap as an agent: you design blind.** An SVG that reads well as code can look wrong rendered. Never judge an icon you have not rendered and looked at (`Read` the PNG). Never present one to the user that you have not checked on the review sheet. If `uv` or the renderer is missing or fails, stop and report it: never continue blind.

**Taste is the user's call.** You bring directions, evidence and a recommendation; the user picks. Do not ship an icon they have not approved.

## Where to start

| The user wants | Start at |
| --- | --- |
| A new icon, or a redesign | Step 0 |
| A critique of the current icon | Sheet it (step 3), diagnose against the rules, recommend. Ask before redoing anything. |
| Final art exists (PNG/SVG from a designer or a generator) | Step 5 (`trace` it first if you need layers) |
| A wiring or device bug: cropped on Pixel, white square, wrong icon, blurry | Steps 6-7. Fix the layers or config, no redesign. |

"The current icon" is the iOS 1024 in `ios/Runner/Assets.xcassets/AppIcon.appiconset/` (look up its name in `Contents.json`): it is opaque and square, while Android mipmaps are small and sometimes already masked.

## Tool

`scripts/icon_tool.py` (in this skill's folder, run with `uv run`):

```bash
uv run <skill>/scripts/icon_tool.py sheet  --icon icon.svg [--fg fg.svg --bg bg.svg|#RRGGBB] [--mono mono.svg] [--peers a.png b.png ...] [--out build/app_icon/sheet.png]
uv run <skill>/scripts/icon_tool.py board  a.svg b.svg c.svg [--out build/app_icon/board.png]
uv run <skill>/scripts/icon_tool.py export --icon icon.svg [--fg ... --bg ... --mono ...] [--out assets/icon]
uv run <skill>/scripts/icon_tool.py verify [--app .] [--android-name launcher_icon] [--mono]
uv run <skill>/scripts/icon_tool.py glyph  --font Font.ttf --text "A" [--wght 800] [--height 0.55] [--max-width 0.7] [--lift 0.01] [--tracking -0.04] [--fill #FFFFFF] [--bg #RRGGBB] --out a.svg
uv run <skill>/scripts/icon_tool.py trace  --in art.png --out art.svg [--colors 6] [--bw [--invert]]
```

Sources are SVG with `viewBox="0 0 1024 1024"` (or a square PNG), full bleed, **square corners**: every platform applies its own mask.

- `sheet`: the review sheet, split into pages small enough to be seen at 1:1 (image readers downscale big images, which would blur the 29 px row; `Read` every page it lists). It prints `metrics:` for rules 3-5 (contrast, symbol size, thin parts) with a `WARN` when off. With `--fg`, it adds rough previews of the iOS appearances and the Android masks.
- `board`: finalists side by side at 180/60/29 px, light and dark, for the user.
- `export`: writes `assets/icon/*.png` (iOS dark and tinted variants too, when `--fg` is given), prints the `flutter_launcher_icons` config, exits 1 on a blocking problem (transparent iOS icon, foreground outside the Android safe zone, multi-colour monochrome, Play icon over 1 MB).
- `verify`: checks what `flutter_launcher_icons` wrote into the app (opaque iOS files, adaptive XML without inset, themed layer present).
- `glyph`: letters of a real font as an exact SVG path (see Monograms).
- `trace`: vectorises raster art with vtracer, a few flat colours or one colour with `--bw` (`--invert` when the symbol is light on dark).

Last line of every command: `ICON <cmd> ok|fail`.

## Rules for the design

1. **One idea.** One object, symbol, character or single letter. Not a summary of the features. If you need "and" to describe it, it is two ideas.
2. **Silhouette first.** It must stay identifiable as a two-tone cut, in grayscale and blurred (sheet: `silhouette`, `grayscale`, `squint`). Filled shapes beat outlines.
3. **Contrast.** Subject clearly apart from the background, in luminance, not only hue (metric: at least 3:1). Two or three colours, one dominant.
4. **Weight.** Nothing thinner than ~6 % of the canvas (≈60 px at 1024): thin strokes vanish at 29-40 px. Gaps between shapes as generous as the shapes. (Metric: thin parts under 15 % of the symbol.)
5. **Size and placement.** The symbol fills about 55-70 % of the canvas width on iOS, optically centred (often a touch above the geometric centre). On Android the same symbol must shrink into a circle ~61 % of the layer (step 5): a wide or tall symbol that fills 70 % on iOS will look small there, so prefer compact shapes, and check the Android crop before the user picks.
6. **Depth, sparingly.** A soft gradient, one overlap or one light/shadow plane is fine. No fake glass, bevels, lens flares, drop shadows on the canvas edge (iOS 26 and launchers add their own lighting).
7. **No words.** No app name, no slogan: illegible, redundant with the label under the icon, and it does not localise. A single letter is allowed when it *is* the brand.
8. **No screenshots, no photos, no UI** (fake badges, checkmark bubbles, play buttons that read as video apps).
9. **Distinct in its category.** Look at the top icons of the app's store category first. If they are all blue, do not be blue. Avoid the category cliché (a note for notes apps, a lotus for meditation, a dumbbell for fitness) unless you give it a twist that makes it yours.
10. **Store rules.** Play forbids rankings, prices, "free/new/sale" or store badges in the icon; Apple forbids Apple hardware and its own icons. No third-party trademarks.

**Clichés an LLM reaches for - reject them unless the user asks:** a checkmark in a rounded square, a lightning bolt, a gradient blob, a sparkle/star for "AI", a letter in a circle, a brain, a rocket, a generic leaf. They say nothing about this app.

## Workflow

### 0. Intake (one short message for what you cannot find)

- What the app does, for whom, its name, its tone (playful, serious, premium, kids).
- Existing brand: read the theme colours in `lib/` (e.g. `ColorScheme`, `app_colors.dart`), any logo in `assets/`, the current icon (see above).
- Competitors: the 5-10 top apps of its store category. Viewing the store pages is fine; saving their icons as files is a download, so ask, or use one screenshot of a search results page as the peer reference.
- Constraints the user insists on (a mascot, a colour, keep the old shape).

Ask only for what the repo does not tell you.

### 1. Concept

Write a one-line brief: *"<app> helps <who> <do what>; it should feel <tone>; competitors look <x>."* Then list candidate metaphors, cross out the clichés and anything competitors use, and keep **3-4 directions of different kinds**: an object, an abstract mark, a monogram, a character. Every candidate needs a reason to exist that comes from this app (its purpose, its users, its name, its tone): do not pad the list to reach a count, and do not count variations of one idea (same object, other colour) as directions. Three genuinely different directions beat ten near-copies. For each one, write why it fits this app, not what it depicts.

### 2. Draw

For each direction, write `assets/icon/src/<direction>.svg` by hand:

- Geometric primitives and paths, few nodes; no `<text>` (fonts differ per renderer). Letters come from `glyph`, never drawn by hand.
- Full-bleed background rect (opaque), symbol on top, rules above respected.
- Two or three colours from the brief.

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

`Read` every page and write a review per direction that answers, with what you see:

- At 40 px and 29 px, can I still name the subject? (If not: thicker, bigger, fewer parts.)
- In silhouette, grayscale and squint, is there one clear shape?
- On dark wallpaper, do the edges disappear? (A dark icon may need a lighter background or a rim of contrast.)
- Among the peers, does it stand out, and does it look like this app rather than a competitor?
- What do the metrics say, and do they match what I see?
- What can I remove without losing recognition? Remove it.

A review must name what you saw. The difference:

> **Rubber stamp (worthless):** "Reads well at small sizes, good contrast, stands out among peers."
>
> **Real review:** "At 29 px the hourglass reads as a bowtie: the neck (≈40 px at 1024) closes up. Silhouette fine, contrast 4.8:1. Among peers it is the only warm icon, good, but the sand grains are noise below 60 px. Next: neck to 80 px, drop the grains, sand as one solid wedge."

Iterate at most 3 rounds per direction; drop the weak ones rather than polishing them. Keep `build/` out of git.

### 4. User choice

Before showing anything, draft the Android foreground of each finalist (step 5) and sheet it with `--fg --bg`: the user should see the circle crop before falling for a symbol that has to shrink.

Then make the board and give the user **file paths** (in a terminal they cannot see what you `Read`; on macOS you may also `open` the board):

```bash
uv run <skill>/scripts/icon_tool.py board assets/icon/src/a.svg assets/icon/src/b.svg assets/icon/src/c.svg
```

For each of the 2-3 finalists: one line on the idea, the path of its sheet. Then your recommendation and why. Ask them to pick (or to combine). Iterate on their feedback with the same tools.

### 5. Platform variants of the chosen icon

- **Android adaptive** (API 26+): `fg.svg` = the symbol on transparent; `bg` = a flat colour or a simple SVG. The layer is 108 dp; a mask shows at most the inner 72 dp and every mask keeps the central **66 dp** zone - keep the essential artwork inside a 66 dp circle (the docs say "66 × 66 dp", but a circle mask is only 72 dp wide, so the corners of that square are cut: treat it as a circle). Sheet: `safe zone`; `export` checks it. Launchers move the layers for parallax, so the background must extend to the edges.
  For a monogram, regenerate the layer with `glyph` without `--bg`, smaller: start at `--height 0.4 --max-width 0.45`.
- **Android themed** (13+): `mono.svg` = the same silhouette in one flat colour on transparent, same safe zone. Android tints it; details made of colour differences disappear, so design it as a shape.
- **iOS**: the 1024 icon must be **opaque**. iOS 26 has six appearances: default, dark, clear light, clear dark, tinted light, tinted dark. The system derives whatever you do not supply, from the flat icon, which works when the symbol stands on a plain background and fails when the idea depends on the background colour. Two levels of production:
  - **Default (Flutter, always)**: the opaque 1024 plus the dark (symbol on transparent: iOS draws the dark backdrop) and tinted (same, grayscale) images that `export` writes from `--fg`. `flutter_launcher_icons` takes all three. Clear modes stay system-derived. The `iOS appearances` row of the sheet is an approximation: confirm on the Simulator in step 7.
  - **Layered (Icon Composer, when it pays off)**: when the icon is a symbol on a background and the user wants control over glass, specular and clear modes, the user builds a `.icon` in Icon Composer (Xcode 26) from the same SVG layers (`bg`, `fg`) and adds it to the Runner target. `flutter_launcher_icons` does not produce or manage `.icon` files; after that, keep it out of the iOS part of its config so it does not overwrite the asset catalogue. Propose it; do not drive Icon Composer yourself.

Sheet them all together:

```bash
uv run <skill>/scripts/icon_tool.py sheet --icon icon.svg --fg fg.svg --bg '#RRGGBB' --mono mono.svg --peers ...
```

### 6. Export and wire

```bash
uv run <skill>/scripts/icon_tool.py export --icon icon.svg --fg fg.svg --bg '#RRGGBB' --mono mono.svg --out assets/icon
flutter pub add dev:flutter_launcher_icons
```

Put the printed config in `pubspec.yaml` (or `flutter_launcher_icons.yaml`), check its keys against the package's current README, then `dart run flutter_launcher_icons`. Keep `adaptive_icon_foreground_inset: 0`: the package otherwise shrinks the foreground and monochrome layers by 16 %, on top of the safe zone our layers already respect. Then check what it wrote:

```bash
uv run <skill>/scripts/icon_tool.py verify --app . --mono
```

Commit the SVG sources (`assets/icon/src/`) with the PNGs: they are the master.

Neighbours that also use the icon - check them, they are often forgotten:

- **Android notification small icon**: a white silhouette on transparent (a `drawable`), not the launcher icon, which shows as a white square. Derive it from `mono.svg` if the app sends notifications.
- **Android 12+ splash**: shows the icon in a circle (`flutter_native_splash` `android_12` section). The same safe zone applies.
- **Play Store**: `play_store_512.png` (32-bit PNG, ≤ 1 MB, square corners: Play applies its mask and shadow). Upload it with the store listing, with the user's approval (the `play-store-aso` skill, if present, does it). The App Store icon comes from the build.

### 7. Verify on a device

Build, install, and screenshot the real home screen, then `Read` the screenshots:

- **Android** (emulator or device, `adb`): a circle-mask launcher, light and dark (`adb shell cmd uimode night yes|no`), themed icons on (a manual toggle in wallpaper settings on most launchers: ask the user, or say it is unchecked).
- **iOS** (Mac only, Simulator): light and dark are scriptable (`xcrun simctl ui booted appearance dark|light`); tinted and clear need `Edit` > `Customize` on the home screen, by hand: ask the user to switch them, or to send screenshots.

What you cannot reach (no Mac, no device, a manual step the user skipped), report as **unverified**, by platform and appearance. Do not claim it.

If the project has a gate (FlutterForge: `./scripts/fverify.sh --fix`), run it after changing the pubspec or the generated resources.

## Done means

- The user picked the icon.
- `icon_tool.py export` and `icon_tool.py verify` end `ok`.
- Home-screen screenshots you looked at, for every platform and appearance you could reach; the rest listed as unverified.
- SVG sources committed next to the exported PNGs; the project's gate green, if it has one.
