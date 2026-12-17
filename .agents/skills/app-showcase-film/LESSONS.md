# Lessons

Open technical lessons from past films: read all of this before starting a film.
Add an entry the moment a problem is solved (not at the end: a compaction can
lose it). A lesson seen twice must be promoted into the machinery (a preflight
line in SKILL.md, a check in qa/, a template default or a capture/harness
guide), marked `promoted: <where>`, and moved to `LESSONS-archive.md` (the
promoted ones: read them only when a check or default looks wrong). If an
archived problem happens again, move the lesson back here with the new `seen:`
line and `promoted: no`: the machinery did not hold. `scripts/lint_memory.py`
enforces all of this.

Fields: platform (macos | android | ios-sim | web | any), phase (capture |
harness | sync | edit | music | mix | render), symptom, cause, fix, seen (one
line per occurrence: film, date), promoted (no | where).

### Generated stills blocked by dead provider keys
- platform: any
- phase: harness
- symptom: the owner picked "generate illustrations" for seed photos, but every image provider in ~/.config/llm-credentials.json failed (Google key "reported as leaked", OpenRouter "User not found", Z.AI no balance)
- cause: image generation was offered at Gate 1 without probing the keys first
- fix: probe the image providers (a models listing or 1-token call) before offering generated art at Gate 1; fallback that worked: composite the app's own illustrations onto pop-art backgrounds with Pillow (film/assets/), swap in real art later and re-shoot only that run
- seen: comic_bubble film, 2026-11-10
- promoted: no

### Test crosshair painted on the app
- platform: any
- phase: harness
- symptom: a green crosshair follows every tap and drag in the recording
- cause: LiveTestWidgetsFlutterBinding paints a marker for every pointer with source `test` (tester.tapAt / startGesture); no switch turns it off
- fix: set `binding.shouldPropagateDevicePointerEvents = true` and send `TestPointer` down/move/up through `binding.handlePointerEventForSource(e, source: TestBindingEventSource.device)`; draw your own touch marks in the edit from logged `tap`/`dragPoint` events
- seen: comic_bubble film, 2026-11-10
- promoted: no

### ffmpeg returns a frame or two short of -t
- platform: any
- phase: sync
- symptom: regress/yofardev.sh FAIL "sync offset … vs master" on near-static takes; sync printed votes=3–7, n=1 where the master had n=21
- cause: sync.py required each 2.4 s window to hold round(2.4·fps) = 144 frames; ffmpeg -ss/-t often decodes 143, so almost every grab was skipped
- fix: compare windows on round(2.4·fps) − 2 frames; when votes drop far below the grab count, suspect the window length before the matcher
- seen: comic_bubble film, 2026-11-10
- promoted: no

### Clock epoch taken before the run clock started
- platform: any
- phase: harness
- symptom: check_take reported a 5 s "frozen" stretch and blank frames; the recording showed the app seconds behind the logged events (home screen at run 14.5 s)
- cause: the harness read clockStartEpochMs = DateTime.now() before boot and warm-up, but started its Stopwatch (ms 0) later, so every timeline ms pointed seconds too early in the recording
- fix: take the epoch in the same statement block that starts the Stopwatch; when the video lags the events by a constant, suspect this before blaming the app or the recorder
- seen: comic_bubble film, 2026-11-10
- promoted: no

### Drag grabbed the wrong handle
- platform: any
- phase: harness
- symptom: a scripted "move the bubble" drag resized it instead (the bubble grew wider, never moved); found only by looking at clip frames
- cause: the harness dragged from the centre of the item widget, whose box also holds resize handles; its centre sat on one
- fix: drag from the gesture detector's own key (here `bubble_body_<id>`), and check one frame after every new kind of gesture before recording the rest
- seen: comic_bubble film, 2026-11-10
- promoted: no

### Widget size is in local units under a zoomed canvas
- platform: any
- phase: harness
- symptom: taps on strip panels landed at x=550 of a 558-wide window and tail drags went off-screen; the panel never got selected
- cause: the harness built panel rects as `localToGlobal(Offset.zero) & box.size`; under an InteractiveViewer scale the box size is in document units, ~6× too big
- fix: map both corners through `localToGlobal` (or use `tester.getRect`) for anything inside a transformed canvas
- seen: comic_bubble film, 2026-11-10
- promoted: no

