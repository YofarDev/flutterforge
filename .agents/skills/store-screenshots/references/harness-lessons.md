# Harness lessons

Loaded on demand from `SKILL.md` when building or fixing a capture harness. Folded in from
`app-store-release/LESSONS.md` on 2026-11-28; add new screenshot lessons here.

## Simulators

- Use only the dedicated App Store simulators, named in each app's `store_shots.yaml`
  (`simulator:` + `udid:`). Check `apple-sizes.md` for target selection. Existing devices include "ASC 6.9", an iPhone 17 Pro Max (1320×2868), and "ASC 13", an
  iPad Pro 13" (2064×2752). Copy their UDIDs from an existing app's `store_shots.yaml`, or
  find them with `xcrun simctl list devices | grep ASC`; never hard-code them in a skill.
- iPhone Duo: Xcode 27.1 has an iPhone Duo simulator; Apple calls it the best way to test
  the full experience. One simulator covers both displays, so configure one device per pose
  (`fshots.md`, "Foldable devices"). Record here how to switch its pose and whether the
  pose survives a shutdown and boot once checked.
- Boot one at a time (`capture` enforces it). Screenshot pixels are 3× points on the
  iPhone and 2× on the iPad.

## Fake world

No ads or consent, Premium owned through a fake entitlement source, no review prompt, no
Firebase or network, fixed dates.
- With an existing integration-test fake world, run the real `setupServiceLocator()` and
  re-register the remote services from the test. No switch is needed in `lib/`
  (la_cabine).
- Otherwise use a `SCREENSHOT_MODE` dart-define, read only by the composition roots and
  false by default, with a unit test (comic_bubble).
- Flags set with `defaults write` are reset by RevenueCat at launch.
- Turn off sale or promo flags (strike-through prices, banners), and pre-set prefs
  (onboarding done, consent given).

## Demo content

Distinct demo projects, not the same photo in every shot. Only owned assets (mascot,
paywall art) over procedural backgrounds; no stock images.

## Flaky steps (all handled by the kit)

- Taps get lost to animations: use `attempt`.
- Labels collide with screens behind a sheet (ja): use `inTop`/`inSheet`.
- Synthetic taps under a floating bottom nav hit the nav: `tap` scrolls into view first.
- Tabs keep their scroll offset across locale switches: scroll to top before tapping.
- A raw sqflite connection shares the app's DB singleton: never close it.

## Generator

- Font paths are relative to the promo folder. A missing font only warns and falls back
  silently, so read the renderer warnings.
- The `full_bleed` headline scrim covers the top ~42%. Use `ui_card` or a crop when a face
  sits at the top.
- Play allows up to 2.3:1 for standard screenshots. Check Apple sets with `apple-sizes.md`.
- Unknown locales are a hard error, so every R/C locale must be in the promo `locales`.
- Missing copy or screens fall back to `fallback_locale` with only a warning. `copy-check`
  and `qa` catch both.

## Storage

Rendered sets are ~130–160 MB per app and gitignored (`assets/appstore/*/`). Only
`assets/appstore/promo/` (config and captions) and `store_shots.yaml` are committed.

## Shell

BSD `sed -i` needs `''` on macOS. Prefer Python for edits.
