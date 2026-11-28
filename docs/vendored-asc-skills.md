# Vendored `asc-*` skills

Source: <https://github.com/rorkai/app-store-connect-cli-skills> (MIT, see
[asc-skills-LICENSE](asc-skills-LICENSE)). They drive the `asc` CLI
(<https://github.com/rorkai/App-Store-Connect-CLI>, `brew install asc`).

Pinned commit: `13194595ab6e438f3d2695101d654510c527731d` (2026-11-23).

Refresh: `./personal_tools/vendor_asc_skills.sh` (dry run), then `--apply`,
review the diff, update the pinned commit above.

Local edits: none. Do not edit vendored skills in place — Flutter-specific
rules belong in our own `ios-readiness` and `app-store-release` skills, which
call these. If an upstream skill is wrong, note it in
`app-store-release/LESSONS.md` and override it there.

## Vendored (17)

| Skill | Used for |
| --- | --- |
| asc-cli-usage | flags, output, auth, pagination |
| asc-id-resolver | app / build / version names → IDs |
| asc-signing-setup | bundle IDs, capabilities, certs, profiles |
| asc-app-create-ui | creating the app record (no public API) via browser |
| asc-xcode-build | build numbers, export options (we build with `flutter build ipa`) |
| asc-build-lifecycle | processing state, latest build, cleanup |
| asc-testflight-orchestration | groups, testers, What to Test |
| asc-metadata-sync | pull / validate / push listing metadata |
| asc-localize-metadata | translate metadata |
| asc-whats-new-writer | release notes |
| asc-release-flow | stage, validate, submit |
| asc-submission-health | readiness, review status, rejections, cancel |
| asc-aso-audit | App Store keyword / subtitle audit |
| asc-screenshot-resize | validate and resize screenshot sizes |
| asc-revenuecat-catalog-sync | ASC products ↔ RevenueCat |
| asc-subscription-localization | localize IAP / subscription names |
| asc-crash-triage | TestFlight crashes and feedback |

Not vendored: ad-hoc distribution, analytics, Apple Ads, in-app events,
notarization (macOS), PPP pricing, Wall of Apps, workflow graphs, shots
pipeline (we use `play-store-screenshots`).
