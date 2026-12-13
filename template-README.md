# {PROJECT_NAME}

A modern Flutter application built with Clean Architecture.

## Working with Agents

Start with [AGENTS.md](AGENTS.md): its tool table is the complete catalogue.
[CLI Tools](#cli-tools) below is the detailed reference for arguments and
failure behavior. Commands below run from this app's root and work without
personal shell aliases. Use the tool relevant to the task; advisory scans are
review aids, not mandatory steps for every change.

Project-local skills live in `.agents/skills/`: read
[flutter-architecture](.agents/skills/flutter-architecture/SKILL.md) for features
and refactors, [flutter-testing](.agents/skills/flutter-testing/SKILL.md) for
tests, [flutter-audit](.agents/skills/flutter-audit/SKILL.md) for deep reviews,
[flutter-bloc-provider](.agents/skills/flutter-bloc-provider/SKILL.md) for
provider errors and dialog/sheet provider boundaries, and
[flutter-widget-refactor](.agents/skills/flutter-widget-refactor/SKILL.md) for
widget/presentation-layer cleanups that keep behavior unchanged. To pull in a
newer FlutterForge template, follow
[flutterforge-upgrade](.agents/skills/flutterforge-upgrade/SKILL.md). Edit this
canonical directory when maintaining skills; use the sync tool only if you keep
copies.

## Architecture

This project follows a **Feature-based Clean Architecture** pattern:

- **Data Layer**: DTOs, Data Sources, and Repository implementations.
- **Domain Layer**: Models, Repository interfaces, and Domain Services (Business Logic).
- **Presentation Layer**: Cubits (State Management), Screens, and Widgets.

Dependencies flow inward only: `presentation → domain ← data`.

## Project Structure

`./scripts/fmap.sh` prints the live map (one line per feature). The layout:

```text
lib/
├── main.dart              # bootstrap (await setupServiceLocator()) + runApp — no other wiring
├── app.dart               # MaterialApp.router + app-scoped providers
├── app_state/             # (optional) state shared by several features: wallet, session…
├── core/                  # infrastructure only — never business logic
│   ├── bloc/              # LatestRequestWins (latest-request-wins reads)
│   ├── di/
│   │   └── service_locator.dart   # App-wide registrations + one call per feature module
│   ├── errors/            # exception_mapper.dart (unknown exception → Failure)
│   ├── l10n/              # ARB files, delegates, localizeFailure
│   ├── models/            # Shared models (Failure)
│   ├── router/
│   │   ├── app_router.dart
│   │   └── route_constants.dart
│   ├── theme/
│   └── utils/             # logger.dart (AppLogger)
└── features/
    └── [feature_name]/
        ├── [feature_name].dart          # public barrel (the only cross-feature import)
        ├── [feature_name]_module.dart   # the feature's DI registrations + routes
        ├── data/
        │   ├── datasources/       # Local/remote data sources
        │   ├── models/            # DTOs (data transfer objects)
        │   └── repositories/      # Repository implementations
        ├── domain/
        │   ├── models/            # Feature models (freezed)
        │   ├── repositories/      # Repository interfaces
        │   └── services/          # Domain coordination logic
        └── presentation/
            ├── bloc/               # Cubits + states
            ├── screens/
            └── widgets/
```

## CLI Tools

The following utility scripts are included in this app. Run them from the app
root. Bash and Flutter/Dart must be on `PATH`; `fgen`, `fstr`, `fl10n`, `farb`, `fimp`, `fclean`, `fmap <feature>`, `fdead`, `flayout`
and `remove_counter.sh` also require [uv](https://docs.astral.sh/uv/).

| Script | Purpose |
|--------|---------|
| `./scripts/ftest.sh [paths] [--slowest[=N]] [flutter test args]` | Run tests (use it instead of a bare `flutter test`). Waits for a slot in a machine-wide queue shared by every project (lock in `~/.cache/flutterforge/test-queue`; runs scoped to paths use a separate light lane, so a one-file check never waits behind another project's full suite; a slot is reclaimed only when its holder and its `flutter test` are both gone), runs niced, and prints each compile error once without tool stack frames. A full run (no paths) imports the test files into `FORGE_TEST_SHARDS` generated entrypoints (default 4, balanced by file size; `.dart_tool/flutterforge/shard_<n>_test.dart`) that run in parallel: one compile and one isolate per shard instead of per file — 2–4× faster on small suites, ~30% on a 260-file one; golden tests, files with library-level `@TestOn`/`@Tags`/`@Timeout`/`@Skip`, files whose `main` returns a Future and files with a `// ftest:isolate` line run in their own isolate (add that line to a test that passes alone but fails in a full run). It also skips `test/architecture_test.dart` when `lib/`, `pubspec.lock` and the checker are unchanged since its last green unfiltered run (only a full run without `--name`/`--tags`-style options records it; always on CI, or `FORGE_ARCH_ALWAYS=1`). `--changed[=REF]` runs only the tests the git diff (against `HEAD`, or against `git merge-base REF HEAD` with `REF`; plus untracked files) can affect, mapped by `scripts/fdeps.py`: the changed feature's tests and its consumers'; the full suite when `lib/core/`, `pubspec`, ARB files or anything it cannot place changed (the one-line output says which file); `fverify.sh` refuses it. `--slowest[=N]` (default 10) runs one isolate per file and prints the slowest files and tests (needs `uv`). Environment: `FORGE_QUEUE=0`, `FORGE_QUEUE_SLOTS` / `FORGE_QUEUE_LIGHT_SLOTS` (default 1), `FORGE_NICE` (default 10), `FORGE_TEST_CONCURRENCY` (default 4 full, 2 scoped), `FORGE_TEST_SHARDS`, `FORGE_TEST_AGGREGATE=0` (one isolate per file). |
| `./scripts/fverify.sh [--fix]` | **Quality Gate**: `dart format` check, then `flutter analyze` + `flutter test` (failures-only reporter; pass `--reporter expanded` for full output). Non-mutating by default; `--fix` first runs `dart fix --apply` and `dart format` on the Dart source dirs (`lib`, `test`, `bin`, `tool`, `integration_test` — never `build/`). A format failure still runs analysis and tests so everything is reported in one pass. Run `--fix` before finishing any change. |
| `./scripts/fguard.sh` | **Commit Guard** (run for you): the first `fverify.sh` run outside CI installs a git pre-commit hook (never replacing an existing one). The hook refuses a commit touching app code (`lib`, `test`, other Dart source dirs, `l10n`, `pubspec.lock`, `analysis_options.yaml`, `build.yaml`, `l10n.yaml`) unless the current working tree passed a full `fverify.sh`. It compares fingerprints and runs no tests; Markdown and `pubspec.yaml` (version bumps) never need a run, verified work can be split into several commits, and passed states are shared between worktrees. Runs narrowed by extra test arguments are not recorded. Opt out: `git commit --no-verify` once, or `git config flutterforge.commitguard false`. |
| `./scripts/fgen.sh "name" [--with-service] [--with-dto] \| [--screen-only]` | **Generate New Feature**: Creates Clean Architecture boilerplate (lean by default; optional layers via flags; `--screen-only` for a standalone page with no data: module routes, localized screen and flow test only) and runs code generation. Refuses to overwrite an existing feature; snake_case or camelCase names. `--check` and `--batch`: see the two rows below. |
| `./scripts/fgen.sh [name] --check` | **Feature Integration Check** (read-only, usable alone): with a name, one feature; without, every feature. Facts come from the analyzer (`scripts/fdart.dart feature-check`), so any accepted form passes (extra arguments, custom route path, renamed files). Checks the module, its DI registration and router wiring, route constants, the DI smoke test, the localization keys it uses against the template ARB, and that generated code exists and is current. Prints one line per finding: `✓` ok, `✗` proven problem, `!` warning, `–` not applicable, `i` cannot decide (says why). Exit 0 (`!` and `i` never fail), 1 on any `✗` or when the analysis cannot run, 2 unknown feature, 64 usage (combined with other options). Run it after a refactor that touches wiring. |
| `./scripts/fgen.sh --batch features.yaml` | **Generate Several Features**: `features.yaml` holds a `features:` list whose items have `name` and the optional booleans `screen_only`, `service`, `dto` (`screen_only` cannot combine with the others; unknown keys, an empty list or a duplicate name are refused with every error listed, exit 64, nothing written). Same layouts as single `fgen`; the wiring is staged and published once, then one `fstr` call (one `gen-l10n`), one `build_runner` run (skipped when no feature has a model or DTO), one format and one analysis. Takes no other argument. Output: one line per feature, then `FGEN ok features=N files=M duration=...`; the full output is in `.dart_tool/flutterforge/logs/`. After publication nothing is rolled back: on failure the features stay in place, the block says what is missing and ends with `Next: ./scripts/fgen.sh --check`. Batch only the features the task implements. Needs `uv`. |
| `./scripts/fstr.sh "key" "FR" "EN" [...more triples] [project_path]` | **Add Localization**: Adds one or more keys to both French and English `.arb` files in one validated pass, then regenerates localization once. Requires a new lowerCamelCase key, valid ARB JSON, and matching placeholders. Defaults to the current project. `--update` (a flag, so a key may be named `update`) changes the text of keys that already exist in both files, keeping their position and `@key` metadata, with the same validation. `--rename old new [--apply] [project_path]` renames a key in every ARB file (ARB metadata included) and in the Dart code: references are resolved by the analyzer (`scripts/fdart.dart l10n-refs`), not by text. Without `--apply` it prints the exact edit list and writes nothing, plus a "To check by hand" list (uses it cannot prove, such as a key built at runtime), never edited. `--apply` refuses when a file changed since planning, writes, runs `flutter gen-l10n` and `dart analyze`, and on failure restores only the files that still hold what the rename wrote. Success: `FSTR ok renamed=old->new arb_files=N dart_edits=M`. |
| `./scripts/fl10n.sh [--test] [PATH...] [--changed[=REF]]` | **Find Unlocalized Strings**: Scans `lib/` (`--test`: and `test/`) for hardcoded user-facing strings that should use `AppLocalizations`. With paths, only those files or directories; with `--changed`, only the lines changed against `HEAD` (plus untracked files), or since `git merge-base REF HEAD` with `=REF`. |
| `./scripts/farb.sh check [arb-dir] [--lang xx] [--glossary path]` | **ARB Translation Gate** (read-only, blocking): reads `arb-dir`, `template-arb-file` and `relax-syntax` from `l10n.yaml` (Flutter defaults otherwise) and checks every translated ARB against the template: missing/extra keys, empty values, ICU syntax, placeholders and select cases, CLDR plural categories (via Babel; `=N` branches count when they cover every integer of a category), `l10n/glossary.yaml` do-not-translate and fixed terms, `x-maxLength`, expected script, untranslated copies, whitespace and endings. A template `@key` with `"x-doNotTranslate": true` (endonyms, emails) must be copied verbatim (rule `do-not-translate`); values that are only an email, URL, number or symbols skip the script and untranslated rules. Prints `file:key: rule: message` per failure and exits 1 on any; warnings (`length-ratio`, `plural-extra`) never fail. `fverify.sh` runs it when the app has ARB files and uv is installed. `farb.sh score <lang>` is a placeholder for the advisory semantic checks. |
| `./scripts/farb.sh diff [arb-dir] [--base REF] [--lang xx] [--json]` | **ARB Change Review** (advisory): after the source ARB file changed, lists the translations to look at again: potentially outdated (source text changed), missing, and kept after a deletion. Compares with `git merge-base REF HEAD` (`--base`, default `main`, else `master`, else `HEAD`: uncommitted changes only); uncommitted changes count. `--lang xx` limits it to one locale; `--json` adds each key's `@metadata`, for a translator brief. Exit 0 whatever it finds, 2 on usage, configuration, outside a git repository or an unresolved base. Use it with `farb.sh check --lang xx`. |
| `./scripts/fcodegen.sh [--all] [--deps] [--l10n] [--models] [--verbose]` | **Code Generation**: `flutter pub get`, `flutter gen-l10n` (skipped without `l10n.yaml`) and `dart run build_runner build --delete-conflicting-outputs` (skipped without `build_runner`), always in that order, stopping at the first failure; no step flag = `--all`. Success: one line, `FCODEGEN ok steps=... duration=...`. Failure: on stderr `FCODEGEN failed step=<step>`, at most 30 relevant lines, `Next:` and `Log:` (the full output is in `.dart_tool/flutterforge/logs/`); `--verbose` streams the tools' output. Two runs in the same app wait for each other. Exit 0, 1 failure, 2 usage or outside an app. `fgen` and `fstr` use it. |
| `./scripts/flayout.sh [test files]` | **Layout Matrix**: runs the tests that call `testLayout` (`test/support/layout_matrix.dart`; every such test file, or the files given) through `ftest.sh`, and prints a summary: `Layout checks: N passed, M failed`, then per failing screen the profiles (`<size> <lang> x<scale>[ rtl|rtl*]`) and the overflow or assertion. Needs `uv`; exit 1 on any failure, 0 when there is no layout test. See [Layout Tests](#layout-tests). |
| `./scripts/fanal.sh [project_path]` | **Audit**: Writes or overwrites `flutter_analysis.md` in the selected project (defaults to the current directory). Heuristic findings guide source review; they do not establish architecture violations. |
| `./scripts/fmap.sh [feature [--api]]` | **Project Map** (read-only): one line per feature with its routes, DI/router wiring, optional layers and barrel dependencies. Run it at the start of a session instead of exploring files. `fmap.sh <feature>` prints one feature's routes, consumers, state, repositories, tests and a test command (needs `uv`). `--api` prints the feature's public contracts, what its barrel exports (read from the syntax tree by `scripts/fdart.dart api`); an unknown feature exits 2. |
| `./scripts/fdead.sh` | **Potentially Unreferenced Files** (advisory only; needs `uv`): follows resolved import/export/part chains (`fdeps.py imports`), not file names, from two kinds of roots: production (`lib/main*.dart`, `bin/`, `tool/`) and tests (`test/**/*_test.dart`, `test/flutter_test_config.dart`, `integration_test/`). *Dead* files are reachable from neither (files that only import each other form one cluster); the *test-only* section lists files reachable from tests but not from production, with the shortest test path as evidence. `--test` also scans test helper files. Never deletes anything — conditional imports count every branch, and custom entry points and reflection are invisible, so review every finding manually. |
| `./scripts/fimp.sh` / `./scripts/fimp.sh --apply` | **Fix Imports** (preview-first): with no flags, displays proposed repairs and writes nothing; `--apply` repairs unambiguous broken imports, then re-runs analysis and reports failure without rollback. Never repairs a `lib/` import into `test/`, and never gives a test helper a `package:` URI. |
| `./scripts/fcheck.sh [package_name]` | **Dependency Inventory** (review aid): compares dependencies with direct imports, or lists imports of one package. Results do not establish that a dependency is removable; inspect exports, indirect usage, code generation, assets and platform channels. |
| `./scripts/fclean.sh [app_path...] [--apply] [--only cats] [--except cats] [--idle-hours N] [--xcode-orphans] [--no-pub-get]` | **Reclaim Disk Space** (dry run first): lists, with sizes, what it would remove from this app (or the apps given) in four categories, and removes it only with `--apply`. `build`: `build/`, `.dart_tool/`, `android/.gradle`, `android/.kotlin`, Python and coverage caches, and the Xcode DerivedData folders whose recorded workspace is this app. `renders`: `assets/appstore/<version>/` for every version except the pubspec one (else the newest; `out_dir` of `store_shots.yaml` is honoured), `assets/appstore/promo/screens`, `ux-audit/screens`, `graphify-out`. `deps`: `node_modules/`, `.venv/`. `worktrees`: linked worktrees of the app that live inside it (agent worktrees under `.claude/worktrees/`) or in an agent folder (`../_worktrees/`, `~/.zcode-executor/worktrees/`, extra ones in `FCLEAN_AGENT_ROOTS`), with no uncommitted or untracked change and no checkout or commit for `--idle-hours` (default 3), plus DerivedData of worktrees that no longer exist; a removed worktree's branch and any `worktree-*` / `task/*` branch without a worktree are deleted only when merged into the app's HEAD (`git branch -d`), so no commit is lost. `--xcode-orphans` adds a machine-wide section (also outside an app): every DerivedData folder whose recorded workspace no longer exists. A path is removed only when git ignores it and it holds no tracked file (outside git, only `build/` and `.dart_tool/`); symlinks are never followed. After removing `.dart_tool/` it runs `flutter pub get` (skip with `--no-pub-get`); the next build, test run and architecture check are slower once. The commit guard's verified state lives in `.git` and survives. Exit 1 if a removal failed, 2 on usage errors. |
| `./scripts/sync_skills.sh [--check] [--user]` | **Sync Skills**: Copies every file of each canonical skill in `.agents/skills` (Markdown, helper scripts, permission bits) into matching skill directories in existing `.codex/skills/` targets. A target skill directory that is a symlink into another checkout's canonical `.agents/skills/` is never written. Missing target/skill directories are skipped and extras are retained. `--check` writes nothing and exits nonzero on drift. `--user` also targets existing `~/.agents/skills/` and `~/.claude/skills/` copies; use when user-level synchronization is requested. |
| `./remove_counter.sh` | **Remove Counter Demo**: Deletes the Counter feature and rewrites its demo wiring/tests. For freshly generated apps with the untouched example; see [Removing Example Code](#removing-example-code). |

The read-only scans (`fmap`, `fl10n`, `farb`, `fgen --check`, `fdead`, `fcheck`, import preview, and skill drift
check) require judgment before acting on their output. `fanal` writes a report;
`fgen`, `fstr`, `fcodegen`, import apply, skill sync, `fclean --apply`, and Counter removal modify files.

`scripts/fimp.py`, `scripts/farb.py`, `scripts/fclean.py`, `scripts/fdeps.py`, `scripts/flayout.py`, `scripts/render_feature.py`, `scripts/fwire.py`, `scripts/fdart.dart`, `scripts/fout.sh` (output convention: one line on success, a bounded block and a log on failure), `scripts/internal/` (code shared by several tools) and `scripts/feature_templates/`
are supporting assets used by the shell entry points. `fdart.dart` needs `package:analyzer` and runs from a kernel snapshot cached in `.dart_tool/flutterforge/` (rebuilt when it, `pubspec.lock` or the SDK change). FlutterForge's
`scripts/verify_template.sh`, `tools/test_template.py`, and `personal_tools/`
are template-maintenance tools and are not shipped into this app.

## Development Commands

```bash
# Dependencies, localization and Freezed/JSON code in one command
./scripts/fcodegen.sh            # or --l10n / --models

# Run tests (queued machine-wide; pass paths to run only the affected area)
./scripts/ftest.sh
./scripts/ftest.sh test/features/<feature>/

# Run the app
flutter run

# Prepare and verify before finishing a change (fix + format + gate)
./scripts/fverify.sh --fix
```

Resolve dependencies and regenerate localization/Freezed/JSON code above when
needed before verification. The gate checks formatting, analyzes, and runs
tests; it never generates missing code, and it rewrites source only with
`--fix`. Any failed step exits
nonzero and must be resolved before finishing.

`fimp` edits static URI tokens in the library header, preserving comments,
strings, prefixes and combinators. It supports relative imports in both `lib/`
and `test/`, including conditional branches. Unsupported forms (such as
annotated directives or URI literals with hex/Unicode escapes) are reported
without edits. Preview is advisory; `--apply` exits nonzero when analysis fails
or a repair remains ambiguous, unresolved or unsupported. Candidate matching
uses filenames, so review every proposal before applying it.

Feature source templates live in `scripts/feature_templates/`; `fgen` renders
them with explicit values through `scripts/render_feature.py`, without shell
evaluation. Keep these assets alongside the scripts when sharing the tooling.

## Continuous Integration

`.github/workflows/flutter-ci.yml` runs on pull requests and pushes to `main`.
It installs the documented Flutter baseline, resolves packages, regenerates
localizations and Freezed/JSON code, then runs `scripts/fverify.sh`. CI checks
formatting and does not fix or reformat committed source. No secrets or signing
credentials are needed.

If your default branch has another name, update the push branch filter. To make
the quality gate mandatory for merges, configure branch protection or a ruleset
to require the `format check + analyze + test` check. The workflow file alone
does not enforce merge protection. The template workflow has been exercised
locally; confirm its first GitHub Actions run in your own repository.

## Adding a New Feature

To add a new feature, use the generation script:

```bash
./scripts/fgen.sh my_new_feature                           # lean default
./scripts/fgen.sh my_new_feature --with-service            # + placeholder domain service
./scripts/fgen.sh my_new_feature --with-dto                # + transport DTO + serialization
./scripts/fgen.sh my_new_feature --with-service --with-dto # full layout
./scripts/fgen.sh help --screen-only                       # page with no data: route + screen + test
./scripts/fgen.sh myNewFeature                             # camelCase also works
```

Layout is proportional to complexity:

- **Lean default** — only what a simple feature needs: freezed domain model
  (no JSON serialization), repository interface, placeholder data source (the
  external-I/O seam; it returns the domain model directly and does NOT
  represent a real transport schema), repository implementation with typed
  results and the exception mapper, cubit depending on the repository
  interface, union state, a single screen widget, and one flow test (the
  module's real wiring and route over a scripted fake data source).
- **`--with-dto`** — additionally generates the transport DTO (with JSON
  serialization), the DTO→domain conversion, and a DTO mapping test. Use it
  when a real transport representation exists (API payloads, cache schemas).
- **`--with-service`** — additionally inserts a placeholder domain service
  between the cubit and the repository (no tests: it only forwards). The
  placeholder must gain actual rules/coordination, with tests for them, or be
  removed — a forwarding service is NOT mandatory architecture (compare
  `CounterService`, which owns real step and bounds behavior, until the
  Counter demo is removed).

Add repository, cubit or screen tests when real mapping, rules or interaction
logic lands; the flutter-testing skill says which.

Generation contract:

- The script must run inside this application; the app root is resolved by
  walking up from the current directory (`pubspec.yaml` + `lib/`). There is no
  fallback project name.
- Feature names are normalized to snake_case and validated as Dart identifiers:
  empty values, path separators, `..`, punctuation, invalid starting
  characters, leading/trailing/doubled underscores and Dart reserved
  identifiers are rejected, and nothing is written for an invalid name. A name
  whose generated classes would clash with a type the feature imports (e.g.
  `image`, `page`, `form`, `failure`, `string`) is refused the same way.
- It refuses to run if the feature's `lib/features/<name>` or
  `test/features/<name>` directory already exists (symlinks included) — an
  existing feature is never partially overwritten.
- Files are rendered into a temporary directory and published only after
  validation. Screen localization keys are then added via `scripts/fstr.sh`
  (with a key-collision check); if that or `build_runner` fails, the published
  (and already wired) feature is kept, the incomplete state is reported, and
  the script exits non-zero. Finally the new feature and the wired files are
  analyzed; analyzer errors make it exit non-zero instead of reporting success.

`fgen` wires the feature itself: it generates `lib/features/<name>/<name>_module.dart`
(the feature's registrations and routes) and inserts it at the `// fgen:` markers
in `service_locator.dart`, `app_router.dart`, `route_constants.dart` and the DI
smoke test, plus a flow test that drives the module's route over a fake data
source. If a marker is missing, it refuses before writing anything and names
the marker line to restore. Then replace the placeholder data source with
real I/O and run
`./scripts/fverify.sh --fix`.

Features wired by hand in `service_locator.dart` / `app_router.dart` keep
working; moving them into a module is optional.

## Layout Tests

`testLayout` (`test/support/layout_matrix.dart`) pumps one screen under a
matrix of profiles and fails on what Flutter reports (overflows, layout
assertions). `LayoutProfile.defaults` is: 320x568 in the template language, 390x844 in
the second language, 360x740 in a long-text language (de, fi, nl, ru, pt, fr, es,
it: the first supported), 390x844 at text scale 1.5, and 390x844 in right-to-left.
Profiles resolve against the supported locales and appear once. Test names are
`<subject> [<size> <lang> x<scale>[ rtl|rtl*]]`.

```dart
// ftest:isolate
import '../../support/layout_matrix.dart';

void main() {
  testLayout('SettingsScreen', () => const SettingsScreen());
}
```

- Start the file with `// ftest:isolate`: loading fonts changes state for the whole isolate.
  `test/features/home/home_layout_test.dart` is the example (a screen whose cubit
  is a fixed fake).
- Widths use the theme's font: every family of `FontManifest.json` is loaded. If the
  theme font is not bundled the first test of the file fails; `fontCheck: false`
  accepts approximate widths.
- Options: `profiles:`, `interact:` (drive the screen before the check), `settle:`.
- `rtl*` is a fake RTL, used when no right-to-left language is supported: it forces
  `TextDirection.rtl` on the template language. It catches overflows and widgets
  that need a `Directionality`; it does NOT catch `EdgeInsets.only(left: 16)` or
  `Alignment.centerLeft`, which render without an error. Use `EdgeInsetsDirectional`
  and `AlignmentDirectional`. It is a robustness check, not an RTL review.
- `./scripts/flayout.sh` runs these tests and summarizes the failures.

## Guardrails

- `test/architecture_test.dart` enforces the layering rules at test time (no cross-feature
  imports into internals, presentation never imports `data/`, no cubit-to-cubit fields,
  `core/` stays infrastructure-only outside the composition roots, registrations only in
  `service_locator.dart` and feature modules).
- `test/core/di/service_locator_test.dart` smoke-tests every DI registration.
- State idioms: union states for load-lifecycle screens (`features/home`), flat `copyWith`
  states for persistent interactive state (`features/counter`). See the `flutter-architecture`
  skill for the full rules.

## Removing Example Code

When starting a freshly generated app, remove the untouched Counter example
if you do not need it:

```bash
./remove_counter.sh
./scripts/fverify.sh --fix
```

The removal script deletes Counter source/tests and updates DI, routes, Home
navigation, and related tests. Review the diff; if you have customized the demo
or its wiring, remove those references manually instead of relying on its
template-specific text edits.
