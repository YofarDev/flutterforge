---
name: app-localization
description: Translate one of the owner's Flutter apps (ARB files) into new languages, or bring existing languages up to date, with cheap translator subagents (Haiku low effort, or GLM flash via zcode) held to a blocking gate (`scripts/farb.sh check`), a stronger model escalated only for failing strings, and the per-language wiring (supportedLocales, iOS CFBundleLocalizations / InfoPlist.strings / knownRegions, Android locales_config, fonts, RTL). Use for "translate the app", "add languages", "add Polish/Swedish/…", "localize the UI", "update translations after new strings", "fill missing translations".
---

# App localization (orchestrator playbook)

The orchestrator plans, briefs, checks and commits. Translator subagents only write ARB files and run the gate.
The policy (which languages, CLDR plural tables, sources) is in
[target-languages.md](../app-store-aso/references/target-languages.md); read §3, §5 and §6 first. Store listings and
screenshots are separate jobs (`app-store-aso`, `play-store-aso`, `store-screenshots`).

Read [LESSONS.md](LESSONS.md) first: past mistakes and the checks that caught them.

## 0. Facts to collect once per app

- ARB location: `l10n.yaml` `arb-dir` and `template-arb-file`. In the template layout these are `lib/core/l10n` and
  `app_localizations_en.arb`; unrot uses `lib/l10n` and `app_en.arb`. New file = `<prefix>_<locale>.arb` with the
  Flutter locale code: `pl`, `nb`, `zh_Hant`, `pt_BR`. gen-l10n needs a language-only fallback file
  (`app_zh.arb` before `app_zh_Hant.arb`); the apps already have `zh` (Simplified) and `pt` (Brazilian).
- Sources: English (template) **and French**. `fstr.sh` makes the owner write both, and French is the source of truth
  there. Giving the translator both sources disambiguates the English.
- Context: `./scripts/farb.sh check` prints `info: … N/M keys have a description`. If many keys lack one, backfill them
  first (§1).
- Keys that must never change (language-picker endonyms `lang_*`, `contactEmail`, codes): mark them in the template
  with `"@key": {"x-doNotTranslate": true}` **before** the first run. The gate then requires a verbatim copy (rule
  `do-not-translate`). Values that are only an email, URL, number or symbols are exempt from the script and
  untranslated rules automatically.
- Glossary: `l10n/glossary.yaml` at the app root. Start from [glossary.example.yaml](glossary.example.yaml).
  - The gate enforces `do_not_translate`, `terms` and `max_length`.
  - `register` and `notes` are guidance for translators.
  - Fill it with the app name, brand and feature names, currencies and the tu/vous-style choices **before** the first
    language.
- Reference UI words: Flutter's own Material translations,
  `<flutter_localizations rootUri from .dart_tool/package_config.json>/lib/src/l10n/material_<lang>.arb` (BSD-3).
  Pass the path; the translator reads it for Cancel/OK/Share/Settings…

## 1. Backfill descriptions (only when coverage is low)

One cheap subagent per feature folder. Brief: "For each key in `<template arb>` listed below, find its use in
`lib/features/<f>/` (grep `l10n.<key>` / `.<key>`). Write `@<key>.description`: where it appears (screen and widget
type, e.g. button, title, toast), who reads it, and any hard length limit. Also set `x-maxLength` for buttons, chips and
tabs (roughly the English length × 1.5). Set `"x-doNotTranslate": true` on keys that must stay identical in every
language (language-picker endonyms, contact emails, codes). Change only `@key` metadata. Validate the result as JSON. Run
`./scripts/farb.sh check --lang en`. Report the number of keys described." The owner skims the result once.

## 2. Batches

- **One translator agent per language**, at most 2 at once (owner rule). Every agent writes a different file, so they
  never collide. For a small update (fewer than 30 new keys), one agent can do several languages.
- **Inside the agent:** batches of 80-150 keys, grouped by feature (key prefix or usage folder), in template order.
  Whole-feature batches keep the terms consistent.
- **Update mode** (new strings only): the batch is the keys reported by
  `./scripts/farb.sh check --lang <l>` as `missing-key`. The existing translations of the same feature are the few-shot
  examples.
