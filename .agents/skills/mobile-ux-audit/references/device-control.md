# Device control and measurement

Read this in Step 0. It has the commands for driving an emulator or simulator during the audit and for measuring what a screenshot cannot give. Do not reinvent them.

- If your harness has device tools (screenshot, tap, UI tree), use them; the commands below are the fallback and say what each does.
- Always name the device (`-s "$S"`, or a UDID): more than one may be attached, and one of them can be somebody's phone.
- Commands vary by Android version and vendor. When one fails, report that instead of trying variants until one works.

## Android (adb)

`S` is the serial from `adb devices -l`. Take an emulator serial over a physical device.

### Profile and baseline (record in the inventory)

```bash
adb -s "$S" shell '
  echo "model=$(getprop ro.product.model) android=$(getprop ro.build.version.release) api=$(getprop ro.build.version.sdk)"
  echo "locale=$(settings get system system_locales)"
  wm size; wm density
  echo "night=$(cmd uimode night)"
  echo "font_scale=$(settings get system font_scale)"
  cmd overlay list | grep -i navbar
'
```

`wm density` gives the conversion for every measurement: `dp = px * 160 / density` (an `Override density` counts, else the `Physical density`). Keep the values you will have to restore: night mode, `font_scale` (`null` or a number), and the navigation overlay marked `[x]`, if any.

### Screen and input

```bash
adb -s "$S" exec-out screencap -p > ./ux-audit/screens/03-home-empty.png
adb -s "$S" shell input tap 540 1200                      # long press: swipe to the same point, 600 ms
adb -s "$S" shell input swipe 540 1500 540 400 300        # x1 y1 x2 y2, duration in ms
adb -s "$S" shell input text "hello%sworld"               # %s is a space
adb -s "$S" shell input keyevent KEYCODE_BACK             # also KEYCODE_HOME, KEYCODE_ENTER, KEYCODE_APP_SWITCH
adb -s "$S" shell am start -n <package>/.MainActivity     # or the activity the user named
```

Right after a tap or a launch, a screenshot can catch a blank or half-drawn frame, even once the activity is resumed. Let the screen settle first: the dump in the next section waits for the UI to go idle, so taking it before the screenshot paces the capture.

### The accessibility tree

```bash
uv run python -I <skill>/scripts/a11y_report.py --serial "$S"
```

One row per labelled or tappable element, in traversal order, with bounds in px and sizes in dp. It flags `UNLABELED` (tappable, nothing for a screen reader to announce) and `SMALL` (tappable and under 48dp). Use it for touch targets, labels, roles and spacing; judge composition, hierarchy and polish on the screenshot.

- Keep a dump as evidence with `adb -s "$S" exec-out uiautomator dump /dev/tty > file.xml`, then run the script on the file with `--dpi <density>`.
- `SMALL` is a lead. Compose and some widgets enlarge the touch area beyond a node's bounds, so confirm before reporting it.
- When the screen never goes idle (a looping animation) the dump fails. The script says so: judge that screen from the screenshot and mark its target sizes `Not measured`.

### Dimensions: change, then restore

Changing device settings is not changing the app. Restore everything at the end.

| Dimension | Change | Restore |
| --- | --- | --- |
| Dark mode | `cmd uimode night yes`, then `no` | `cmd uimode night <baseline: yes, no or auto>` |
| Text size | `settings put system font_scale 1.3` (then 1.5 to 2.0) | a number was read: put it back. `null` was read: `settings delete system font_scale` |
| Layout size | `wm density 400` (more dp packed on the same screen), `wm size 720x1280` | `wm density reset`, `wm size reset` |
| Navigation | `cmd overlay enable-exclusive com.android.internal.systemui.navbar.threebutton` (or `.gestural`) | a `[x]` overlay was read: `enable-exclusive` it. None was: `cmd overlay disable` the one you enabled |
| Offline | `svc wifi disable`, `svc data disable` | `svc wifi enable`, `svc data enable` |

Use `enable-exclusive`, not `enable`: `enable` leaves the previous navigation overlay on as well.

### Screen reader (optional, Android)

Only on key screens, and only if TalkBack is on the image.