### App switches its animation off under FLUTTER_TEST
- platform: any
- phase: harness
- symptom: risk of a take with static Rive fallbacks, no shader FX, no route transitions and no ambient motion
- cause: the app gates FX, Rive, route transitions and ambient motion on Platform.environment['FLUTTER_TEST'] (set for flutter_tester); the macOS app that `flutter test -d macos` launches does not get it (the harness logged FLUTTER_TEST=null), but other launch paths may
- fix: grep the app for FLUTTER_TEST and test-only switches during recon; log the variable from the harness; force the app's own debug overrides anyway (unrot: FxScope/GameRoutes/MotionGate overrides, FxBoot.debugFirstFrame, --dart-define=UNROT_RIVE_TEST_RENDERING=true)
- seen: unrot film, 2026-11-20
- promoted: no

### macOS privacy prompt over the capture display
- platform: macos
- phase: capture
- symptom: a system alert ('"Claude" is requesting to bypass the system private window picker and directly access your screen and audio', Allow / Open System Settings) sat over the app for a whole take; check_take said OK
- cause: macOS 26 periodically asks again before an app (the agent's host, parent of ffmpeg) may use the legacy screen capture API; the alert opened on the recorded display
- fix: look at a contact sheet of the first take (QA does not see overlays); the owner clicks Allow (a security setting: never the agent), then re-shoot
- seen: unrot film, 2026-11-20
- promoted: no

### Debug-only UI shows in a take
- platform: any
- phase: harness
- symptom: the hub showed 'Rive stress (dev)', 'Design lab (dev)' and 'Device profile (dev)' buttons
- cause: integration tests run a debug build; the app shows dev entries whenever !kReleaseMode
- fix: list debug-only UI during recon and give the app a define that hides it (unrot: --dart-define=UNROT_HIDE_DEV_ENTRIES=true, HomePage.hideDevEntriesDefine)
- seen: unrot film, 2026-11-20
- promoted: no

### Scaled CDP grabs turn into thumbnails mid-run
- platform: web
- phase: harness
- symptom: after a debug page.screenshot, every later grab came back as a tiny image in the top-left corner of a grey 480×270 frame (and the debug PNGs were tiled mosaics)
- cause: `Page.captureScreenshot` with `clip.scale` changes the page's device metrics for the grab; a concurrent full screenshot left them mixed
- fix: grab full size (`format: 'jpeg', quality: 80`, no clip) and downscale to grab size on the host (Pillow BOX); ~20–50 ms per 1080p grab
- seen: smarter-purple-tv film, 2026-11-22
- promoted: no

### Replayed fixture misses time-busted image URLs
- platform: web
- phase: harness
- symptom: replay aborted 34 thumbnail requests after the app re-rendered its grid (a theme change), though the same images were in the HAR
- cause: the app appends a time-based cache-bust query (`?<minutes>`) to thumbnail URLs; `routeFromHAR` matches the full URL
- fix: on top of routeFromHAR, a route for image URLs with a query that serves the HAR's image body by path (query stripped)
- seen: smarter-purple-tv film, 2026-11-22
- promoted: no

### Chrome never shows up on the capture display
- platform: web
- phase: capture
- symptom: the take recorded the display's other content (a film playing, then the wallpaper); the page measured 1920×963, then 1920×992, 1920×1024 instead of 1920×1080
- cause: under Playwright on macOS `--kiosk` is ignored; CDP `windowState: 'fullscreen'` reports success but parks the window in its own hidden Space and keeps the toolbar or title bar; element full screen is refused ("not granted") for a window that is not key; the display's menu bar caps a normal window below 1080
- fix: record headless instead: `--window-size=1920,1080`, CDP `Page.startScreencast` (jpeg q92, everyNthFrame 1) gives the compositor's own frames at 60 fps while anything moves (median Δt 16.7 ms) and nothing while still; timestamps are epoch seconds (2 ms from Date.now); hold each frame until the next one (concat demuxer durations, last one held to the run's end) → 60 fps CFR mp4 + .recstart; take the sync grabs from the same frames. No display, no permission prompt, nothing to cover the window
- seen: smarter-purple-tv film, 2026-11-22
- promoted: no

### avfoundation screen indexes changed between two grabs
- platform: macos
- phase: capture
- symptom: `1:none` showed the free display, ten minutes later it showed the owner's main screen and `2:none` the free one
- cause: unclear (displays rearranged, or a full-screen Space being closed); the list order is not tied to the display
- fix: grab one frame of the device right before every take session, never trust an index from earlier
- seen: smarter-purple-tv film, 2026-11-22
- promoted: no

### A resting app gives scrcpy nothing to record
- platform: android
- phase: capture
- symptom: sync found no grab ("best rect score 0.03"); check_take reported frozen stretches everywhere; the recstart estimate was seconds late
- cause: the app draws no frame while idle (by design), and scrcpy's VFR recording only holds frames on change, so the file ends at the last change (stop − duration lands late) and short sync slices hold no frame at all
- fix: the harness overlays a 1×1 px "heartbeat" in a corner that changes every frame (ridangul integration_test/support/film_heartbeat.dart), and sync.frames_at reads at least 0.5 s and keeps the frames asked for; the vote window reads 2.6 s for its 2.4 s span
- seen: ridangul film, 2026-11-26
- promoted: no

