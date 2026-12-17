---
name: ios-readiness
description: Make one of the owner's Flutter apps (already working on Android) ready for the App Store - static audit of the iOS project against App Review rules, fix Info.plist / privacy manifest / signing / iPad / ATT / login / IAP gaps, build for simulator and release, smoke-test on the iOS Simulator and on the physical iPhone (free personal team works). Use for "is my app ready for iOS", "make it work on iPhone", "iOS audit", "prepare for App Store review", "test on my iPhone", "why would Apple reject this". Hands off to app-store-release for App Store Connect work.
---

# iOS readiness (Flutter)

Goal: the app builds, runs and passes App Review rules on iOS **before** any
App Store Connect work. Works without a paid Apple Developer account, except
where noted.

Read first, every run:
- `LESSONS.md` (this folder) — what broke last time. Apply it.
- `references/review-rules.md` — rules, sources, `UNVERIFIED` items.
- In the app repo: `docs/app-store/STATUS.md` if it exists (per-app state).

Hand-off: App Store Connect (account, app record, upload, TestFlight,
metadata, submission) → `app-store-release`.

## 1. Static audit (read-only)

```bash
uv run python -I ~/.claude/skills/ios-readiness/scripts/ios_audit.py <app_dir>          # markdown
uv run python -I ~/.claude/skills/ios-readiness/scripts/ios_audit.py <app_dir> --json   # for diffs
```

FAIL = upload blocked or near-certain rejection. WARN = risk or decision.
The script is heuristic (greps `lib/`): confirm each FAIL/WARN in source
before acting; add a check to the script when a new rejection cause is found.

## 2. Decisions (ask the user once, batched)

