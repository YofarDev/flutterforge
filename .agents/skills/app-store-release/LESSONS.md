# app-store-release lessons

One dated line per lesson: symptom → cause → fix. Newest last. Read before every run.

- 2026-11-28 setup: `asc` CLI sends telemetry by default → run `asc telemetry disable` once after install.
- 2026-11-28 setup: App record creation and App Privacy label have no public API → browser (owner signs in) or manual in ASC.
- 2026-11-28 la_cabine review: Apple token revoke needs Firebase Apple provider "OAuth code flow" config (Team ID, Key ID, .p8) → add in Phase 1 after enrollment; code must not block deletion when revoke fails after a successful reauth.
- 2026-11-28 screenshots: dedicated sims exist — "ASC 6.9" iPhone 17 Pro Max 7544B70D-A342-4A25-8456-E3D8EFFF7EA1 (1320x2868) and "ASC 13" iPad Pro 13" 45D6DD03-03B7-4C5A-8176-4BD1A9912DB1 (2064x2752); one booted at a time.
- 2026-11-28 screenshots: rendered sets are ~130-160 MB per app → gitignored (`assets/appstore/*/`), only `assets/appstore/promo/` (generator config + captions) is committed.
- 2026-11-28 screenshots: apps with a capture harness (unrot integration test, who_made_this_movie fake-world) give real-UI shots in every locale fast; apps without one (comic_bubble, la_cabine) end with en-only captures for most locales → build a screenshot/demo harness per app.
- 2026-11-28 screenshots: premium flag set via `defaults write` is reset by RevenueCat at launch → test ads stay visible; crop or add a screenshot mode.
- 2026-11-28 screenshots: sim screenshot pixels are 3x points on iPhone (2x iPad) when mapping taps.
- 2026-11-28 screenshots: captions must match reality (comic_bubble premium-locked shapes; who_made_this_movie "1,000+ posters" vs 668 in the pool) → check every caption number against the app.

## 2026-11-28 comic_bubble: screenshot harness (real app, per locale)
- Repetitive screenshots (same demo photo in most shots) hurt conversion. Fix: a `SCREENSHOT_MODE` dart-define (default false, read only in composition roots) swapping DI registrations (fake Premium entitlement repo, no-op ads/consent, silent review prompt, no Firebase) + an integration test that seeds distinct demo projects and drives the real UI per locale. Unit test asserts the flag is off by default. Cost: ~2.8 min per locale per device.
- Faked Premium shows premium shapes/fonts unlocked: caption those shots with a localized "Premium" kicker so the listing doesn't imply they are free (Guideline 2.3).
- Demo images: only owned assets (mascot, paywall art) composited over procedural backgrounds; no stock downloads.
- Harness gotchas: a raw sqflite connection used to backdate gallery entries shares the app's DB singleton (closing it breaks the app); scope finders to the open sheet (ja labels collide with screens behind); retry taps lost to animations; captures omit the status bar, so crop the blank safe-area band in the promo config.
- The promo generator's "aspect ratio above 2:1" QA error is a Play rule; ignore only that one for App Store renders.
