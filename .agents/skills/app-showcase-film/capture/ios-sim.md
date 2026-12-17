# Capture: iOS simulator (proven: la-cabine, 2026-12-16)

`capture/ios_sim.sh --film <dir> <tag> [--run <name>] [-- extra harness args]` records one harness run
on a booted simulator: same contract, takes and checks as `macos.sh`. It starts `simctl recordVideo`
when the harness prints the `capture.recordOn` line, and stops it when the harness ends.

## Device

Use a **notch** iPhone (iPhone 14 Plus: 428x926 points, 1284x2778 pixels), not one with a Dynamic
Island: SpringBoard draws the island into the recording and `--mask=ignored` does not remove it. Create
a device for the film (`xcrun simctl create`), boot it with `simctl bootstatus <udid> -b`, shut it down
after the takes. Other sessions may be using simulators: ask before booting, never touch theirs.

## film.json

`capture.backend` "ios-sim", `capture.device` the udid, `capture.recordOn` the harness's line.
`contentSize` is in logical points, `recordSize` in pixels, `clipAspect` the size of
`work/clips/<tag>.mp4` after the first synced take (missing: black bars around every clip).

## Harness

`flutter test integration_test/<capture>_test.dart -d {device}`. The simulator wipes the app container
when the test tears down: write to a host path (`SHOW_OUT`). Simulator and host share the clock.
Print the `recordOn` line, then wait about 4.5 s: the recorder needs up to 4 s for its first frame.
Hide the status bar with `SystemUiMode.immersiveSticky`.

## What it gives

60 fps in motion, sync scores 0.95 and up, four to five minutes a take including the build, 1 to 2 MB a
second. It held with a load average of 20 to 30; at 99 we waited. Photos, sheets and the app's Rive loops
render correctly; sound is not recorded, log `foley` events instead.

## Another language

Same harness with a locale define, in a second film folder: see "A second language" in SKILL.md.
