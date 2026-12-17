# App Store rules that reject Flutter apps (checked 2026-11-28)

Every rule cites its source. `UNVERIFIED` = no 2025-2026 Apple source found yet:
confirm before relying on it, then remove the tag and record the source in
`../../app-store-release/LESSONS.md`. Re-check this file when Apple publishes a
guidelines update (WWDC in June, plus ad-hoc news at
<https://developer.apple.com/news/>).

Main sources:
- Guidelines: <https://developer.apple.com/app-store/review/guidelines/>
- Upcoming requirements: <https://developer.apple.com/news/upcoming-requirements/>
- Submitting checklist: <https://developer.apple.com/app-store/submitting/>

## Upload-blocking (the build or submission is refused)

| Rule | Check | Source |
| --- | --- | --- |
| SDK | Uploads need Xcode 26+ / iOS 26 SDK since 2026-04-28. **From April 2027: Xcode 27 / iOS 27 SDK and minimum iOS 15.** | upcoming-requirements, submitting |
| Required-reason APIs | App + every SDK must declare approved reasons (privacy manifest). Errors ITMS-91053 (missing reason) / ITMS-91061 (SDK without manifest, UNVERIFIED codes). Keep plugins current: old pods lack manifests. | <https://developer.apple.com/support/third-party-SDK-requirements/> |
| Privacy manifest tracking keys | Invalid: `NSPrivacyTracking` true with empty (or, same risk, missing) `NSPrivacyTrackingDomains`; true with a domain that has a path, query or trailing slash; false with domains listed. Default: false, no domains key. | <https://developer.apple.com/documentation/technotes/tn3181-debugging-invalid-privacy-manifest> |
| Icon | 1024 px marketing icon, no alpha. | Xcode validation |
| Usage strings | Every `NS*UsageDescription` a linked plugin may trigger must exist (image_picker → photo library + camera). Missing ones = automated rejection email. | <https://pub.dev/packages/image_picker> |
| Bundle ID | Only `A-Z a-z 0-9 - .` — Android packages with `_` must get a different iOS id. Permanent once the app exists in ASC. | Apple bundle ID format (Xcode / Firebase reject `_`) |
| Build number | Each upload needs a new `CFBundleVersion` (pubspec `+N`). | <https://docs.flutter.dev/deployment/ios> |
| Age rating | New questionnaire (4+/9+/13+/16+/18+) must be completed for any submission. | <https://developer.apple.com/help/app-store-connect/reference/app-information/age-ratings-values-and-definitions> |
| EU DSA | Trader / non-trader status must be declared, else no EU distribution. Trader (ads or IAP income ⇒ likely trader) shows address, phone, email publicly on EU pages. | <https://developer.apple.com/help/app-store-connect/manage-compliance-information/manage-european-union-digital-services-act-trader-requirements/> |
| App Privacy label | Must be filled in App Store Connect, including SDK data (AdMob, Firebase, RevenueCat). Not settable via public API — manual or web-session. | submitting |
| Export compliance | Set `ITSAppUsesNonExemptEncryption` = NO in Info.plist when only OS HTTPS crypto is used, else the questionnaire blocks every build (exemption of plain HTTPS: UNVERIFIED wording). | <https://developer.apple.com/documentation/security/complying-with-encryption-export-regulations> |

## Review rejections (guideline → prevention)

1. **2.1 Completeness** — crash, placeholder, dead URL, no demo account. Release build on a real device; every URL in metadata loads; login apps give review credentials in *App Review Information*.
2. **2.3 Metadata** — screenshots must show the real app in use (not only splash/login); description claims must exist in the app. iPad screenshots must show iPad UI, not stretched iPhone UI.
3. **5.1.1 Privacy** — privacy policy URL in ASC **and** reachable inside the app; label matches every SDK; purpose strings specific ("to import the photo you add bubbles to"), not "We need access".
4. **5.1.2(i) Data sharing / AI** — explicit disclosure + permission **before** personal data (photos, voice) goes to a third party, AI services included. Never gate features on tracking consent.
5. **ATT** — prompt required before tracking / IDFA (AdMob personalised ads). Wait for ATT result before loading ads. `NSUserTrackingUsageDescription` + Google `SKAdNetworkItems` (incl. `cstr6suwn9.skadnetwork`). No prompt ⇒ serve non-personalised ads only (whether that alone is fine: UNVERIFIED). <https://developer.apple.com/app-store/user-privacy-and-data-use/>, <https://developers.google.com/admob/ios/quick-start>
6. **3.1.1 IAP** — digital unlocks only via StoreKit (RevenueCat OK). Restore Purchases button required.
7. **3.1.2 Subscriptions** — before purchase show what it unlocks, price, period, auto-renew terms; link Terms of Use (EULA — Apple standard EULA is fine) and privacy policy on the paywall and in the ASC description. Min period 7 days.
8. **4.8 Login services** — Google sign-in as primary login ⇒ also offer an equivalent privacy login (Sign in with Apple qualifies). Own email/password alone: UNVERIFIED as sufficient — prefer Sign in with Apple.
9. **5.1.1(v) Account deletion** — app that creates accounts must delete them in-app (not "email us"); revoke Sign in with Apple token on delete.
10. **1.2 UGC / AI content** — AI-generated content apps need filtering, report mechanism, block abusive users, published contact.
11. **4.2 Minimum functionality / 4.3 Spam** — no thin wrappers; no near-duplicate apps from one account.
12. **4.1 Copycats** — name/icon must not imitate other apps or brands (film posters, studio logos: IP risk 5.2).
13. **4.0 Design / iPad** — if iPad is supported, the layout must work on iPad (reviewers often test on iPad). Otherwise ship iPhone-only.
14. **2.3.6 Age rating** — answer honestly (ads, UGC, AI, web access count).
15. **2.3.7 Name** — app name ≤ 30 chars, no keyword stuffing; subtitle ≤ 30.

## Free account vs paid (from <https://developer.apple.com/support/compare-memberships/>)

Free Apple ID (Personal Team): run on own devices from Xcode; max 10 App IDs,
3 devices, 3 apps per device; profiles + App IDs expire after **7 days**
(re-run to refresh). No App Store Connect, TestFlight, or distribution. Missing
capabilities (no formal list; seen: Push, iCloud, In-App Purchase, Game Center,
Apple Pay; Sign in with Apple / App Groups / Associated Domains UNVERIFIED).
RunnerTests targets also consume App IDs.

Consequence: before paying, everything except IAP purchases, Sign in with Apple
and real ad fill can be built and tested on the iPhone.

## Flutter specifics

- Template ships iPhone **and** iPad (`TARGETED_DEVICE_FAMILY = "1,2"`). Decide per app: keep iPad (13" screenshots, layout QA, all 4 iPad orientations or full-screen) or set `1`.
- `CFBundleLocalizations` must list the app's locales, else iOS and the store treat it as English-only.
- Localize usage strings with `ios/Runner/<lang>.lproj/InfoPlist.strings`.
- `flutter build ipa` → `build/ios/ipa/*.ipa`; if export fails ("requires a provisioning profile") use Xcode Organizer once to create the distribution profile. <https://github.com/flutter/flutter/issues/113977>
- Releases built with `--obfuscate --split-debug-info` need dSYM + symbol upload for Crashlytics (steps UNVERIFIED).
