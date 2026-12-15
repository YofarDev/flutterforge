# Capture: macOS window (proven, yofardev_ai film 2026-11)

The app runs as a macOS desktop build; its window is parked alone on a second
display and that display is recorded at 60 fps by ffmpeg (avfoundation). The
harness runs the scripted take inside the app at the same time.

## Setup (once per machine)

1. Second display connected, nothing else on it, and System Settings →
   Privacy → Screen Recording allows the terminal that runs Claude Code.
2. Find the display's capture device: `ffmpeg -f avfoundation -list_devices true -i ""`
   ("Capture screen 1" is usually `2:none` when a camera is device 0/1). Put
   it in film.json `capture.screenDevice`.
3. `capture.displayX` = the display's left edge in global points (1920 when it
   sits right of a 1920-wide main display), `displayWidth` its width.
4. Check the display's scale. A Retina (2×) display records at native pixels:
   `ffprobe` the test `.mov` and set film.json `recordSize` to its pixel size,
   `displayOrigin` to the content's top-left **in recording pixels**, and
   `grabPxr` = the harness `PXR` ÷ the backing scale (check_take fails a take
   whose size does not match `recordSize`). The proven setup is a 1× 1920×1080
   display: recordSize [1920, 1080], displayOrigin [672, 60], PXR 0.25.
5. Do one short test take and open `.mov`: the window must be alone, fully
   visible, and the right display.

## Each take

```bash
~/.claude/skills/app-showcase-film/capture/macos.sh --film film <tag> [--run <script>] [-- --dart-define=...]
```

It keeps the display awake (`caffeinate -d -u`), waits for frames before
starting the harness, stops the recorder with SIGINT, and checks the take.
A FAIL means re-shoot now.

## Known limits

- A covered or minimised window stops rendering: the display must be free for
  the whole capture; ask the owner when they will be away, or float the
  window for the take (harness/flutter.md step 12) when they keep working.
- macOS will not bring the window forward while the owner uses another app:
  the app sees `inactive` (harness/flutter.md step 10 keeps it resumed).
- The display going to sleep removes the capture device; a take started while
  it wakes can be blank (caught by check_take).
- ~80 Mb/s: about 1 GB per minute of capture.
- macOS pauses some pointer handling in an unfocused window: pin the app's
  lifecycle to resumed in the harness if the app reacts to focus.
