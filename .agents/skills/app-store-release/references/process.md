# App Store pipeline, explained (owner's learning notes)

Written 2026-11-28 before the first submission. Correct it as reality differs
(and note the correction date).

## The pieces

| Piece | What it is | Android equivalent |
| --- | --- | --- |
| Apple Developer Program | Paid membership (99 USD/yr) — needed to sign for distribution, use App Store Connect and TestFlight | Play Console one-time fee |
| Apple ID / Personal Team | Free; can sign apps for **your own** devices only, 7-day validity | debug APK sideload |
| Bundle ID (App ID) | Unique app identifier registered to a team + its capabilities (IAP, Sign in with Apple…) | applicationId |
| Certificate | Your signing identity (Development / Distribution), private key lives in your Keychain | upload keystore |
| Provisioning profile | Ties cert + bundle ID (+ devices for dev) together; Xcode auto-manages | — |
| App Store Connect (ASC) | Web console: app record, builds, TestFlight, listing, review | Play Console |
| ASC API key (.p8) | Lets `asc`/fastlane automate ASC (no app creation; the privacy label goes through `asc web`, with the owner's Apple session) | Play service account JSON |
| TestFlight | Beta distribution: internal (instant) / external (beta review) | internal / closed testing tracks |
| App Review | Human review of every version, ~1 day typical | Play review (mostly automated) |

## Flow

```
[free] ios-readiness: audit → fixes → simulator → own iPhone
   │
[paid] enroll → agreements/tax/bank → DSA status → API key → asc login
   │
per app: register bundle ID → signing (Xcode auto) → create app record (web)
   │
flutter build ipa → upload → processing (~15 min) → TestFlight internal → test on iPhone
   │
listing: name/subtitle/keywords/description/screenshots (+ localisations)
declarations: privacy label, age rating, content rights, EU trader status (account + app), review contact
purchases: names, prices, one review screenshot each, pricing, availability
   │
asc validate → submit for review → (approved | rejected → fix → resubmit)
   │
release (manual or automatic; phased release for updates)
```

## Differences from Google Play that bite

- No "closed testing with 12 testers for 14 days" rule; but **every** version is human-reviewed.
- Research keywords per market. Use the field limits in `app-store-aso/references/apple-aso-rules.md`.
- Check `metadata/` with `validate_metadata.py --first-release` or `--update` per Phase 4. Only updates require What's New.
- Screenshots must show the real app; iPad screenshots are required if the app runs on iPad.
- Login with Google requires an equivalent privacy-friendly option (Sign in with Apple).
- Account deletion must be in-app.
- Subscriptions: Restore button + terms/EULA + price text are review checks.
- Each upload needs a new build number; a version number can have many builds.
- Free-account testing works on a real iPhone, but expires weekly and cannot test IAP.