- **Source text edited** (keys that already exist): `missing-key` does not see them. Run
  `./scripts/farb.sh diff --lang <l> --json` (advisory, against the merge-base with `main`; `--base REF` to change it):
  it lists the potentially outdated keys with their `@metadata`, the missing ones and those kept after a deletion.
  The batch is the outdated and missing keys; then `./scripts/farb.sh check --lang <l>` stays the blocking gate.
  Exit is 0 whatever it finds. To edit source text yourself: `./scripts/fstr.sh --update key "French" "English"`
  (position and `@key` metadata kept); to rename a key: `./scripts/fstr.sh --rename old new` (preview), then `--apply`.

## 3. Translator brief (Haiku, effort low) — fill the `{{…}}` and paste

```text
You translate the UI strings of the Flutter app {{APP}} ({{ONE_LINE_PITCH}}) into {{LANG_NAME}} (Flutter locale
{{LOCALE}}). Work only in {{APP_ROOT}}. Write only {{ARB_DIR}}/{{PREFIX}}_{{LOCALE}}.arb (create it if missing).
Do not touch any other file, do not commit, do not run flutter.

Sources per key: English in {{ARB_DIR}}/{{TEMPLATE}} (with "@key" description, placeholders, x-maxLength) and French in
{{ARB_DIR}}/{{PREFIX}}_fr.arb. When English is ambiguous, the French tells you the meaning.
Glossary: {{APP_ROOT}}/l10n/glossary.yaml. Keep every do_not_translate term exactly as written, use the fixed
translations given under `terms` for {{LOCALE}}, and follow register/notes ({{REGISTER_SUMMARY}}).
Standard UI words: reuse the wording of {{MATERIAL_ARB}} (Flutter's own {{LANG_NAME}} translations) for the same
concepts (Cancel, OK, Settings, Share, Delete…).
Existing {{LANG_NAME}} translations in the target file are the style reference: match their terms and tone.

Rules:
- Natural {{LANG_NAME}} as a native app would say it, not word-for-word. Short for buttons, chips, tabs; respect
  x-maxLength (East Asian wide characters count 2).
- Keys whose "@key" entry has "x-doNotTranslate": true (language names in their own language like "Français" or
  "日本語", emails, codes) are copied verbatim from the English source, character for character. Never translate them,
  even if the gate's script rule seems to ask for it. Emails, URLs and numbers are never translated either.
- Never change placeholders: keep every {name} exactly, keep plural/select structure, keep select case names.
- Plurals: {{LANG_NAME}} needs these plural categories: {{CLDR_CATEGORIES}}. Write every one of them in every
  {count, plural, …} message, plus `other`. "=0"/"=1" branches from the source may stay as extras.
- Keep leading/trailing spaces, the number of \n, a final "…" or ":" the same as the source.
- Translate only message keys. Do not copy "@key" metadata into the target file. Put "@@locale": "{{LOCALE}}" first.
  Keep keys in template order.

Method: work in batches of about 100 keys by feature ({{BATCH_HINT}}). Write each batch to
.dart_tool/farb/{{LOCALE}}/batch_NN.json as a flat JSON object {key: translation} (01, 02, …; a later batch may
re-send corrected keys). Then merge all batches into the ARB (template order, existing translations kept) with:
  uv run --no-project python -I .agents/skills/app-localization/merge_batches.py {{ARB_DIR}}/{{TEMPLATE}} {{ARB_DIR}}/{{PREFIX}}_{{LOCALE}}.arb {{LOCALE}}
Then run:  ./scripts/farb.sh check --lang {{LOCALE}}
To fix failures, write the corrected keys to a new batch file and merge again (or edit the ARB directly).
Each output line is file:key: rule: message. Fix every failure line (rules: missing-key, placeholders, icu-syntax,
plural-categories, glossary-dnt, glossary-term, max-length, script, untranslated, whitespace, ending…) and re-run.
Warnings ("warn:") are optional to fix. At most 2 fix rounds after the first run.

Done = the gate prints 0 failures, or you stop after 2 fix rounds. Report in under 150 words: keys written, the
gate's summary line, the keys still failing with their rule, and any source string you found ambiguous.
```

Fill `{{CLDR_CATEGORIES}}` from target-languages.md §5. `{{BATCH_HINT}}` names the feature prefixes, e.g.
"settings*, shop*, combat*, then the rest".

## 4. Escalation brief (Sonnet, effort medium) — only for keys still failing or flagged