### Template clipAspect 9:16 on a 20:9 phone
- platform: android
- phase: sync
- symptom: the clip encode failed (ffmpeg exit 234) on a crop wider than the recording (crop=1346:2392:-132)
- cause: the film template sets clipAspect [9, 16]; a tall phone's content is ~20:9, so the forced aspect is wider than the screen
- fix: drop clipAspect for phone captures (the clip keeps the content rect)
- seen: ridangul film, 2026-11-26
- promoted: no

### Android's "Viewing full screen" hint over the first take
- platform: android
- phase: capture
- symptom: the first take showed a system card "Viewing full screen · Got it" over a dimmed app
- cause: the harness's immersiveSticky mode triggers Android's one-time hint for a new app id
- fix: on an emulator, `adb shell settings put secure immersive_mode_confirmations confirmed`; on the owner's phone, ask them to tap "Got it" once before the takes
- seen: ridangul film, 2026-11-26
- promoted: no

### Google font with many subsets times out the render
- platform: any
- phase: render
- symptom: "Timeout (30000ms) exceeded rendering the component initially" with ~95 open "Fetching Gowun Batang font" handles
- cause: @remotion/google-fonts loads every unicode-range subset of a CJK/Hangul family (95 for Gowun Batang)
- fix: load the app's own font file from public/ with FontFace + delayRender (ridangul film/video/src/lib/theme.ts), or pass `subsets` explicitly; Pretendard covers Hangul and Latin in one file
- seen: ridangul film, 2026-11-26
- promoted: no

### Black Dynamic Island in a simulator recording
- platform: ios-sim
- phase: capture
- symptom: every frame of a `simctl io recordVideo` take has a black pill at the top, and sync finds the app rect 6 px too small with a low score (0.61)
- cause: the simulator's SpringBoard draws the island as pixels; `--mask=ignored` only removes the corner / notch mask (tried: the island stays)
- fix: film on a device type with a notch instead (iPhone 14 Plus, 428x926 points, 1284x2778): the notch is mask only, so the top of the recording is the app's own background and sync scores 0.95+
- seen: la-cabine film, 2026-12-16
- promoted: no

### contentSize is in logical points on the iOS simulator
- platform: ios-sim
- phase: capture
- symptom: check_take FAIL "the app view is 440x956 but film.json contentSize is 1320x2868", with advice about a macOS title bar
- cause: contentSize was filled in device pixels; check_take compares it with the Flutter view's logical size
- fix: contentSize = logical size (440x956), recordSize = pixels (1320x2868); a good take can be re-checked and published without re-recording
- seen: la-cabine film, 2026-12-16
- promoted: no

### Black bars around every clip after a new capture backend
- platform: any
- phase: edit
- symptom: the app sits letterboxed inside the phone frame and inside photo crops in all stills
- cause: film.json had no `clipAspect`, so the edit used the template's 9:16 while the clips were 1272x2768
- fix: set `clipAspect` to the size of work/clips/<tag>.mp4 right after the first synced take
- seen: la-cabine film, 2026-12-16
- promoted: no

### The app refuses the tap because two fakes disagree
- platform: any
- phase: harness
- symptom: Generate answered "The price or selection changed" in the take; the next waitFor timed out 25 s later
- cause: a fake wallet returned a fixed price (4) while the fake pricing service showed another one (8), and the app checks both at the tap
- fix: one source per value in the fakes (the wallet reads the registered pricing); when a run times out, look at the last frame of the recording before the log
- seen: la-cabine film, 2026-12-16
- promoted: no

### End card stands still and fails the master check
- platform: any
- phase: edit
- symptom: check_film FAIL "frozen picture 42.12-45.32s" after a full render
- cause: the end card's lines land in the first second, then nothing moves for 3 s; stills and the preview do not show it
- fix: a slow push on the whole card (scale 1 to 1.05 over the section); loosen nothing in the check
- seen: la-cabine film, 2026-12-16
- promoted: no

### Translated captions run into the phone
- platform: any
- phase: edit
- symptom: French lines 20 % longer than the English ones covered the phone and left the frame
- cause: caption sizes were tuned to the first language and written in the scenes
- fix: text and sizes per language in video/src/copy.ts; check three stills with the old footage before booking the capture
- seen: la-cabine film, 2026-12-16
- promoted: no
