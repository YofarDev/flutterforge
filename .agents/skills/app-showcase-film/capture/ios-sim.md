# Capture: iOS simulator (UNTESTED — confirm on first use, then write what you learn to LESSONS.md)

## Recorder

`xcrun simctl io booted recordVideo --codec=h264 --force <tag>.mov`; stop it
with SIGINT (it finalises the file). It records the simulator's screen at the
device's pixel size: set film.json `recordSize` to it and `displayOrigin` to
`[0, 0]`. film.json `grabPxr` means grab pixels per **recording** pixel
(not the harness `PXR` define, which is per logical point): on a 3× device a
harness `PXR` of 0.75 gives grabPxr 0.25.

## Harness

`flutter test integration_test/<capture>_test.dart -d <simulator-id>`. The
simulator wipes the app container when the test tears down: write the
harness output straight to a host path (yofardev_ai's `SHOW_OUT` define).
Simulator and host share the clock, so `clockStartEpochMs` and `recstart`
compare directly.

## To confirm on first use

recordVideo's real frame rate (it can drop to the screen's refresh), the
first-frame delay before `recstart`, and whether Rive/Impeller renders the
same as on device.
