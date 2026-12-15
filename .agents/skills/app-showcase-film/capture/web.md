# Capture: web (proven headless, smarter-purple-tv film 2026-11-22)

Proven for a plain web app (HTML/JS) driven by Playwright. Flutter web (`flutter drive -d chrome`) is
UNTESTED: same contract, confirm on first use and write what you learn to LESSONS.md.

Worked example: `~/development/Projects/TV/SmarterTwitchTV/film/harness/capture.mjs` (film.json
`capture.backend: "web-headless"`). Lessons behind it: LESSONS.md, platform `web`.

## Recorder: headless Chrome's own frames, no screen recording

A headful Chrome on a macOS display does not work: under Playwright `--kiosk` is ignored, CDP full screen
parks the window in a hidden Space, and the menu bar caps a normal window below 1080 px. Record headless
instead:

- `chromium.launch({channel: 'chrome', headless: true, args: ['--window-size=1920,1080', '--hide-scrollbars']})`
  (playwright-core + the system Chrome).
- CDP `Page.startScreencast` (`format: 'jpeg', quality: 92, everyNthFrame: 1`, max 1920×1080) gives the
  compositor's frames at ~60 fps while anything moves and none while still; timestamps are epoch seconds.
- Hold each frame until the next (ffmpeg concat demuxer with durations, the last one held to the run's
  end) → 60 fps CFR libx264 mp4, plus `<tag>.recstart` (epoch ms of the first frame). That pair is the
  pipeline's `<cap>/<tag>.mp4`: no `screenDevice`, no display, no permission prompt, nothing to cover.
- Take the sync grabs (480×270 every 250 ms) from full-size captures downscaled on the host: a scaled
  `Page.captureScreenshot` changes the page's device metrics mid-run.

## Harness: zero network, repeatable

- `--mode record` once, with network: saves the run's traffic to `film/work/fixtures/<run>.har`
  (git-ignored with `film/work/`).
- Every take `--mode replay`: `context.routeFromHAR(har, {url: <external>, notFound: 'abort'})`, so a
  request missing from the HAR is aborted and counted, never sent. Add a route for URLs whose query is a
  cache-buster (time-based `?<minutes>` on images): serve the HAR body by path.
- Output in the layout of harness/flutter.md: `<out>/wow/<run>/timeline.json` + `frames/NNNN.rgba`.
- film.json `capture.harness`: `["node", "{repo}/film/harness/capture.mjs", "--run", "{run}", "--out",
  "{out}", "--video", "{out}.mp4", "--mode", "replay"]`.
- After approval, use `uv run --with numpy --with pillow python -I "$S/capture/web.py" --film film <tag> [run]`.
  Each attempt has a fresh output directory. Only a synced take that passes check_take becomes active.

## Not covered

A TV app's 10-foot UI was filmed this way, but the outside-motion kit has no TV frame
(references/editing.md). A page that needs a login: record the HAR with the owner's session only with the
owner's yes, and never commit the HAR (it holds cookies and tokens).
