# Lessons archive

Lessons already promoted into the machinery (SKILL.md preflight, qa/, templates,
capture or harness guides). Not read at the start of a film: open it when a
check, default or guide looks wrong, to see why it exists. If one of these
problems happens again, move the lesson back to `LESSONS.md` (new `seen:` line,
`promoted: no`). Same fields as `LESSONS.md`.

### Display slept mid-capture
- platform: macos
- phase: capture
- symptom: recording stops or the avfoundation capture device disappears after a few idle minutes
- cause: display idle sleep while nobody touches the Mac (unattended capture)
- fix: run every capture under `caffeinate -d -u`
- seen: yofardev_ai film, 2026-11-07
- promoted: capture/macos.py (caffeinate -d -u around every take)

### A covered or hidden window stops rendering
- platform: macos
- phase: capture
- symptom: the app freezes in the recording; the run stalls or times out
- cause: macOS stops rendering a fully covered Flutter window
- fix: park the window alone on a free second display, unoccluded; ask the owner when the display will be free; when the owner (or another agent's browser) keeps working there, float the capture window above other windows (env-gated NSWindow level .floating in the macOS runner, set for the take only)
- seen: yofardev_ai film, 2026-11-07
- seen: unrot film, 2026-11-20 (caught before the takes: one ffmpeg frame of the capture display showed the owner's windows parked where the app goes)
- seen: unrot film, 2026-11-20 (the run take was covered from 78 s by the owner's Claude window and Chrome driven by another session; check_take caught it; the re-shoot floated the window and logged no `hidden` lifecycle event)
- promoted: capture/macos.md (free display) + qa/check_take.py (frozen while grabs change) + SKILL.md preflight (grab one frame of the display right before the takes) + harness/flutter.md (float the window during a take)

### Wrong screen recorded
- platform: macos
- phase: capture
- symptom: the recording shows the main desktop, not the app
- cause: avfoundation screen device indexes differ from display numbers
- fix: list devices with `ffmpeg -f avfoundation -list_devices true -i ""` and set the screen device (e.g. `2:none`) in film.json
- seen: yofardev_ai film, 2026-11-07
- promoted: capture/macos.md setup + film.json capture.screenDevice

### Recorder never started
- platform: macos
- phase: capture
- symptom: the .mov stays empty while the harness runs
- cause: a busy screen device never opens; ffmpeg waits silently
- fix: wait for the file to pass ~200 KB before starting the harness, fail the take otherwise
- seen: yofardev_ai film, 2026-11-07
- promoted: capture/macos.py (waits for 200 KB of frames, else REC FAILED)

### Stuck recorder
- platform: macos
- phase: capture
- symptom: ffmpeg keeps running after the run; `kill -9` is refused by the agent's safety rules
- cause: ffmpeg needs SIGINT to finalise the file
- fix: SIGINT, wait up to 10 s, then kill; never rely on `kill -9` or glob `rm` (both get blocked)
- seen: yofardev_ai film, 2026-11-07
- promoted: capture/macos.py stop() (SIGINT, 10 s, kill)

### Blank take while the display wakes
- platform: macos
- phase: capture
- symptom: a take that ran fine is all black or wallpaper in the recording
- cause: the display was waking up from sleep when the capture began
- fix: check every take right after recording (blank frames inside the app rect) and re-shoot at once
- seen: yofardev_ai film, 2026-11-08
- promoted: qa/check_take.py (blank frames inside the app)

### Clip shows the desktop at its end
- platform: any
- phase: edit
- symptom: a shot ends on the desktop wallpaper
- cause: the edit asked for footage past the end of the recording (the app window closes when the run ends)
- fix: clips freeze on the last good frame from the run's duration minus 1300 ms
- seen: yofardev_ai film, 2026-11-08
- promoted: templates/remotion/src/lib/Clip.tsx (Freeze at runDuration − 1300 ms) + qa/check_take.py (recording ends before run)

### Processed voice missing from the film
- platform: any
- phase: harness
- symptom: costume voices (Batman, RoboCop) sound dry in the film
- cause: the capture kept only the dry TTS WAV; the effect is written to a sibling `_fx.wav`
- fix: the harness keeps every processed variant next to the dry file (`NN_fx.wav`); run audio prefers it
- seen: yofardev_ai film, 2026-11-08
- promoted: qa/check_take.py (voiceEffect without NN_fx.wav) + pipeline/runaudio.py (prefers _fx)

### Shots timed on the request, not on what is seen
- platform: any
- phase: edit
- symptom: an effect (a room lighting up) starts before the character is visible
- cause: the cut was keyed on the request event; the visible change comes later (walk-in)
- fix: the harness logs the moment the visual change completes (e.g. `presenceDone`) and the edit keys on that
- seen: yofardev_ai film, 2026-11-08
- promoted: harness/flutter.md (step 6) + SKILL.md preflight

### numpy types in JSON
- platform: any
- phase: sync
- symptom: `TypeError: Object of type int64 is not JSON serializable`
- cause: numpy scalars leak into the sync result
- fix: cast to int()/float() before json.dumps
- seen: yofardev_ai film, 2026-11-07
- promoted: pipeline/sync.py (casts before json.dumps)

### Window not where expected
- platform: macos
- phase: sync
- symptom: sync cannot find the app in the recording
- cause: the window landed elsewhere than the parked position
- fix: try the parked position first, then search the frame for the in-app grabs
- seen: yofardev_ai film, 2026-11-07
- promoted: pipeline/sync.py (parked spot, then full-frame search)

### Bad thresholds in the edit come from reality, not the plan
- platform: any
- phase: harness
- symptom: the shot list assumed timings the app does not have (a reply takes longer, a walk is slower)
- cause: the plan was written before any run
- fix: drive every cut from logged harness events (`plans.ts`), never hand-typed seconds; round sections to bars afterwards
- seen: yofardev_ai film, 2026-11-07
- promoted: templates/remotion/src/plans.ts (cuts from harness events)

### Raw captures are huge
- platform: macos
- phase: capture
- symptom: `film/work` reached 15 GB for 16 takes of ~1–2 min at 60 fps, 80 Mb/s
- cause: near-lossless screen capture
- fix: keep work/ git-ignored, report its size at the end, offer to delete it once the film is approved
- seen: yofardev_ai film, 2026-11-08
- promoted: pipeline/build.sh (prints the size of work/)

### Timeline paths point at a moved capture
- platform: any
- phase: sync
- symptom: run audio finds no sentence WAVs (FileNotFoundError on an old worktree path)
- cause: the timeline logs absolute paths; the capture was made in a worktree that was later removed
- fix: resolve each logged file by name inside the run's own audio/ folder when the absolute path is gone
- seen: app-showcase-film skill build (yofardev_ai captures), 2026-11-09
- promoted: pipeline/runaudio.py sentence_file

### Title bar taller than the default
- platform: macos
- phase: capture
- symptom: the app view came out 576×1018 instead of 576×1024; grabs 144×255 did not match contentSize × grabPxr
- cause: the window title bar is 34 px on this macOS (26.x), not the 28 px capture/macos.py assumes; a 1024-tall view plus 34 + the 25 px menu bar no longer fits a 1080 display
- fix: set film.json capture.titleBar to the real height (window height − logged view height) and pick a 9:16 contentSize that fits (558×992)
- seen: comic_bubble film, 2026-11-10
- seen: unrot film, 2026-11-20 (32 px on the second display: a 910-tall window gave a 404×878 view; contentSize 404×880 with titleBar 32 then fit the 0.25 grabs exactly)
- promoted: qa/check_take.py (fails when the logged view size ≠ contentSize and prints the titleBar to set)

### Static UI starves the sync
- platform: any
- phase: sync
- symptom: sync matched 3 of ~80 grabs (offsets 65.76 / 66.28 / 66.43 s, spread 0.67 s); check_take before sync flagged a "frozen" stretch that was a recstart error
- cause: an editor UI sits still most of the time, so few grabs have a distinct best frame; the per-grab median is noise
- fix: every grab votes with its range-normalised error curve over the candidate offsets and the summed curve's minimum is the offset (54 votes, drags then match within 1–2 frames); re-run check_take after sync (it then uses the synced offset)
- seen: comic_bubble film, 2026-11-10
- promoted: pipeline/sync.py (summed error curve of all grabs)

### check_take reports a frozen stretch before sync
- platform: any
- phase: capture
- symptom: a take FAILs with "recording frozen at run 5.32–7.68s while the app kept changing", but the footage is fine; after sync.py the same check passes
- cause: before sync, check_take places the run on the recording with the recstart epoch, ~0.5 s off (89.13 vs synced 89.72 s), so a still stretch of video is compared with grabs from after the change
- fix: sync the take first, then check it with the synced offset
- seen: comic_bubble film, 2026-11-10 (noted under "Static UI starves the sync")
- seen: unrot film, 2026-11-20
- promoted: capture/macos.py (runs sync.main before check_take)

### macOS debug build is sandboxed
- platform: macos
- phase: harness
- symptom: the harness cannot write SHOW_OUT on the host nor park its window with osascript (System Events)
- cause: Flutter's DebugProfile.entitlements enables com.apple.security.app-sandbox
- fix: set app-sandbox to false in DebugProfile.entitlements (Release keeps the sandbox), with a comment naming the harness
- seen: comic_bubble film, 2026-11-10 (entitlements in the harness commit)
- seen: unrot film, 2026-11-20 (done before the first take)
- promoted: harness/flutter.md (macOS setup: unsandboxed debug entitlements)

### App pauses when its window loses focus
- platform: macos
- phase: harness
- symptom: the run take stalled on "Paused – the problem is hidden" right after the first fight began; the harness timed out waiting for the answer keys
- cause: macOS refused to bring the capture window forward while the owner worked in another app ("Failed to foreground app"), so the app saw AppLifecycleState.inactive and combat paused itself (an anti-peek rule)
- fix: the harness sends one `AppLifecycleState.resumed` through SystemChannels.lifecycle, then replaces that channel's handler so later focus changes are only logged (`lifecycle_ignored` in the timeline)
- seen: unrot film, 2026-11-20 (capture/macos.md already warned about focus; it was not in the harness guide)
- promoted: harness/flutter.md (pin the lifecycle to resumed)

### Recorder rolls while the harness waits
- platform: macos
- phase: capture
- symptom: a take recorded 13 min (3.9 GB) of an idle display before the harness started
- cause: the machine-wide `flutter` queue shim made the harness wait 790 s for a test slot, and macos.py starts the recorder before the harness
- fix: film.json capture.recordOn (e.g. "FILM env"): the recorder starts when the harness prints that line from inside the test body; keep FORGE_NICE=0 so the take is not niced
- seen: unrot film, 2026-11-20
- promoted: capture/macos.py (capture.recordOn)

### Drop-in score cut silent
- platform: any
- phase: music
- symptom: the first master passed check_film (−13.9 LUFS) with no music at all: its loudness came from the designed hits
- cause: the excerpt was cut with `ffmpeg -i theme.mp3 -ss 124.41 -t 20 -af "afade=t=out:st=18.6:d=1.4"`; output seeking keeps the source timestamps (124 s+), so the fade-out had ended before the first sample and muted everything
- fix: cut with `atrim=start=…:duration=…,asetpts=PTS-STARTPTS` before any afade (or seek with -ss before -i); measure the score's loudness before mixing
- seen: unrot film, 2026-11-20
- promoted: pipeline/mixfilm.py (refuses a silent music/score.wav)

### Capture-time sync skipped the run audio
- platform: any
- phase: mix
- symptom: the master had no app sounds; clips/ held no <tag>_foley.wav
- cause: capture/macos.py now syncs each take, and build.sh ran runaudio.py only when it synced a take itself
- fix: build.sh runs run audio when its own output is missing or older than the clip's json; mixfilm refuses a region whose run audio is missing
- seen: unrot film, 2026-11-20 (introduced and caught in the same film)
- promoted: pipeline/build.sh + pipeline/mixfilm.py

### flutter drive uninstalled the owner's real app
- platform: android
- phase: capture
- symptom: the owner's release build of the app vanished from their phone (PACKAGE_FULLY_REMOVED, its local data and guest sign-in lost) during the first take
- cause: the film build got a separate app id from a dart-define-driven `applicationIdSuffix`, but `flutter drive` resolves the package id from AndroidManifest.xml before building (no APK yet); the install failed (Xiaomi/HyperOS cancels USB installs nobody accepts on the phone: INSTALL_FAILED_USER_RESTRICTED), so flutter_tools ran "Uninstalling old version..." on the un-suffixed id: the real app
- fix: never let Flutter install on a real device: build the APK, check its package id with `aapt dump badging` against film.json capture.package, `adb install -r` it (no uninstall path; the owner accepts the phone's prompt), then `flutter drive --use-application-binary=<apk> --keep-app-running` (the id then comes from the APK; without --keep-app-running drive uninstalls the app after the run and its external-storage output goes with it, and every take needs a new install prompt); capture/android.py does this and skips the install when the device's APK sha256 matches
- seen: who-made-this-movie film, 2026-11-20
- promoted: capture/android.py (build, verify id, adb install -r, --use-application-binary)

### scrcpy's first bytes are not its first frame
- platform: android
- phase: sync
- symptom: the synced clip lagged the app by 4.5 s everywhere; sync scored 0.43 and check_take flagged "frozen" stretches at every typing pause
- cause: recstart was taken when the .mkv first grew, but scrcpy's muxer writes several seconds after the first frame (longer while the screen is still), so the estimate was ~5.6 s late, outside sync.py's ±1.2 s window, which then locked onto a wrong match
- fix: anchor recstart on the recorder's stop time minus the recording's duration (capture/android.py); check sync by comparing grabs with clip frames side by side before trusting its score
- seen: who-made-this-movie film, 2026-11-20
- promoted: capture/android.py (recstart from the stop)

### Grab bounds off by the device pixel ratio
- platform: android
- phase: harness
- symptom: sync scored 0.09; a grab showed only the top-left third of the screen, magnified
- cause: in profile mode the harness grabbed `view.layer` (debugLayer is null outside debug); that root layer already applies the device pixel ratio (3.0), so logical bounds and a per-logical-px ratio captured a third of the screen at 3× the scale
- fix: pass bounds × dpr and pixelRatio ÷ dpr to `OffsetLayer.toImage` (integration_test/support/frame_grabber.dart in who-made-this-movie)
- seen: who-made-this-movie film, 2026-11-20
- promoted: capture/android.md (step 1)

### check_take flags subtle motion as frozen
- platform: any
- phase: capture
- symptom: "recording frozen while the app kept changing" on a foil card's glow and a reveal's progress bar; the frames did move
- cause: freezedetect n=0.003 treats low-contrast motion as still; the grabs still differ by > 3
- fix: extract frames around each flagged stretch and look before re-shooting
- seen: who-made-this-movie film, 2026-11-20
- promoted: capture/android.md (step 4)

### Template wordmark carries the first film's suffix
- platform: any
- phase: edit
- symptom: the end card read "Ridangul AI"
- cause: lib/Cards.tsx Wordmark hard-codes the yofardev_ai "AI" suffix
- fix: replace the suffix per film (ridangul: 리당글); check the end card in the first stills pass
- seen: ridangul film, 2026-11-26
- promoted: templates/remotion/src/lib/Cards.tsx uses optional film.json brandSuffix

### Stale runs in the device's take folder
- platform: android
- phase: capture
- symptom: sync matched nothing although the recording and grabs looked right
- cause: the remote take folder kept earlier runs (wow/ceremony, wow/first …) and run_dir_of picks the first one alphabetically, not the run just recorded
- fix: the harness command removes <remoteOut>/wow before writing the RUN file (ridangul film.json capture.harness)
- seen: ridangul film, 2026-11-26
- promoted: pipeline/takes.py selects the run named by the active manifest
