# Adding a capture harness to a Flutter app

In this guide, `<cap>` means the private attempt directory printed by the capture script. Always honor `{out}`.

The harness is an integration test that plays one scripted run inside the
real app and logs everything the edit needs. It stays in the app after the
film (on main), so a re-shoot months later is one command. Follow the app's
own rules (architecture tests, DI, typed code) — it is product code.

Reference implementation (yofardev_ai):
- `integration_test/wow_capture_test.dart` — scripts (`WOW=<run>`), window
  parking (`WIN_POS`/`WIN_SIZE` via System Events), grabs (`PXR`, `GRAB_MS`),
  sampling, the timeline write, `SHOW_OUT`
- `integration_test/support/frame_grabber.dart` — `OffsetLayer.toImage`
  grabs as raw RGBA every interval (includes platform textures such as Rive)
- `integration_test/support/kokoro_capture_synthesizer.dart` — keeps each
  spoken sentence as `audio/NN.wav`, plus `NN_fx.wav` when a voice effect ran
- `integration_test/support/canned_*_tool.dart` — tools answering canned data
- `lib/core/services/llm/fake_llm_service.dart` — the scripted LLM
  (`FakeLlmResponse`, tool rounds via `toolCalls`)
- `lib/core/di/service_locator.dart` — `setupServiceLocator(ttsSynthesizer:,
  tools:, foleyPlayer:)`: test-only hooks, null in production

## What a harness must do

1. **Select a run** by a define (`--dart-define=RUN=<name>`): one script =
   one take. Scripts are data: the user's lines, the fake replies, tool calls
   and their canned answers, waits.
2. **Fake the outside world.** No real LLM, network or paid API — ever. Count
   network attempts and fail the run if any happen.
3. **Keep the real pipeline** for everything the viewer sees and hears (real
   TTS engine, real animation, real sounds), so lips and audio match by
   construction.
4. **Park the window** (desktop) where the recorder looks, unoccluded.
5. **Grab sparsely** (`PXR` 0.25 every 250 ms): small RGBA frames the sync
   matches against the recording. Not the film's footage — the screen
   recording is.
6. **Log the timeline** (harness/timeline.schema.json): `clockStartEpochMs`,
   `frames`, `samples`, `events`, `audio`. Log an event when a visible change
   *completes* (e.g. a character finished walking in), not only when it was
   requested — the edit keys on what is seen.
7. **Keep processed audio**: when the app transforms a sentence (voice effect),
   keep the transformed WAV as `<stem>_fx.wav` next to the dry one and mark
   `voiceEffect` on the audio entry.
8. **Write to a host path** given by a define (`SHOW_OUT={out}`), never only
   into the app sandbox (simulators wipe it). The pipeline expects exactly
   this layout (one take = one run folder):

   ```
   <cap>/<tag>.mov              the recording (.mp4 / .mkv / .webm also read)
   <cap>/<tag>.recstart         host epoch ms of the recording's first frame
   <cap>/<tag>/wow/<run>/timeline.json
   <cap>/<tag>/wow/<run>/frames/NNNN.rgba
   <cap>/<tag>/wow/<run>/audio/NN.wav (+ NN_fx.wav)
   ```

   `{out}` = `<cap>/<tag>`: the harness writes `wow/<run>/` under it (the
   `wow` folder name is fixed; it comes from the yofardev harness). The grab
   size ÷ film.json `grabPxr` must equal the app's size **in recording
   pixels** (on a Retina recording, `grabPxr` = harness `PXR` ÷ backing scale).
9. **Settle before the end**: hold a few seconds of quiet after the last line,
   so the edit has a tail; the recorder stops after the test exits.
10. **Stay resumed** (desktop): the capture window is rarely the key window,
    and an unfocused window reports `inactive` (apps pause, mute or hide
    content on it). Send one `AppLifecycleState.resumed` through
    `SystemChannels.lifecycle` (`binding.defaultBinaryMessenger.handlePlatformMessage`),
    then `SystemChannels.lifecycle.setMessageHandler` with a handler that only
    logs (unrot: integration_test/film_capture_test.dart).
11. **Unsandboxed debug build** (macOS): `macos/Runner/DebugProfile.entitlements`
    sets `com.apple.security.app-sandbox` to false (Release keeps it), or the
    harness can neither write `SHOW_OUT` nor park its window with osascript.
12. **Float above other windows** (macOS): a covered window stops rendering,
    and the owner (or another agent's browser) may use the capture display.
    In `macos/Runner/MainFlutterWindow.swift`, when an env var is set
    (unrot: `UNROT_FILM_CAPTURE=1`, passed through `flutter test` to the app),
    set `self.level = .floating` and join all Spaces. Log lifecycle messages
    as events: `hidden` = the window was covered anyway.
13. **Print a ready line** from the test body (e.g. `FILM env ...`) and set
    film.json `capture.recordOn` to it: the recorder starts there, not while
    the harness waits for a build or a machine-wide test queue.
14. **Turn the app's test switches back on**: grep the app for
    `FLUTTER_TEST`, `kReleaseMode`-only UI and test hooks; force animations on
    (the app's debug overrides) and hide dev-only UI with a define.

## Checks

Run one take with `capture/<backend>.sh` and read `check_take`'s verdict, then
look at the `.mov` once yourself before recording the rest.
