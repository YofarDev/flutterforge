# app-store-release lessons

One dated line per lesson: symptom → cause → fix. Newest last. Read before every run.

- 2026-11-28 setup: `asc` CLI sends telemetry by default → run `asc telemetry disable` once after install.
- 2026-11-28 setup: App record creation and App Privacy label have no public API → browser (owner signs in) or manual in ASC.
- 2026-11-28 la_cabine review: Apple token revoke needs Firebase Apple provider "OAuth code flow" config (Team ID, Key ID, .p8) → add in Phase 1 after enrollment; code must not block deletion when revoke fails after a successful reauth.
