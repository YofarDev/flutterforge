# Tools

What each step used, and whether to use it again. Update the verdict when a
tool is replaced; add a row when an alternative was tried.

| step | tool | version | verdict | why | alternatives |
|---|---|---|---|---|---|
| capture (macOS) | ffmpeg avfoundation, 60 fps nv12, h264_videotoolbox 80 Mb/s | ffmpeg 8 (ffmpeg-full) | keep | real 60 fps of the window, low CPU | screencapture (no fps control) |
| capture (macOS) | caffeinate -d -u | macOS | keep | keeps the display (and capture device) awake | none |
| stop recorder | SIGINT, wait, kill | n/a | keep | finalises the .mov | kill -9 (blocked, corrupts) |
| stop recorder | kill -9 | n/a | avoid | refused by the agent's safety rules, leaves a broken file | SIGINT |
| harness | Flutter integration_test + scripted fake LLM + canned tools | Flutter 3.x | keep | repeatable takes, exact event timings, no network | external tap/type driving |
| sync | image match of sparse in-app grabs (PXR 0.25 every 250 ms) | pipeline/sync.py | keep | ±17 ms offset, finds the window rect | manual offsets |
| edit | Remotion | 4.0.541 | keep | React edit, events-driven cuts, deterministic renders | DaVinci by hand |
| score | pretty_midi + fluidsynth + MuseScore_General.sf3 | fluidsynth 2.x | keep | original, cut to the bars, no account | Suno (drop-in only) |
| score | Suno or a licensed track | n/a | replace | needs the owner's account; use only as a drop-in `score.wav` | composed score |
| master | pedalboard + pyloudnorm, −14 LUFS | pedalboard 0.9 | keep | streaming loudness, ducking under the voice | ffmpeg loudnorm |
| encode | libx264 CRF 14 master, CRF 22 web + faststart | ffmpeg 8 | keep | small web file for the README | h264_videotoolbox (bigger) |
| sync | summed, range-normalised error curve of every grab over candidate offsets | pipeline/sync.py | keep | 54–102 votes on a mostly static editor UI, drags match within 1–3 frames; per-grab minima alone gave 3 matches and 0.67 s spread | per-grab median (fallback report only) |
| seed art | Pillow composites of the app's own illustrations (sunburst + halftone) | Pillow 11 | keep | fallback when no image model works: free, instant, on-model; panels shaped to the target layout (3:1 rows) | generated art via an image model |
| seed art | OpenRouter / Gemini / Z.AI image models via ~/.config/llm-credentials.json | n/a | avoid | until the keys are fixed: Google key flagged leaked, OpenRouter key invalid, Z.AI no balance (2026-11-10) | Pillow composites |
| harness touches | TestPointer events via handlePointerEventForSource(device) | flutter_test | keep | no live-binding crosshair in the recording | tester.tapAt / startGesture (paints a crosshair) |
| mix | pop hit + per-character typing ticks (typeStart/typeEnd) | pipeline/mixfilm.py | keep | a silent app still gets foley that follows the footage | none |
| capture (macOS) | the machine's `flutter` queue shim with FORGE_NICE=0 + film.json capture.recordOn | flutterforge shim | keep | takes wait their turn behind other projects' test runs without recording an idle display; the take itself runs un-niced | FORGE_QUEUE=0 (skips the owner's queue: avoid) |
| harness lifecycle | SystemChannels.lifecycle: one forwarded `resumed`, then a log-only handler | flutter services | keep | the capture window is never the key window; combat stayed live | tester.binding.handleAppLifecycleStateChanged (protected member) |
| score (drop-in) | the app's own theme, cut on its bar lines found with librosa (local beat regression, outro energy drop as the downbeat) | librosa 0.11 | keep | 20 s excerpt whose last chorus ends exactly on the end card, no splice; the global tempo (112.35) was 1 % off the local one (113.4) | composed storybook score (wrong genre for a pixel game) |

| capture (Android) | scrcpy --no-playback --record .mkv, h264 40 Mb/s, max-fps 60 | scrcpy 5.0.1 | keep | native-size (rounded to 8) VFR recording of a USB phone; mkv survives interruption | adb screenrecord (3 min cap) |
| harness run (Android) | flutter build apk --profile + adb install -r + flutter drive --use-application-binary --keep-app-running | Flutter 3.50 | keep | the only path that never uninstalls the owner's real app | flutter drive alone (avoid: uninstalled the real app) |
| harness (web) | Playwright (playwright-core, system Chrome) + HAR fixtures: `--mode record` once with network, `routeFromHAR(notFound: 'abort')` for every take | playwright-core 1.56 | keep | repeatable takes of a live-data web app with zero network; the app's own JS untouched | live network (non-repeatable), hand-written mocks |
| capture (web) | headless Chrome + CDP Page.startScreencast → concat-demuxer durations → 60 fps CFR libx264 CRF 12 | Chrome 14x, playwright-core 1.56 | keep | the page's own frames at exact 1920×1080, 60 fps in motion, epoch timestamps; no display or permission | headful Chrome + avfoundation (avoid on macOS: full screen hides in a Space, --kiosk ignored) |
| look before render | `build.sh stills`: `remotion render --frames=<mid-section list> --image-format=jpeg` + ffmpeg tile | Remotion 4.0.541 | keep | 7 sections in ~10 s on the smarter-purple-tv film vs minutes for a full render; the agent sees every section before paying for one | full render + contact.jpg only |
| score | `gayageum` style: storybook engine, koto leads, melodies folded onto pyeongjo D E G A B | music/styles/gayageum.py | keep | Korean-themed app (ridangul); re-judge after the full mix | storybook |
| music check | librosa beat times + least-squares even grid (pipeline/beatgrid.py) | librosa 0.11 | keep | catches a wrong drop-in BPM before the render; held on la-cabine (Runway Glow, worst residual 9 ms) | librosa's single tempo number (1 % off on unrot) |
| text check | components log what is readable, qa/readcheck.py renders every 12th frame and times it | Remotion 4.0.541 | keep | measures what the render really shows; on la-cabine it caught a 1.8 s caption that needed 2.3 s; its "overflow" warning on tight line heights is a false alarm | eyeballing stills (cannot judge duration) |
| capture (iOS) | `xcrun simctl io recordVideo --codec=h264 --mask=ignored` on a notch iPhone | Xcode 27 / iOS 26.5 runtime | keep | 60 fps, device pixels, no display or permission needed, starts up to 4 s late | an iPhone with a Dynamic Island (drawn into the picture) |
