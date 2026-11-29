---
name: flutter-lowend-perf
description: Measure and fix how a Flutter app (especially one with Rive animations) performs on low-end Android phones and on iPhones - scripted profile-mode take on a real device, per-screen frame stats, widget-build / paint traces with Dart CPU samples that name the ticker, Rive per-animation cost (census + ablation), per-screen CPU/energy on iPhone with Instruments (xctrace Power Profiler), then fixes such as resting idle Rive loops, adaptive "lite motion" and resting idle screens. Use for "simulate a lower-end phone", "is it smooth on cheap Android", "test perf on my iPhone", "old iPhone", "battery drain", "energy", "profile performance", "jank", "frame drops", "Rive is slow", "measure performance", "optimize for budget devices".
---

# Low-end Android & iPhone performance (Flutter + Rive)

Goal: numbers per screen from the real app, the cause of every slow frame
(and, on iPhone, of every busy idle screen), fixes the owner agreed to, and
the same take re-measured to prove them. Measure first; change nothing in
the app until a measurement points at it.

Files in this skill:

| Path | What |
|---|---|
| `harness/perf_probe.dart` | Frame timings per phase, trace windows (widget builds, `Render*` paints, Dart CPU samples + frame-callback chains), `PERF_MARK` log lines, report to the driver |
| `harness/rive_probe.dart` | Rive census (what ticks per phase) + ablation (cost of each animation) |
| `harness/perf_take_test.dart` | Template take test (the app's scripted path) |
| `harness/perf_driver.dart` | `flutter drive` host side |
| `scripts/perf_run.py` | Safe build → id check → install → drive → report, Android (adb serial) or iPhone (devicectl id); `--power` on iPhone |
| `scripts/perf_report.py` | Report one run or compare two |
| `scripts/power_report.py` | Per-phase CPU % from an xctrace Power Profiler trace (iPhone); compare two |
| `scripts/lowend_avd.sh` | Low-end emulator (read its header: limited value) |
| `lib_templates/` | `MotionBudget` (adaptive lite motion), `LiteMotionScope` + `RiveRest`, its test; `IdleRestZone` (rest an untouched screen on every device) |
| `REFERENCE.md` | Case studies (Android, iPhone), trace reading, Rive runtime facts, harness gotchas |

## Ground rules

- **A real phone beats any emulator/simulator.** Emulator cores run at host
  speed (UI thread as fast as a flagship); the software GPU is 10x slower
  than any phone. The emulator only shows memory/parallelism issues. The iOS
  Simulator renders on the Mac GPU: never measure there.
- **The flagship rule.** Budget Androids are ~3–4x slower on the UI thread.
  On the owner's fast phone, a screen with UI build p50 > ~4 ms or frames
  constantly near 16.7 ms will stutter on low-end devices. Firebase Test Lab
  or a cheap used phone give true numbers; offer them, never upload without
  asking.
- **An "old" iPhone is rarely low-end.** An iPhone SE 3 (A15, 2022) ran the
  case-study app ~2x faster than a 2024 upper-mid Android. Say so with the
  numbers. On iPhones the finding is usually **energy**, not jank: screens
  that redraw at 60 Hz while nothing changes. Measure CPU % per screen
  (`--power`). Only A11/A12-era iPhones (8, X, XR) behave like budget phones.
- **Profile mode only** (`--profile`). Debug numbers are meaningless.
- **Visual trade-offs are the owner's call.** Freezing an ambient loop,
  lowering effects, or making them device-dependent changes the design:
  present the measured cost and options (AskUserQuestion), then implement.
- **Same take before and after.** Compare with `perf_report.py a.json b.json`
  / `power_report.py a.trace b.trace`.

## Device safety (read before touching a phone)

The owner's phone has the real app with their data. `flutter drive` alone
resolves the app id from the project and **uninstalls the real app** when
an install fails, and uninstalls the test app after the run.

1. The perf build gets its own id. Android: a define switches
   `applicationIdSuffix` (Setup 1); `perf_run.py` refuses an APK whose id is
   not exactly `--package`. iOS: `perf_run.py` passes
   `PRODUCT_BUNDLE_IDENTIFIER=<--package>` to `xcodebuild` on the command
   line (the Xcode project is never edited) and refuses a `.app` whose
   `CFBundleIdentifier` differs. Both refuse `--package == --real-package`.
2. Install with `adb install -r` / `devicectl device install app` only; drive
   with `--use-application-binary <apk|.app> --keep-app-running --no-dds`.
   `perf_run.py` does all of this. Never run plain `flutter drive` on the
   owner's phone.
3. Pass defines as separate arguments. In zsh `D="--dart-define=A --dart-define=B"; flutter build $D`
   passes ONE argument → `A="true --dart-define=B"` → no suffix → the
   APK carries the REAL id. Use arrays or the script.
4. Before each run the phone must be unlocked, untouched, with no other
   Flutter app in front: drive attaches to the first Flutter VM it finds
   (it once measured the owner's other app). `perf_run.py` prints the
   foreground app (Android) / the running user apps (iOS). Force-stop
   leftovers of the perf app (it does).
5. Xiaomi/HyperOS asks the owner to accept every USB install: say so.
   `flutter drive --use-application-binary` installs that APK again itself
   (under the APK's own id, so the real app is safe): expect up to two
   prompts on a new build.
6. Share the checkout with nobody during a run: `build/integration_response_data.json`
   is one file per checkout. `perf_run.py` rejects a report older than the run.
7. iOS signing: the perf build may be signed with another of the owner's
   teams (`--team <id>`) when the project's team cannot sign (unaccepted
   program agreement, no development certificate on this Mac); entitlements
   are dropped by default (`--keep-entitlements` to keep): a new bundle id
   rarely has the capabilities, and the take keeps games/push/IAP inert
   anyway. It is a local development install: say which team you used.
   List teams: `security find-identity -v -p codesigning` and the
   `TeamIdentifier` of profiles in `~/Library/Developer/Xcode/UserData/Provisioning Profiles`.

## Setup (once per app)

1. **Android app id suffix.** In `android/app/build.gradle.kts`, decode the
   dart-defines and switch the suffix (an app made for a film capture may
   already have one, e.g. `FILM_CAPTURE` → `.film`: reuse it with
   `perf_run.py --id-define FILM_CAPTURE=true`):

   ```kotlin
   // Top level of the file, with `import java.util.Base64` at the top:
   // inside android {} `java.util` is shadowed, and newer Kotlin fails to
   // infer types in nested lambdas (both broke a build).
   val dartDefines: List<String> = (project.findProperty("dart-defines") as? String).orEmpty()
       .split(",")
       .filter { it.isNotEmpty() }
       .map { encoded: String -> String(Base64.getDecoder().decode(encoded)) }
   val perfCapture: Boolean = dartDefines.contains("PERF_CAPTURE=true")
   android { defaultConfig {
       if (perfCapture) applicationIdSuffix = ".perf"
   } }
   ```
   With product flavors, set the suffix in the flavor the take uses (a
   flavor's `applicationIdSuffix` replaces defaultConfig's) and pass
   `perf_run.py --flavor <name>`:

   ```kotlin
   create("dev") { applicationIdSuffix = if (perfCapture) ".perf" else ".dev" }
   ```
   Check: `aapt dump badging build/app/outputs/flutter-apk/app-profile.apk | head -1`.
   **iOS needs no project change** (bundle id override on the command line).
2. `flutter pub add dev:vm_service` (plus `integration_test` / `flutter_test`
   from the SDK if missing).
3. Copy `harness/perf_probe.dart` (and `rive_probe.dart` for Rive apps) to
   `integration_test/support/`, `harness/perf_driver.dart` to `test_driver/`,
   `harness/perf_take_test.dart` to `integration_test/`.
4. **Write the take** in `perf_take_test.dart`: the app's main path in 5–8
   screens, `probe.mark('<screen>')` at each, 2–3 s idle on each screen
   (idle frames expose loops that never rest). For energy, add one long
   untouched stretch on the screens players leave open (hub, results) with a
   mark AFTER every settle/rest delay (e.g. `homeIdle` at +9 s, `homeAway`
   past an idle-rest delay): a trace window starts at its mark. Reuse an
   existing capture harness (film / store screenshots) if the app has one:
   add the probe to it instead of writing a second take. Make it
   deterministic and offline: returning-user prefs, fake backend/ads/
   purchases, seeded content. Script taps by keys; type answers through
   `binding.testTextInput` (register it so the system keyboard never opens).
   Avoid pausing on a screen with a countdown.
5. `flutter analyze integration_test` clean.
6. **iPhone, first run only:** the profile build advertises the Dart VM
   service over Bonjour, so iOS asks "Allow <app> to find devices on local
   networks?" once per bundle id. Driven takes survive it; a `--power` take
   (no driver) stalls behind it. Ask the owner to tap Allow on the phone
   (`xcrun devicectl device capture screenshot --device <id> --destination x.png`
   shows the screen).

## Workflow

Run from the app root. `S=~/.agents/skills/flutter-lowend-perf/scripts`.
`--device` takes an adb serial (Android) or a `xcrun devicectl list devices`
id (iPhone); add `--team <id>` on iPhone when signing needs it.

**1. Baseline** (owner's phone; optional low-end emulator, `$S/lowend_avd.sh`):
```bash
uv run $S/perf_run.py --device <serial|udid> --package <id>.perf --real-package <id> --tag baseline
```
Read: whole-take jank %, then the per-phase table. Rank screens by jank
and by build p90. A screen whose *idle* phase janks has an ambient cost.
An idle phase with ~60 frames/s means something never rests (energy).

**2. What runs per frame** (trace windows on the worst screens):
```bash
uv run $S/perf_run.py ... --tag trace --define PERF_TRACE=true --define PERF_TRACE_ON=home,play
```
- BeginFrame per frame ≫ BUILD per frame, few widget builds → the cost is
  ticker callbacks (Rive advance + draw encode, AnimationControllers), not
  rebuilds. Go to step 3.
- A widget built ~once per frame → a rebuild loop (setState/stream/
  AnimatedBuilder too high): narrow it (`BlocSelector`, `child:` param,
  `RepaintBoundary`).
- `Render*` entries (paint profiling) ~once per frame with no builds → a
  `CustomPainter(repaint: …)` or a Rive box repaints every frame.
- **Dart CPU samples** (same window): "innermost app/package frame" names
  the app or package function burning the UI thread (`BadgeFramePainter.paint`,
  `rive_native … advanceAndApply`); "frame callbacks" names the ticker that
  scheduled the frame (`Ticker._tick > _AnimationController._tick > …`).
  ~300 samples in 3 s ≈ 10% of one core busy.
- `Canvas::saveLayer` many per frame → Opacity/ShaderMask/BackdropFilter/
  ColorFiltered/ImageFiltered; costly on weak GPUs (raster column).

**3. Rive cost** (Rive apps):
```bash
uv run $S/perf_run.py ... --tag rive --define PERF_RIVE=true
```
The take must call `riveAblation(probe, pump: tester.pump)` on idle screens
(see template). Read the census (share of time each animation ticks per
phase; 1.0 = never rests) and the ablation (UI ms each one costs). In the
case study one menu scene cost 6.4 ms/frame and capped the menu at 36 fps;
four round loops cost ~2 ms each. The ablation toggles rigs: idle-rest
behaviour in the phases right after it is not the app's normal behaviour.

**4. Energy per screen (iPhone)**:
```bash
uv run $S/perf_run.py ... --tag power_before --power 200   # seconds: take length + ~15 s
uv run $S/power_report.py build/perf/power_before.trace build/perf/power_after.trace
```
Builds and installs as usual, then launches the take under Instruments'
Power Profiler + `os_log` (no driver; phases cut at the probe's
`PERF_MARK` log lines). Read `cpu%` per phase: the app's CPU (all threads,
100 = one core). Case study, iPhone SE 3: anything animating at 60 Hz ≈
40–46%; a truly idle screen ≈ 4%. The `cpuImp/gpuImp/dispImp` columns are
Instruments' unitless impacts; per process they often read ~0: trust
`cpu%`. Keep brightness and charging the same between takes; check the
thermal line says Nominal.

**5. Decide with the owner**, show the numbers, give 2–3 options (see the
catalogue), implement the chosen one following the app's architecture
skill, add tests, `flutter analyze`, run affected tests.

**6. Re-measure** the same take, same device, and compare:
```bash
uv run $S/perf_report.py build/perf/baseline.json build/perf/after.json
```
Report to the owner: a before/after table per screen (frames and, on
iPhone, CPU %), what changed visually, what is still slow (with the next
lead), what was not verified.

## Fix catalogue

| Problem (measured) | Fix |
|---|---|
| A Rive scene loops forever on an idle screen | **Rest after idle**: after its intro/event, run N s, then `controller.active = false` (freezes on the current frame, still drawn). Wake on pointer down (`Listener` on the screen), on route becoming current, on app resume. The owner decides N (12 s in the case study). |
| Rive keeps ticking under a covering route / in background | `active = false` when `ModalRoute.isCurrentOf(context) == false` and on `AppLifecycleState.paused/inactive/hidden`. |
| Many small ambient loops (buttons, mascot, flames) | **Adaptive lite motion** (`lib_templates/`): `MotionBudget` watches `FrameTiming`; when 30% of frames go over 16.7 ms in 2 windows of 120 (after 240 warm-up frames) it switches lite for the session. `LiteMotionScope` (InheritedNotifier) above MaterialApp; each Rive wrapper owns a `RiveRest` (`settle` 4–5 s) and calls `wake()` on every trigger, view-model value change, and touch. Loaders opt out (their loop *is* the message). The owner's fast phone may go lite too if it really janks somewhere: show them, let them choose thresholds. |
| An untouched screen redraws forever on a fast device (energy; idle CPU ≈ animating CPU) | **Idle rest zone** (`lib_templates/idle_rest.dart`): wrap the screens players leave open (hub, results; a gameplay route only while it shows results: `active:`) in `IdleRestZone`; after N s with no pointer down (20 s in the case study) `IdleRestZone.of(context)` turns true and every ambient effect rests as under lite motion (Rive after its settle, shader backdrop holds its step, particles freeze, glints/pulses stop). Wakes on touch, resume, route current again. Gameplay screens never get a zone. |
| Rebuild per frame | Narrow the rebuild scope; move animation into a leaf widget or `RepaintBoundary`. |
| Many saveLayers / raster-bound screen | Replace `Opacity` on subtrees with colour alpha or `FadeTransition` on a leaf; avoid stacked `BackdropFilter`; pre-bake glows into images; `RepaintBoundary` around static heavy art. |
| Rive scene too heavy even when needed | Fewer paths/feathers in the art, smaller artboard, `RiveWidget(renderResolution: ...)` for raster cost. |

Rive runtime facts (rive 0.14 / rive_native, verify on upgrades): there is
no frame-rate cap; `active = false` makes `advance` return false and the
ticker stop (last frame stays on screen); `active = true` restarts the
ticker with elapsed reset to 0 (so toggling cannot throttle to 30 fps);
the ticker honours `TickerMode`. Details in REFERENCE.md.

## Pitfalls (each one cost a run)

| Symptom | Cause / fix |
|---|---|
| APK has the real app id | zsh `$D` define string (Device safety 3) |
| Take passes in 10 s, report empty | drive attached to a leftover perf instance: force-stop it |
| Report empty, logs of another app | another Flutter app in front: ask the owner to close it |
| `Failed to connect to VM Service ... network disabled` | the take's HttpOverrides lockdown blocks localhost: `probe.connect()` before it, and `--no-dds` |
| Emulator `offline` after `taskpolicy -b` | background QoS starves qemu: don't |
| Software-GPU emulator timings | 10x slower than any phone: don't use |
| Ablation shows +8 ms when turning a view *off* | the app rested others; toggling woke them. `riveAblation` sets all running first. |
| Report shows phases of a different take | stale `build/integration_response_data.json` (another run in the same checkout): `perf_run.py` now refuses reports older than the run |
| Emulator install "takes" hours, then `device not found` | the emulator hung/died: `lowend_avd.sh --kill`, boot again, rerun |
| Trace lists `FlushOps`/`ReactOnce` as top events | Impeller GLES reactor (emulators, some old GPUs): raster-side work, not widgets. The report filters widgets by the `Dart` category |
| `debugProfileBuildsEnabled` in profile | works in profile; adds overhead: trace runs are for *what*, not *how much* |
| iOS xcodebuild: "Program License Agreement", "No signing certificate", "doesn't include the Game Center capability" | the project's team cannot sign here: `--team <another team>`; entitlements are dropped by default |
| iOS `--power` take stops after a few screens, CPU drops to ~4% | the Local Network prompt covers the app (Setup 6): one tap Allow, rerun |
| iOS: no Dart output with `devicectl process launch --console` | Flutter prints go to os_log only; read them in the trace (`xctrace export … os-log`) or drive the take |
| `xctrace … --all-processes` with Power Profiler fails ("Location Energy Model") | record with `--launch -- <bundle id>` (what `--power` does) |
| Idle phase at 60 fps right after a mark, though the app rests | the rest has a settle (5 s): the window covers the settle. Put a mark after it |
| CPU samples list no app frame | profile (AOT) `resolvedUrl` is a file path: the probe reads the owner's library `package:` URI instead (keep the current probe) |
| Xcode build of the app runs the take | `flutter build ios --config-only --target=<take>` rewrote `Generated.xcconfig`; `perf_run.py` restores it after each iOS run (`flutter build ios --config-only`) |
