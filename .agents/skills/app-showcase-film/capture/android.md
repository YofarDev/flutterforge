# Capture: Android (proven on a real phone, who-made-this-movie film 2026-11-20)

`capture/android.sh --film film <tag>` (capture/android.py: its docstring lists
the film.json `capture` keys). One take:

1. **Build** the harness APK (`capture.build`, e.g. `flutter build apk --profile
   --target=integration_test/<harness>.dart --dart-define=...`). Profile mode:
   smooth, AOT. `RenderObject.debugLayer` is null outside debug: grab the root
   layer with `view.layer`, whose space is already scaled by the device pixel
   ratio (bounds × dpr, pixelRatio ÷ dpr).
2. **Never let Flutter install on a device the owner uses.** Give the film build
   its own app id (an `applicationIdSuffix` switched on by a dart-define), check
   the APK's id with `aapt dump badging` against `capture.package`, install with
   `adb install -r`, run `flutter drive --use-application-binary=<apk>
   --keep-app-running`. (`flutter drive` alone resolves the id from the manifest
   and runs "Uninstalling old version..." on the real app when an install
   fails; without --keep-app-running it uninstalls the film app and its output
   after each run.) Xiaomi/HyperOS asks the owner to accept every USB install on
   the phone: the script skips the install when the device's APK sha256 matches.
3. **Record** with scrcpy (`--no-playback --no-window --no-audio --no-control
   --max-fps=60 --video-bit-rate=40M --record=<tag>.mkv`), started on the
   harness's `recordOn` line; the harness waits ~4.5 s before launching the app.
   scrcpy sizes round down to multiples of 8 (POCO X6 Pro 1220×2712 → 1216×2704)
   and are VFR (frames only on change). recstart = the recorder's stop time −
   the file's duration (the muxer writes seconds after the first frame), shifted
   to the device clock (adb `date +%s%3N`, least round trip).
4. **Pull** the harness output (app external files dir) with `adb pull`, then
   sync + check_take. check_take's freezedetect can flag subtle motion (a foil
   glint, a progress bar): look at the frames before re-shooting.

Harness notes: register `binding.testTextInput` so the system keyboard never
opens (typed answers stay clean); hide the phone's status/navigation bars with
`SystemChrome.setEnabledSystemUIMode(SystemUiMode.immersiveSticky)`; log taps as
0..1 of the screen (`nx`, `ny`) for the edit's touch marks. The owner keeps the
phone unlocked, untouched, ideally in Do Not Disturb.
