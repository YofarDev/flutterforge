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