```bash
adb -s "$S" shell pm list packages | grep -i talkback        # nothing: screen-reader checks are Not tested
adb -s "$S" shell settings get secure enabled_accessibility_services   # save this
adb -s "$S" shell settings put secure enabled_accessibility_services com.google.android.marvin.talkback/com.google.android.marvin.talkback.TalkBackService
adb -s "$S" shell settings put secure accessibility_enabled 1
```

- Take a screenshot to confirm it took effect. The first start opens a tutorial: leave it with `KEYCODE_HOME`.
- With TalkBack on, a single `input tap` moves the focus to what is under the finger instead of activating it, and a quick double tap activates. Screenshot after each single tap: the focus outline is what gets read next, and its position matches a row of the tree.
- Restore with `settings put secure accessibility_enabled 0`, then put the saved services back (`settings delete secure enabled_accessibility_services` if it was `null`).

### States that change data: ask first

- **First run, onboarding:** `pm clear <package>` deletes everything the app stored (logins, caches, drafts). Uninstalling does the same.
- **Permission denied:** `pm revoke <package> android.permission.CAMERA` (the app process is killed); `pm grant` gives it back. Never `pm reset-permissions`: it resets every app on the device.

## iOS simulator (xcrun simctl, idb)

### Profile and baseline

```bash
xcrun simctl list devices booted
xcrun simctl ui booted appearance            # light, dark, unsupported
xcrun simctl ui booted content_size          # normally large
xcrun simctl ui booted increase_contrast     # enabled, disabled, unsupported
```

Screenshots are in pixels, `idb` frames in points. The scale is the screenshot width divided by the device width in points (1179 px / 393 pt = 3 on an iPhone 15).

### Install, launch, capture

```bash
xcrun simctl install booted build/ios/iphonesimulator/Runner.app
xcrun simctl launch booted <bundle id>
xcrun simctl terminate booted <bundle id>
xcrun simctl io booted screenshot ./ux-audit/screens/03-home-empty.png
```

### Dimensions: change, then restore

| Dimension | Change | Restore |
| --- | --- | --- |
| Appearance | `xcrun simctl ui booted appearance dark`, then `light` | `appearance <baseline>` |
| Text size | `xcrun simctl ui booted content_size accessibility-large` (from `extra-small` to `extra-extra-extra-large`, then `accessibility-medium` to `accessibility-extra-extra-extra-large`) | `content_size <baseline>` |
| Contrast | `xcrun simctl ui booted increase_contrast enabled` | `increase_contrast <baseline>` |
| Permissions | `xcrun simctl privacy booted reset all <bundle id>` (ask again on next use), `revoke all <bundle id>`, `grant all <bundle id>`; a change can terminate the app | `grant`, or `reset`, what you changed |
| First run | `xcrun simctl uninstall booted <bundle id>`, then install again. It deletes the app's data: ask first | reinstall |

### Input and the accessibility tree

`simctl` cannot tap, type or read the accessibility tree. `idb` can (the companion with `brew install idb-companion`, the Python client `fb-idb`):

```bash
idb ui tap --udid booted 200 400
idb ui swipe --udid booted 200 600 200 200 --duration 0.3
idb ui text --udid booted "hello"
idb ui describe-all --udid booted     # one JSON object per element: AXLabel, AXValue, type, frame (in points)
```

Without `idb` or a harness tool that drives the simulator, there is no input and no tree on iOS. Audit the states that launching the app reaches, and mark touch-target sizes, labels and reading order `Not tested` instead of guessing.

## Contrast from screenshots

```bash
uv run <skill>/scripts/contrast.py ./ux-audit/screens/03-home-empty.png "subtitle=[48,220][448,256]" "cta=40,1400,640,88"
```

- Patches are in image pixels, as `X,Y,W,H` or as the `[x1,y1][x2,y2]` bounds printed by `a11y_report.py`. On iOS, multiply `idb` points by the scale.
- One run of text per patch, with the text filling at least a few percent of it. A patch that caught two elements reports the wrong pair, so read the printed colours: they must be the ones you meant. If not, tighten the patch or point `--bg X,Y,W,H` at a clean area of the background.
- Text over an image or a gradient gets a warning: there is no single background. Measure the lowest-contrast spot with `--bg`, or report the range.
- Thresholds: 4.5:1 for text; 3:1 for large text (about 24sp or 24pt, 19 bold) and for icons and control boundaries that carry meaning. Disabled elements are exempt, placeholders are text. Say which threshold a finding uses.
