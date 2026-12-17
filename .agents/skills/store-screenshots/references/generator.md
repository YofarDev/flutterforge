# Generator reference (`app_store_promo_generator.py`)

Loaded on demand from `SKILL.md`. The generator only typesets and composes what it is
given: real captures, per-locale copy and a theme.

## Location and run

- Script: `scripts/app_store_promo_generator.py` in this skill (source of truth,
  versioned in the FlutterForge repo). `~/.script4me/scripts/app_store_promo_generator.py`
  is a symlink to it, so `s4m` and the Script4Me app run this copy. New machine:
  `ln -s <this skill>/scripts/app_store_promo_generator.py ~/.script4me/scripts/`.
- Run: `s4m run app_store_promo_generator.py <promo.json> [--param k=v]... --output-dir <dir>`.
  Params: `locales=fr-FR,de-DE`, `slides=hook,cards`, `devices=phone,tablet10`,
  `assets=screenshots,feature,creative` (only these groups), `output_format=png|jpg`, `skip_feature_graphic=true`, `export=true`, `strict=true`,
  `keep_html=true`, `browser=chrome|chromium|<path>`, `workers=1-4` (browsers rendering at once,
  default 1; `fshots render` passes up to 4).
- Re-renders are incremental: a finished image is reused when its document (copy, theme, the
  files it shows) and this script are unchanged, with the QA issues it had. The cache is
  `SCRIPT4ME_CACHE_DIR` (`fshots`: `<work_dir>/cache`), else `<output-dir>/.cache`; entries
  unused for 14 days are dropped, and `SCRIPT4ME_NO_CACHE=1` renders everything.
- Output: `<output-dir>/app_store_promo_generator/<slug>/<run>/` with
  `<locale>/<device>/NN_<slide>.png`, `<locale>/feature_graphic.png`,
  `<locale>/creative_<asset>.png`, `contact_*.jpg`,
  `qa_report.md|json`. The last stdout line is `PROMO_RESULT {json}`. Exit 1 on QA errors
  (or on warnings with `strict`).
- Renderer: Playwright driving the installed Google Chrome (falls back to Playwright's
  Chromium). The first run installs `playwright` into the Script4Me env (~2 min).
- `fshots.sh render` runs the same script for the App Store path. See `fshots.md` and `apple-sizes.md`.
- `slides=` is preview-only. Remove it before export. A mismatched configured count or QA error blocks export across the batch. With `strict=true` warnings block it too. Inspect the final process exit status.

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

Canvases: `phone` 1080×1920 (default), `phone_landscape` 1920×1080 or `WxH`.
Play tablets have their own path: "Play tablet sets" below.

## App Store creative assets (header, search results)

Shown on iOS 27 and later. All optional for Apple. Add to the iPhone promo config only (one
promo per app holds them), then `fshots.sh render` installs them in
`assets/appstore/<version>/<locale>/creative/`, `qa` checks them and `copy-check` covers their
copy. With `export=true` they go to `<export_dir>/<locale>/creative/`. `assets=creative`
renders nothing else.

```json
"creative_assets": {
  "header": {"screens": ["quiz", "album"], "copy": "header"},
  "search": {"screens": ["quiz", "album", "results"], "copy": "search"}
}
```

| Asset | Canvas | Art safe area (x, y, w, h) | Default layout |
|---|---|---|---|
| `header` | 3840×1646 | 1097, 493, 1646, 661 | `creative_center` |
| `search` | 3840×2560 | 836, 765, 2168, 1030 | `creative_split` |
| `universal` (fills both slots) | 5244×2950 | 1921, 660, 1402, 962 (above the middle) | `creative_center` |

Source: [Apple's specifications](https://developer.apple.com/help/app-store-connect/reference/app-information/creative-assets-specifications),
checked 2026-12-16 and against `asc asset-library specs`. Always written as opaque PNG.

- `creative_center`: text in the safe area, one or two screens beside it in the area Apple may crop.
- `creative_split`: text left in the safe area, main screen right and centred on it; a second and a
  third screen on the sides. The main phone is taller than the safe area, so its top and bottom may
  be cropped: choose a screen whose point is in the middle, or set `params.h` to 1 to fit it whole.
- `creative_custom`: `layers` only. Layer coordinates are fractions of the **safe area**: below 0
  or above 1 reaches outside it.
- Without `copy` the asset has no text. Otherwise write its own short line: the safe area is
  small and the name and subtitle already stand next to it.
- `params`: `h`, `side_h`, `x`, `side_x`, `rotate`. Text: `headline_size`, `headline_min`,
  `sub_size`, `sub_min` in % of the safe area's height, `max_lines`, on the asset or in its `text`;
  `text_w` and `align` on the asset.

Look at `contact_creative.jpg`: it outlines the safe area. Then check App Store Connect's preview
tool, the only place that shows the real crops per device.

## Play tablet sets

Capture real Android tablet UI for each selected device and language. Put opaque PNGs
under `screens/<locale>/tablet7/<id>.png` and `screens/<locale>/tablet10/<id>.png`.
Choose the sequence independently of phone slides. Add the following keys to the promo config.

```json
{
  "output": {"devices": ["phone", "tablet7", "tablet10"], "format": "png"},
  "tablets": {
    "tablet7": ["library", "detail", "editor", "history"],
    "tablet10": ["workspace", "compare", "editor", "history"]
  }
}
```

These presets require dedicated files, including on migration from old phone layouts.
The renderer contains the full capture on a plain theme background without captions,
device frames or stretching. Portrait canvases are 1080×1920 and 1440×2560 respectively.
Landscape captures reverse the dimensions. Provide four to eight screens per device.

Use these surfaces: the same shape as the canvas, so nothing is padded, and 600 and 800 dp wide.

| Set | Pixels | Pixel ratio | Android density |
|---|---|---|---|
| tablet7 | 1080×1920 | 1.8 | 288 |
| tablet10 | 1440×2560 | 1.8 | 288 |

Two ways to capture them:

- **Harness on macOS** (no emulator; unrot shot its tablet set this way, with `tool/capture_store.sh`):
  run `flutter test <harness> -d macos` directly with `--dart-define=DEVICE=tablet7` (or `tablet10`),
  `OUT`, `LOCALES`. The harness sets the surface from `DEVICE` through `tester.view.physicalSize` and
  `devicePixelRatio`: start from `_spec` in `unrot/integration_test/store_capture_test.dart` and **add
  both cases from the table**. An unknown `DEVICE` falls back to the phone there, and the pixel size of
  tablet7 would not reveal it. Then copy the files to `screens/<locale>/tablet7/<id>.png` and
  `tablet10/`. Do not put the Play promo in a `store_shots.yaml` device: `fshots render` empties
  `screens/<locale>/` first. Widgets that adapt to the platform must look like Android: check them.
- **Android emulator**, for adb-based scripts: boot one tablet AVD on its own port, then
  `adb -s <serial> shell wm size 1440x2560` and `adb -s <serial> shell wm density 288`.
  `settings put system user_rotation 1` turns it to landscape. Always pass `-s`: the owner's phone or
  another session's emulator may be connected. Finish with `wm size reset` and `wm density reset`.

A capture of another shape (a 16:10 tablet) is padded with the theme's background colour.
Verify responsive layout and reading order in the contact sheets. For a phone preview
pass `devices=phone` with `slides=`. For tablet-only renders skip the feature graphic.
See [Google's large-screen guidance](https://support.google.com/googleplay/android-developer/answer/9866151?hl=en).

