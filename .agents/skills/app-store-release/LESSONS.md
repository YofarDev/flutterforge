# app-store-release lessons

Screenshot-harness lessons up to 2026-11-28 are folded into `store-screenshots/references/harness-lessons.md`; add new screenshot lessons there.

One dated line per lesson: symptom → cause → fix. Newest last. Read before every run.

- 2026-11-28 setup: `asc` CLI sends telemetry by default → run `asc telemetry disable` once after install.
- 2026-11-28 setup: App record creation and App Privacy label have no public API → browser (owner signs in) or manual in ASC. Corrected 2026-12-17: `asc web` does both with the owner's Apple session, see `references/asc-setup.md`.
- 2026-11-28 la_cabine review: Apple token revoke needs Firebase Apple provider "OAuth code flow" config (Team ID, Key ID, .p8) → add in Phase 1 after enrollment; code must not block deletion when revoke fails after a successful reauth.
- 2026-11-28 screenshots: dedicated sims exist — "ASC 6.9" iPhone 17 Pro Max (1320x2868) and "ASC 13" iPad Pro 13" (2064x2752), UDIDs in each `store_shots.yaml`; one booted at a time.
- 2026-11-28 screenshots: rendered sets are ~130-160 MB per app → gitignored (`assets/appstore/*/`), only `assets/appstore/promo/` (generator config + captions) is committed.
- 2026-11-28 screenshots: apps with a capture harness (unrot integration test, who_made_this_movie fake-world) give real-UI shots in every locale fast; apps without one (comic_bubble, la_cabine) end with en-only captures for most locales → build a screenshot/demo harness per app.
- 2026-11-28 screenshots: premium flag set via `defaults write` is reset by RevenueCat at launch → test ads stay visible; crop or add a screenshot mode.
- 2026-11-28 screenshots: sim screenshot pixels are 3x points on iPhone (2x iPad) when mapping taps.
- 2026-11-28 screenshots: captions must match reality (comic_bubble premium-locked shapes; who_made_this_movie "1,000+ posters": verified against the DB, 1,262 films with posters, so true — count from the shipped data, never from memory or notes) → check every caption number against the app.

## 2026-11-28 comic_bubble: screenshot harness (real app, per locale)
- Repetitive screenshots (same demo photo in most shots) hurt conversion. Fix: a `SCREENSHOT_MODE` dart-define (default false, read only in composition roots) swapping DI registrations (fake Premium entitlement repo, no-op ads/consent, silent review prompt, no Firebase) + an integration test that seeds distinct demo projects and drives the real UI per locale. Unit test asserts the flag is off by default. Cost: ~2.8 min per locale per device.
- Faked Premium shows premium shapes/fonts unlocked: caption those shots with a localized "Premium" kicker so the listing doesn't imply they are free (Guideline 2.3).
- Demo images: only owned assets (mascot, paywall art) composited over procedural backgrounds; no stock downloads.
- Harness gotchas: a raw sqflite connection used to backdate gallery entries shares the app's DB singleton (closing it breaks the app); scope finders to the open sheet (ja labels collide with screens behind); retry taps lost to animations; captures omit the status bar, so crop the blank safe-area band in the promo config.
- The old generator used a 2:1 Play limit. Use the current generator and the shared `store-screenshots/references/apple-sizes.md` guide.

## 2026-11-28 la_cabine: screenshot harness without touching lib/
- If the app already has an integration-test fake world (la_cabine's perf harness), inject fakes from the test (run real `setupServiceLocator()`, then re-register remote services in getIt) — no `SCREENSHOT_MODE` switch in `lib/` needed. Extract one `setupFakeServices({...})` shared by perf and store harnesses. Capture ~31 s/locale.
- Kill promo state for store shots: disable sale flags and register full-price pricing over offline fallbacks that mirror a promo (banners/strike-throughs otherwise). Pre-set prefs (onboarding done, consent given) so no sheets appear; assert no Dialog/BottomSheet/broken_image/error_outline before each capture.
- Synthetic taps under a floating bottom nav hit the nav: scroll the target into view first. Tabs keep scroll offsets across locale switches: scroll to top before tapping.
- Promo generator font paths are relative to the promo folder; a missing font only warns ("theme font file not found") and silently falls back — check renderer warnings.
- full_bleed layout's headline scrim covers the top ~42%: use ui_card or crop when a face sits at the top of the image.
- Caption claim check found "in seconds" unsupported (queue-based generation) — same claim lived in the listing description/promo text: grep metadata too whenever a caption claim is dropped.
- BSD `sed -i` without `''` silently does nothing useful on macOS: use python or `sed -i ''`.

## 2026-12-17 la_cabine: App Store Connect setup
- Declarations found one by one after the listing was "complete" → nothing listed them → now extras of `listing_status.py` and `references/asc-setup.md`; ask the owner once.
- Privacy label filled by clicking, 23 browser rounds → `asc web privacy` was only in a vendored skill → use it first (not yet tried on an app).
- Weekly plan advertised in 30 descriptions and on the support page but not sold on iOS → text copied from Play → `scripts/store_products.py check`.
- Trader form submitted for the account, app still "non-trader" → the status is also set per app → App Compliance, and the owner clicks Confirm (legal statement, public contact details).
- `asc iap review-screenshots view` answers `{"data":{"type":"","id":""}}` when there is none; for a subscription it is an error "not found" → test the id, not the presence of `data`.
- 174 purchase names created with a custom script → `asc … versions localizations import` does it from a JSON file.

## 2026-12-17 comic_bubble: INVALID_BINARY minutes after submission
- Build 21 was VALID in TestFlight, then INVALID_BINARY ~20 min after submit → app `PrivacyInfo.xcprivacy` had `NSPrivacyTracking` true with an empty `NSPrivacyTrackingDomains`, invalid per Apple TN3181 (likely cause, Apple's email not read yet) → false and no domains key, or true with at least one domain. The 2026-11-28 ios-readiness lesson and `ios_audit.py` advise "set true" without mentioning domains: do not follow them as is.
