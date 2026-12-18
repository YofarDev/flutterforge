---
name: app-store-release
description: Take one of the owner's Flutter apps from "iOS-ready" to "approved on the App Store" with the `asc` CLI - Apple Developer account and API key setup, bundle ID + signing, App Store Connect app record, `flutter build ipa` + upload, TestFlight, listing metadata / screenshots / privacy label / age rating / DSA, pre-submit validation, submit for review, review monitoring and rejection handling. Orchestrates the vendored asc-* skills for Flutter. Use for "submit to the App Store", "upload to TestFlight", "App Store Connect", "release iOS version", "Apple rejected my app", "check review status". Run ios-readiness first.
---

# App Store release (Flutter + asc)

Read first, every run:
- `LESSONS.md` (this folder) and `../ios-readiness/LESSONS.md`.
- `references/asc-setup.md` — every App Store Connect setting: who answers, which command.
- `references/process.md` — the whole pipeline explained (for the owner's learning; keep it current).
- `../ios-readiness/references/review-rules.md` — rejection rules.
- In the app repo: `docs/app-store/STATUS.md` (per-app state). Resume from it.

Prerequisite: `ios-readiness` done for this app (no FAIL in its audit).

The vendored `asc-*` skills (rorkai, MIT, see flutterforge
`docs/vendored-asc-skills.md`) hold the exact CLI syntax. Load the one named
in each step instead of guessing flags; `asc <cmd> --help` is the final word.

## Hard rules

- **Never** handle the API `.p8` key contents, Apple ID password or 2FA codes.
  The owner creates the key and puts the file on disk; the agent only uses its
  path and IDs.
- Use `--dry-run` first on every mutating `asc` command that supports it.
- Ask the owner before: creating the app record, uploading a build, adding
  external testers, submitting for review, releasing. One approval = one action.
- Privacy label, age rating and DSA answers are legal declarations: the agent
  drafts them from code evidence; the owner confirms each answer.
- Never commit signing material, API keys or `GoogleService-Info.plist`
  changes for a temporary bundle id.

## Phase 0 — account (once, owner)

1. Enroll as individual at <https://developer.apple.com/programs/enroll/> (99 USD/yr, legal name = seller name, 2FA on). Wait for approval email.
2. App Store Connect → Business: accept **Free Apps** agreement; for RevenueCat/IAP also **Paid Apps** agreement + tax + bank. Declare **DSA trader status** (Business → Compliance).
3. API key: Users and Access → Integrations → App Store Connect API → Team key, role **App Manager** (Admin only if creating certificates fails). Download `AuthKey_<KEYID>.p8` once to `~/.appstoreconnect/private_keys/` (chmod 600). Note Key ID + Issuer ID.
4. Install and log in:

```bash
brew install asc
asc telemetry disable
asc auth login            # owner runs it: key id, issuer id, path to .p8 (stored in Keychain)
asc auth status --validate
```

Record "Phase 0 done" in LESSONS.md with any surprise (delays, prompts).

## Phase 1 — per-app identity (once per app)

Load `asc-signing-setup`, `asc-app-create-ui`, `asc-id-resolver`.

1. Bundle ID: use the one in `ios/Runner.xcodeproj` (Runner target). Register it (`asc bundle-ids create … --platform IOS`); add capabilities the app uses (In-App Purchase, Sign in with Apple, Push…). If the id was claimed by another team, pick a new one and update Xcode + Firebase iOS app + RevenueCat + AdMob.
2. Signing: set `DEVELOPMENT_TEAM` to the paid team in the Runner target, automatic signing. Let Xcode/`-allowProvisioningUpdates` create the distribution cert + profile (simplest); `asc-signing-setup` for manual control.
3. App record (no public API): `asc-app-create-ui` browser flow, owner signs in. Name ≤ 30 chars, primary language, bundle id, SKU = bundle id. Verify with `asc apps list`.
4. App info: category, content rights (third-party content? film data, posters → yes + rights), privacy policy URL, support URL (must load).
5. Write the ASC app id into `docs/app-store/STATUS.md`.
6. Apps with Sign in with Apple + account deletion: in Firebase console → Authentication → Apple, fill the **OAuth code flow** section (Apple Team ID, Key ID, Sign in with Apple private key `.p8` created in Certificates, Identifiers & Profiles → Keys). Without it `revokeTokenWithAuthorizationCode` fails and Apple users may be unable to delete their account (5.1.1(v)). Owner uploads the key; agent never handles its contents.
7. RevenueCat apps: create the iOS app in RevenueCat with the iOS bundle id, then build with the iOS key (`--dart-define=REVENUE_CAT_IOS_API_KEY=appl_…` or the app's equivalent). A release without it shows an empty shop → IAP rejection.

## Phase 2 — build + upload

```bash
cd <app>
# bump pubspec build number (+N) — must be higher than any uploaded build
flutter build ipa --release
ls build/ios/ipa/*.ipa
```

Load `asc-build-lifecycle` + `asc-testflight-orchestration`. Upload with
`asc builds upload … --wait` (or `xcrun altool --upload-app` / Transporter).
Processing takes ~5-30 min; the export-compliance prompt disappears when
`ITSAppUsesNonExemptEncryption` is set.

If `flutter build ipa` fails at export ("requires a provisioning profile"),
open `build/ios/archive/Runner.xcarchive` in Xcode Organizer → Distribute once;
later builds work. Log it.

## Phase 3 — TestFlight

- Internal group (owner's Apple ID): immediate, no review. Install TestFlight on the iPhone, test the **release** build: purchases in sandbox (RevenueCat), Sign in with Apple, real ads fill (careful: never click own ads), ATT prompt, deep links.
- External group / public link: first build goes through Beta App Review (~1 day). Needs What to Test text, beta contact email, privacy policy.
- Crashes/feedback: `asc-crash-triage`.

## Phase 4 — listing

Directory per app: `<app>/metadata/` (pulled/pushed by
`asc metadata pull|push`, see `asc-metadata-sync`). Start from the Play listing
(`play-store-aso` output) but rewrite for App Store fields:

| Field | Limit | Note |
| --- | --- | --- |
| Name | 30 | brand + key term |
| Subtitle | 30 | no repeat of name words |
| Keywords | 100 | comma-separated terms of 3+ characters, no spaces around commas or repeated name/subtitle words |
| Promotional text | 170 | editable without review |
| Description | 4000 | not indexed for search; subscription terms + EULA/privacy links if IAP |
| What's New | 4000 | Omit for initial publication. Required on updates via `asc-whats-new-writer`. |

Use real captures and follow [the shared Apple screenshot size guide](../store-screenshots/references/apple-sizes.md)
for capture and upload sets. Run the first-image comparison in `store-screenshots` before localizing a new design.
The pipeline is `<flutterforge>/scripts/fshots.sh`, configured by `store_shots.yaml`
at the app root (see `store-screenshots`'s `references/fshots.md`).

Model routing for screenshots:
- **Refresh:** no agent. Run `fshots.sh refresh` in the background, read its summary
  lines, inspect the initial or changed sheet and follow the acceptance checks in `store-screenshots`.
- **First harness for an app:** Sonnet, medium effort, from the kit
  (`store-screenshots/kit/`).
- **Flaky capture step:** Haiku or zcode, fed only that locale's log.
- **Caption translation:** Haiku or zcode, gated by `fshots.sh copy-check`.

Upload the tier-P locales' copied sets too: an empty slot shows the primary language's
screenshots.

Localise the selected markets from `app-store-aso/references/target-languages.md` §4 (`asc-localize-metadata`), including
keywords per locale (not a copy of en).

Validate before any push. Choose exactly one flag from release history. Use `--first-release` for the first publication and `--update` for all later versions. Require at least one checked locale and zero violations.
Set `VERSION` to the intended release, matching the store-listing inventory when used.
For an update from the app root with `SKILL` pointing to this folder, run
`uv run python -I "$SKILL/scripts/validate_metadata.py" . --version "$VERSION" --update --categories "$CATEGORIES"`.
Use English category names from `listing-notes.md`, comma-separated. Add `--subscription` where applicable. Read every warning.
Drafts for review notes, privacy label and age rating live next to the metadata
(`docs/app-store/listing-notes.md`); resolve every VERIFY item before Phase 5.

## Phase 5 — declarations (owner confirms each answer)

Follow `references/asc-setup.md`: one round of questions for everything below, `asc` before the browser. Run
`scripts/store_products.py check APP_ID` (the listing only names plans sold on iOS) and attach one review
screenshot per purchase (`store-screenshots/references/purchase-shots.md`).

- **App Privacy**: draft from code + SDKs (AdMob: device ID, advertising data, usage, diagnostics, coarse location; Firebase Analytics; RevenueCat: purchase history, user ID; Firebase Auth: email, name, user ID; photos sent to AI = "photos or videos" linked or not). Entered from a file with `asc web privacy` (the owner signs in once), Chrome only if they decline.
- **Age rating** questionnaire (ads, UGC/AI generation, web access…).
- **App Review Information**: contact, notes (explain AI processing, where data goes, how to reach paywall), demo account if login is required.
- **Pricing & availability**, EU DSA status for the account **and** for the app (the owner clicks Confirm), opt out of Mac/Vision Pro if not tested.

## Phase 6 — validate + submit

Load `asc-release-flow` + `asc-submission-health`.

```bash
asc validate --app <APP_ID> --version <x.y.z> --platform IOS --strict
asc review doctor --app <APP_ID> --version <x.y.z> --platform IOS
```

Fix every blocker; re-run `ios_audit.py`; then (owner approval)
`asc review submit … --dry-run` → `--confirm`. Choose manual release for the
first version (release after approval when ready).

## Phase 7 — review + rejection loop

- Status: `asc status --app <APP_ID> --until review-done --timeout 2h` (exit 0 approved, 1 rejected, 7 timeout). Run in background; never poll in a tight loop.
- Rejected: `asc review history …` → copy the full message into `docs/app-store/rejections/<date>.md`, map it to the guideline in `review-rules.md`, fix, reply in Resolution Center if it is a misunderstanding (owner sends), resubmit.
- Add the rejection cause + fix to `LESSONS.md` **and** a check to `ios_audit.py` or `review-rules.md` so the next app avoids it.

## Write-back (every run)

1. Update `docs/app-store/STATUS.md` in the app repo.
2. Append dated lessons to `LESSONS.md` (one line: symptom → cause → fix).
3. If a vendored `asc-*` skill was wrong, note it in LESSONS.md (do not edit vendored files).
4. Update `references/process.md` when a step turned out different from what it says.