Only ask what the audit raised:
- **iPad**: keep (needs 13" screenshots, iPad layout QA, all 4 iPad orientations) or iPhone-only (`TARGETED_DEVICE_FAMILY = 1`). Default recommendation: iPhone-only unless the layout already adapts.
- **Ads + ATT**: personalised ads with ATT prompt (+ Google UMP consent), or non-personalised only without prompt.
- **Login (4.8)**: add Sign in with Apple next to Google (needs paid account to test), or drop Google login on iOS.
- **AI / third-party data (5.1.2(i), 1.2)**: consent screen wording before photos/voice leave the device; report/flag control for generated content.
- **Subscriptions**: paywall text (price, period, renewal), Terms (Apple standard EULA <https://www.apple.com/legal/internet-services/itunes/dev/stdeula/> or own), Restore button.
- **Encryption**: confirm only HTTPS/OS crypto → `ITSAppUsesNonExemptEncryption = NO`.

## 3. Fixes (standard recipes)

Info.plist (`ios/Runner/Info.plist`):
- `ITSAppUsesNonExemptEncryption` `<false/>`.
- Specific purpose strings for each `NS*UsageDescription`; localize them in
  `ios/Runner/<lang>.lproj/InfoPlist.strings` for every app locale.
- `CFBundleLocalizations` = the app's ARB locales.
- AdMob: real iOS app id (AdMob console → add iOS app; the Android id does not
  work) in `GADApplicationIdentifier`; Google's full `SKAdNetworkItems` list.
- Google Sign-In: `GIDClientID` + reversed client id URL scheme from
  `GoogleService-Info.plist`.

Bundle id first: an Android package with `_` is not a valid iOS bundle id —
settle the iOS id with the owner before creating any Firebase / AdMob /
RevenueCat / ASC record (they all key on it).

Firebase iOS (if `firebase_options.dart` lacks `ios`):
`firebase apps:create IOS "<app> (ios)" --bundle-id <id> --project <p>`,
`firebase apps:sdkconfig IOS <appId> -o ios/Runner/GoogleService-Info.plist`,
then add `static const FirebaseOptions ios` (+ `case TargetPlatform.iOS:
return ios;`) by hand and bundle the plist.

AdMob iOS (owner's Chrome, owner approves): Apps → Add app → iOS → "not
listed" → name; create the same ad formats as Android; Privacy & messaging →
add the iOS app (with privacy URL) to the EU message, create an **IDFA
explainer** for it. UMP then shows GDPR form → ATT prompt; the app only needs
`NSUserTrackingUsageDescription`. Swap ad unit ids per platform in Dart
(units are platform-specific).

Privacy manifest — create `ios/Runner/PrivacyInfo.xcprivacy` (plist:
`NSPrivacyTracking`, `NSPrivacyCollectedDataTypes`, `NSPrivacyAccessedAPITypes`
for APIs the app's own Swift code uses — usually
only `UserDefaults` CA92.1 if any) and add it to the Runner target. Adding a
file to the Xcode project without opening Xcode (xcodeproj gem ships with
CocoaPods):

```bash
cd <app>/ios && ruby -e 'require "xcodeproj"; p=Xcodeproj::Project.open("Runner.xcodeproj"); t=p.targets.find{|x|x.name=="Runner"}; g=p.main_group["Runner"]; f=g.files.find{|x|x.path=="PrivacyInfo.xcprivacy"} || g.new_file("PrivacyInfo.xcprivacy"); t.resources_build_phase.add_file_reference(f, true); p.save'
```

Tracking keys: by default set `NSPrivacyTracking` to false and leave out the
`NSPrivacyTrackingDomains` key, even when the app shows AdMob ads after the ATT
prompt. The App Privacy label is a separate answer: there, say "used for
tracking". [TN3181](https://developer.apple.com/documentation/technotes/tn3181-debugging-invalid-privacy-manifest)
makes these combinations invalid:

- true with an empty domain list (treat a missing key as the same risk);
- true with a badly formatted domain (no path, query or trailing slash);
- false with domains listed.

Set true only with the real tracking domains listed. Trade-off: iOS blocks
those domains for users who refuse tracking, which could stop ads from loading.

Then re-run the audit: the manifest must show as referenced, with no
`privacy-tracking` FAIL.

Dart-side fixes (Restore button, consent screen, account deletion, Sign in
with Apple, ATT before ads) follow the app's own architecture
(`flutter-architecture`), with ARB strings in every locale, tests for the
cubit logic, `./scripts/fverify.sh --fix` green.

## 4. Builds

Run in background; each can take minutes.

```bash
cd <app> && flutter pub get && (cd ios && pod install --repo-update)   # skip pod if no Podfile (SwiftPM)
flutter build ios --simulator --debug
flutter build ios --release --no-codesign      # catches release-only/AOT/pod issues
```

Common breaks: pod platform lower than a plugin needs (raise
`platform :ios` + `IPHONEOS_DEPLOYMENT_TARGET` together); stale
`Podfile.lock` after plugin upgrades (`pod repo update`, delete lock only as
last resort); missing `GoogleService-Info.plist`.

## 5. Simulator smoke test

**One simulator booted at a time** (owner's machine hits 100% CPU otherwise): `xcrun simctl list devices booted`; shut down the iPhone sim before booting the iPad one; shut down what you booted when done (`xcrun simctl shutdown <udid>`). Parallel agents must not both use simulators.

Use the iOS Simulator tool (`mcp__Claude_Code_iOS_Simulator__control`):
`attach` first, then `launch` the `.app` from
`build/ios/iphonesimulator/Runner.app`. Walk the main flows; screenshot each
screen. Check: permission prompts show the right purpose text; no layout
overflow (notch, home indicator, small SE screen); dark mode; paywall shows
price + terms + Restore; second locale (set via simulator language) shows
translated UI. If iPad is kept, repeat on the iPad simulator.

Red error screen or blank app → read the Dart error from the simulator log
(release/debug `.app` launched without `flutter run` still logs there):

```bash
xcrun simctl spawn <sim_udid> log show --last 2m --predicate 'process == "Runner"' --style compact | grep -iE "flutter|exception|#[0-9]+ "
```

Missing runtime: `xcrun simctl list runtimes`; install the current iOS
runtime in Xcode → Settings → Components (user action).

## 6. Physical iPhone (free personal team OK)

Device: iPhone SE 3 (small screen — good layout stress test). It must be
unlocked, trusted, Developer Mode on.

```bash
xcrun devicectl list devices                 # state must be available/connected
flutter run -d <udid> --release              # or --profile for perf
```

Free-team constraints: profiles expire after 7 days, max 3 sideloaded apps on
the device, 10 App IDs per 7 days. Signing team must be the personal team in
Xcode (Runner → Signing & Capabilities, automatic signing). If the bundle id
is taken by another team, use a temporary suffix locally and **do not commit
it** (record the step in STATUS.md). Capabilities a personal team lacks
(In-App Purchase, Push, maybe Sign in with Apple) must be removed from the
entitlements for the local run only.

Test on device what the simulator cannot: camera, photo saving, speech/mic,
ads loading (test ads), performance, haptics.

## 7. Report and write-back

In the app repo write `docs/app-store/ios-readiness.md` (audit summary,
decisions, fixes done, test results with screenshots paths, open items) and
update `docs/app-store/STATUS.md`:

```markdown
# App Store status — <App>
| Step | State | Date | Notes |
| ios-readiness audit | done/partial | | |
| iPad decision | iPhone-only / iPad | | |
| sim smoke | | | |
| device smoke | | | |
| ASC app record | | | (app-store-release) |
```

Then append to this skill's `LESSONS.md` anything that cost time (dated,
one line each, with the fix). Fix the audit script or this file when a lesson
is general.