```text
You fix and review a few {{LANG_NAME}} ({{LOCALE}}) UI strings of the Flutter app {{APP}} written by a small model.
Files: source {{ARB_DIR}}/{{TEMPLATE}} (English + "@key" context) and {{ARB_DIR}}/{{PREFIX}}_fr.arb (French), target
{{ARB_DIR}}/{{PREFIX}}_{{LOCALE}}.arb, glossary {{APP_ROOT}}/l10n/glossary.yaml. Edit only the target file, and only
the keys listed below. Do not commit.

Keys: {{KEY_LIST_WITH_GATE_LINES}}

For each key:
1. Annotate errors MQM-style: category (accuracy, omission, terminology, grammar, fluency, locale convention,
   placeholder/plural), severity (minor, major, critical), and the error span.
2. Write the corrected translation. Keep placeholders and plural/select structure, use the CLDR categories
   {{CLDR_CATEGORIES}}, and the glossary.
3. Run ./scripts/farb.sh check --lang {{LOCALE}} until it shows 0 failures for these keys.

Report a table: key | errors found (category/severity) | old → new. Add the gate's summary line. Keep it under 300
words.
```

## 5. Orchestrator review (never skip)

1. Run `./scripts/farb.sh check` yourself over all languages; trust the exit code, not the agent's report.
2. Read `git diff --stat`: only the expected ARB files changed.
3. Spot-check 10 random keys per language. Look for short buttons, plurals, and glossary terms. For languages you can
   read, read them.
4. Run `flutter gen-l10n`, then `./scripts/fverify.sh --fix` (it runs the gate again).
5. Commit per language or per batch of languages: `feat(l10n): add Polish and Swedish` plus the owner's trailer.
   Commit only when the owner asked for commits in this task.

## 6. Wiring checklist for a NEW language (target-languages.md §8)

- [ ] **Flutter.** `MaterialApp` uses `AppLocalizations.supportedLocales` and `localizationsDelegates`, which gen-l10n
  derives from the ARB files. Check that no hand-written `supportedLocales` list exists
  (`grep -rn "supportedLocales" lib`). Check that `GlobalMaterialLocalizations` supports the locale: all 34 policy
  languages are supported. Watch for an "unsupported locale" warning in the debug console.
- [ ] **iOS.**
  - Add the Apple code to `ios/Runner/Info.plist` `CFBundleLocalizations` (`pl`, `sv`, `da`, `nb`, `fi`, `nl`, `uk`,
    `zh-Hant`, `he`…).
  - Create `ios/Runner/<code>.lproj/InfoPlist.strings`, translating every `NS*UsageDescription` key present in the
    other `.lproj` files (ATT text included) and `CFBundleDisplayName` if the others localize it.
  - Register it in `ios/Runner.xcodeproj/project.pbxproj`: add the code to `knownRegions` and add the file to the
    `InfoPlist.strings` variant group, copying an existing language's entries. A `.lproj` on disk that is missing from
    the pbxproj is **not** bundled.
  - The `ios-readiness` audit checks this; to verify, build and look inside `Runner.app` for `<code>.lproj`.
- [ ] **Android.**
  - If `android/app/src/main/res/xml/locales_config.xml` exists (per-app language picker, Android 13+), add the locale
    (`pl`, `zh-Hant`, `nb`…).
  - If `build.gradle(.kts)` sets `resourceConfigurations` / `localeFilters`, add it there too.
- [ ] **Fonts.**
  - A new script (el, he, Indic) needs a check: every visible custom font has its glyphs, or the system fallback looks
    acceptable. Take one simulator screenshot of a text-heavy screen.
  - Set `fontFamilyFallback` when the mix looks wrong.
  - The screenshot generator also needs fonts: `theme.fonts.by_locale`.
- [ ] **RTL (ar, he).** Layout mirrors: use `EdgeInsetsDirectional` and `AlignmentDirectional`, and set
  `matchTextDirection: true` on directional icons. Arabic already exercises this, so a second RTL language is mostly a
  check.
- [ ] **Layout.** Add the locale to the app's layout-matrix test. Long languages (fi, de, ru, el, hu) overflow first.
- [ ] **Store.**
  - Listing locale(s) per target-languages.md §4 and screenshot tier per §7. These are separate tasks; tell the owner
    which ones are now due.

## 7. Report to the owner

Give:
- the languages done;
- the gate summary for each;
- the escalated keys (count, plus 2-3 examples of what the small model got wrong);
- the wiring items done and the ones still pending;
- what was not verified (e.g. no simulator check of new fonts).
