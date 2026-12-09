# FlutterForge

A production-ready Flutter template with CLI tools and AI agent skills for robust development.

## What is FlutterForge?

FlutterForge is a template + toolkit that helps you:

- **Start new Flutter projects** with a solid, feature-based architecture. The goal is to provide a template that you can use as a starting point for your next Flutter project, with solid foundations for working with agents.
- **Speed up daily development** with utility scripts.
- **Get AI assistance** with shared agent skills for Claude, Codex, and similar tools.

---

## Quick Start

```bash
# 1. Clone this template
git clone <this-repo> flutterforge
cd flutterforge

# 2. Create your new project NEXT TO the template (never inside it)
# This creates a new directory '../my_app'. The destination must NOT already
# exist: the generator refuses to overwrite an existing file, directory
# (empty included) or symlink, so retries can never destroy your work.
# Any standard 'flutter create' arguments are forwarded (e.g. --platforms).
dart create_project.dart --org=com.yourcompany --platforms=android,ios ../my_app

# 3. Start developing
cd ../my_app
flutter run
```

Your new project is automatically configured with:

- Feature-based architecture (BLoC/Cubit)
- Dependency injection (get_it)
- Routing (go_router)
- Localization (EN + FR)
- Freezed models & JSON serialization
- Mocktail for testing
- Inter font
- Example counter feature

For agent-assisted development, start with the generated `AGENTS.md`: its tool
table is the complete catalogue. The generated README (from
[template-README.md](template-README.md#cli-tools)) is the detailed reference
for prerequisites, file effects, and failure behavior.
Use repository-local commands rather than assuming personal shell aliases.

---

## Generator CLI contract (`create_project.dart`)

```
dart create_project.dart [options] <destination>
```

| Option | Meaning |
| ------ | ------- |
| `--org=<org>` or `--org <org>` | Organization (default: `fr.yofardev`). |
| `--project-name=<name>` or `--project-name <name>` | Dart package name. Defaults to the final destination path component. |
| `--description=<desc>` or `--description <desc>` | Project description. A supplied description is kept verbatim; otherwise a default one is written. |
| `--platforms=<platforms>` | Comma-separated platform list forwarded to `flutter create`. |
| `--no-open` | Do not open the project in VS Code. VS Code (if requested) opens only after successful publication. |
| `-h`, `--help` | Show usage. |

Additional rules:

- **Destination.** Exactly one destination is accepted; ambiguous input
  (multiple paths, a missing option value, `--org`/`--project-name`/
  `--description` given twice) is rejected before `flutter create` runs.
  `-h`/`--help` prints usage only in an option position, never as an option's
  value. The destination must not exist — an existing file, an empty or
  non-empty directory, or a symlink (dangling included) is refused without
  being modified — and must be outside the template checkout. Absolute and
  relative destinations work, including paths with spaces and a trailing
  slash.
- **Package name.** The Dart package name is validated (`lowercase_with_underscores`,
  no Dart reserved identifiers) and is never derived from a filesystem path
  beyond its final component. Use `--project-name` when the directory name is
  not a valid package name. Names of packages the app depends on
  (`go_router`, `path`, `intl`, `flutter_test`, ...) are refused up front.
- **Staging.** Generation happens in a hidden staging directory next to the
  destination; the app is analyzed and tested there, then published under its
  final name and re-resolved (`flutter pub get`) at the final path. This
  protects ordinary retries — it is not a guarantee against concurrent
  writers to the same destination.
- **Failures.** A failed generation exits non-zero and keeps the staging
  directory (its path is printed) for diagnosis — unexpected errors (a missing
  tool, a permission error) included. Nothing is ever deleted from a
  caller-supplied directory.
- **Template stamp.** `.flutterforge.json` records the template commit only
  when the template is its own git checkout (not vendored inside another
  repository); uncommitted or untracked template files mark it dirty.
- **Template checks.** Required template files and the `flutter`, `dart` and
  `bash` executables are validated before anything is created; the template
  root is resolved from the generator script location, not your working
  directory.

---

## What's Included

### Template Features

| Feature          | Implementation                                     |
| ---------------- | -------------------------------------------------- |
| Architecture     | Feature-based with data/domain/presentation layers |
| State Management | Cubit (flutter_bloc)                               |
| DI               | get_it                                             |
| Routing          | go_router                                          |
| Models           | freezed + json_serializable                        |
| Testing          | mocktail + bloc_test                               |
| Localization     | flutter_localizations + intl                       |
| Theming          | Material 3 (material_ui), light/dark               |

### CLI Scripts

These scripts are automatically copied to your project's `./scripts` folder:

Run app tools from a generated application's root. Bash and Flutter/Dart must
be on `PATH`; `fgen`, `fstr`, `fl10n`, `farb`, `fimp`, and the separate Counter removal
script also require `uv`.

| Script                                         | Purpose                                               |
| ---------------------------------------------- | ----------------------------------------------------- |
| `./scripts/fverify.sh [--fix]` | Check formatting, analyze, and run tests before finishing an app change. Non-mutating by default; `--fix` first runs `dart fix --apply` and `dart format` on the Dart source dirs (never `build/`). Resolve dependencies and regenerate code when needed. Waits for the machine-wide test queue (below). |
| `./scripts/ftest.sh [paths] [--slowest[=N]]` | `flutter test` through a machine-wide queue (`scripts/fqueue.sh`, lock in `~/.cache/flutterforge/`; heavy lane for full runs, light lane for path-scoped runs), niced, each compile error printed once. Full runs compile test files into a few parallel shards (one compile and one isolate per shard instead of per file) and skip an architecture gate whose inputs are unchanged since its last green run. `--slowest[=N]` prints the slowest files/tests. |
| `./scripts/fguard.sh` | Commit guard, run for you: the first `fverify.sh` run installs a git pre-commit hook that refuses app code without a green full `fverify.sh`. It compares fingerprints and runs no tests. Opt out: `git commit --no-verify`, or `git config flutterforge.commitguard false`. |
| `./scripts/fgen.sh "feature_name" [--with-service] [--with-dto]` | Generate new feature boilerplate (lean Clean Architecture by default; `--with-service` adds a placeholder domain service, `--with-dto` adds a transport DTO). Refuses to overwrite an existing feature. |
| `./scripts/fmap.sh` | Print a one-line-per-feature project map (routes, wiring, layers, barrel dependencies) to orient an agent cheaply. |
| `./scripts/fanal.sh [project_path]`          | Write or overwrite `flutter_analysis.md` with heuristic audit leads for source review. Defaults to the current project. |
| `./scripts/fstr.sh "key" "French" "English" [...more triples] [project_path]` | Add one or more localization keys to both ARB files and regenerate localization once; placeholders must match. |
| `./scripts/fdead.sh`                         | Report potentially unreferenced files (advisory only; never deletes — findings require manual review) |
| `./scripts/fimp.sh`                          | Preview proposed import repairs (writes nothing). `--apply` repairs unambiguous broken imports, then re-runs analysis; verification failure is reported and edits retained. |
| `./scripts/fcheck.sh [package_name]`         | Inventory dependencies or list one package's direct imports (review aid only; inspect exports, indirect usage, code generation, assets and platform channels before changing dependencies) |
| `./scripts/fl10n.sh`                         | Find hardcoded user-facing strings needing l10n      |
| `./scripts/farb.sh check [arb-dir] [--lang xx] [--glossary path]` | Blocking ARB translation gate (keys, placeholders, ICU syntax, CLDR plural categories, glossary terms, script, length); read-only, one line per failure. Run by `fverify.sh` when uv is installed. |
| `./scripts/sync_skills.sh [--check] [--user]` | Check drift without writing (`--check`), or copy every canonical skill file into matching existing optional targets (a target symlinked into another checkout's canonical `.agents/skills/` is never written). `--user` additionally targets user-level copies when requested; missing directories are skipped and extras retained. |

Two store tools stay in this repository; run them from an app root by their
path in the template checkout:

| Script | Purpose | Effects and constraints |
| --- | --- | --- |
| `<flutterforge>/scripts/fshots.sh <cmd>` (run from an app root; not copied into apps) | App Store / Play screenshots for an app with a `store_shots.yaml` and a kit-based integration-test harness: `refresh`, or `capture`, `render`, `copy-parents`, `qa`, `diff`, `sheet`, `copy-check`, `kit`, `status`. | `capture` boots one ASC simulator at a time and refuses if any simulator is booted; `render`/`copy-parents` write `assets/appstore/<version>/` (gitignored); the rest are read-only apart from `build/store_shots/`. One `FSHOTS <cmd> ok\|fail` summary line, non-zero exit on problems. See the `store-screenshots` skill. |
| `<flutterforge>/scripts/fplay.sh <cmd>` (run from an app root; not copied into apps) | Update the Google Play listing through the Play Developer API instead of Play Console: `check` (offline), `diff` (read-only), `push` (text, screenshots, feature graphic, all languages in one edit), `pull` (live listing to files), `notes` (release notes). Config `play_listing.yaml`. | `push` and `notes` commit an edit as a draft (not sent for review); `--submit` sends the changes for review (needs explicit approval), and an app that refuses drafts fails before uploading. `check` also lints the metadata policy and screenshot eligibility. Needs a service-account key outside the repo (`~/.config/flutterforge/play-service-account.json`). One `FPLAY <cmd> ok\|fail` line; exit 3 = credentials/access. See the `play-store-aso` skill (`references/publishing.md`). |

The generator also copies `./remove_counter.sh` to the app root. It deletes
the untouched Counter demo and updates its wiring/tests; use it only for a
freshly generated app when removing that example. Review the diff and run the
app gate afterward. See [the generated app reference](template-README.md#cli-tools)
for detailed tool constraints and failure behavior.

**Shipped tooling is an explicit allowlist.** The generator copies only the
scripts and support assets listed in `shippedScripts` and `shippedScriptAssets`
(in `create_project.dart`) — a new file
dropped into the template's `scripts/` directory does not automatically ship
into generated apps. `verify_template.sh` and `tools/test_template.py` are
template-maintenance tools and stay repository-only. Personal automation
(`fbuild.sh`, `pre_script_claude.sh`) lives in the template repository's
`personal_tools/` directory and is never installed into generated apps.

**Machine-wide `flutter` shim (optional).** `personal_tools/install_flutter_shim.sh`
puts `personal_tools/flutter_shim.sh` first on `PATH` as `flutter`: every bare
`flutter test` / `flutter analyze` on the machine (any project, any agent) then
waits for the same queue as `ftest.sh`/`fverify.sh` and runs niced; every other
flutter command passes straight through. `--check` reports status, `--remove`
uninstalls.

`fimp` supports static library-header URI tokens, relative imports in both
source trees and conditional branches. It preserves comments and reports
unsupported forms without editing them. Preview remains advisory; `--apply`
returns nonzero if analysis or any proposed repair remains unsuccessful.

`fgen` source templates are separate files in `scripts/feature_templates/`.
The standard-library renderer `scripts/render_feature.py` substitutes explicit
values without evaluating shell expressions. Every support file is allowlisted
and validated before project creation.

Generated apps also receive `.github/workflows/flutter-ci.yml`: localization
and Freezed/JSON generation precede the quality gate. Their README explains the
push branch filter and how to require the check through branch protection.
Remote workflow execution must be confirmed in each application's repository.

### Agent Skills

The template copies `.agents/` (the canonical skill source) and `AGENTS.md` into generated projects — and `.codex/` too when a `.codex/` copy exists in the template root (it is an optional sync target; the canonical location is `.agents/skills/`):

- **flutter-architecture** - Enforces clean architecture, proper DI, file cohesion.
- **flutter-testing** - Unit/widget test patterns with mocktail.
- **flutter-audit** - Analyzes codebase for architecture violations.
- **flutter-bloc-provider** - Fixes provider errors, dialog/sheet patterns.
- **flutter-widget-refactor** - Presentation-layer cleanups (widget extraction/merging, rebuild scope) with no behavior change.
- **mobile-ux-audit** - Hands-on UI/UX audit of the running app (investigates and recommends only).
- **flutterforge-upgrade** - Upgrades an app generated from an older template version (3-way merge that keeps the app's customizations).
- **play-store-aso** - Audits and rewrites a Google Play listing (competitors, keywords, copy, limits), then updates Play Console with approval.
- **store-screenshots** - Localised App Store and Play screenshots and feature graphic from real app captures: the `fshots.sh` harness pipeline, a caption gate, and the bundled Script4Me generator (`scripts/app_store_promo_generator.py`) with its automated QA.
- **app-icon** - Designs or redoes the launcher icon: concept, hand-written SVG directions checked on a rendered review sheet (sizes, masks, safe zone, themed icon, peers), then iOS / Android adaptive / Play exports via `flutter_launcher_icons`.
- **flutter-lowend-perf** - Low-end Android performance: a scripted profile-mode take on a real device (safe install guards), per-screen frame stats, widget-build traces, Rive per-animation cost (census + ablation), and fixes such as resting idle Rive loops and adaptive lite motion.

These instructions are available immediately in generated projects instead of recreating them by hand.

`AGENTS.md` carries the complete app command catalogue, maps tasks to
project-local skills, and distinguishes app verification from this template
repository's gate. Skills cover development practices; the README is the
detailed script reference.

---

## Project Structure

```
lib/
├── main.dart                  # Entry point
├── app.dart                   # MaterialApp configuration
├── core/
│   ├── di/
│   │   └── service_locator.dart    # App-wide registrations + feature module calls
│   ├── router/
│   │   ├── app_router.dart
│   │   └── route_constants.dart
│   ├── theme/
│   │   └── app_theme.dart
│   ├── l10n/                  # Localization (.arb files)
│   └── utils/
│       └── logger.dart
└── features/
    └── [feature]/
        ├── [feature].dart         # public barrel (the only cross-feature import)
        ├── [feature]_module.dart  # the feature's DI registrations + routes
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

Each feature follows clean architecture with clear separation:

- **data/**: Repository implementations (concrete data sources).
- **domain/**: Business logic - interfaces, models, services.
- **presentation/**: UI layer - blocs, screens, widgets.

### Adding a New Feature

You can quickly generate boilerplate for a new feature; the scaffolding is
proportional to the feature's complexity:

```bash
./scripts/fgen.sh my_new_feature                           # lean default
./scripts/fgen.sh my_new_feature --with-service            # + placeholder domain service
./scripts/fgen.sh my_new_feature --with-dto                # + transport DTO + serialization
./scripts/fgen.sh my_new_feature --with-service --with-dto # full layout
./scripts/fgen.sh myNewFeature                             # camelCase also works
```

- **Lean default**: freezed domain model (no JSON serialization), repository
  interface, placeholder data source (the external-I/O seam — it returns the
  domain model directly and does not represent a real transport schema),
  repository implementation with typed results and the exception mapper, cubit
  depending on the repository interface, union state, a single screen widget,
  and repository/cubit/screen tests.
- **`--with-dto`**: adds the transport DTO with JSON serialization, the
  DTO→domain conversion, and DTO mapping tests — for real transport schemas.
- **`--with-service`**: inserts a placeholder domain service (with tests)
  between cubit and repository. It must gain actual rules/coordination or be
  removed — a forwarding service is not mandatory architecture.

Generation contract:

- The script must run inside a FlutterForge application; the app root is
  resolved by walking up from the current directory (no fallback project name).
- Feature names are normalized to snake_case and validated as Dart identifiers
  (empty values, separators, `..`, punctuation, invalid starting characters,
  leading/trailing/doubled underscores and Dart reserved identifiers are
  rejected). A name whose generated classes would clash with a type the
  feature imports (e.g. `image`, `page`, `form`, `failure`, `string`) is
  refused before anything is written.
- It refuses to run if the feature's `lib/` or `test/` directory already
  exists (symlinks included) — an existing feature is never partially
  overwritten.
- Files are rendered into a temporary directory and published only after
  validation. Screen localization keys are added via `./scripts/fstr.sh` (with a
  key-collision check); if that or `build_runner` fails, the published (and
  already wired) feature is kept and the script exits non-zero. Finally the new
  feature and the wired files are analyzed; analyzer errors make it exit
  non-zero instead of reporting success.

`fgen` wires the feature itself: it generates `lib/features/<name>/<name>_module.dart`
(the feature's registrations and routes) and inserts it at the `// fgen:` markers
in `service_locator.dart`, `app_router.dart`, `route_constants.dart` and the DI
smoke test, plus a flow test that drives the module's route over a fake data
source. If a marker is missing, it refuses before writing anything and names
the marker line to restore. Then replace the placeholder data source with
real I/O and run
`./scripts/fverify.sh --fix`.

---

## Removing Example Code

From a freshly generated app, remove the untouched Counter demo if you do not
need it:

```bash
./remove_counter.sh
./scripts/fverify.sh --fix
```

This will automatically:

- Delete `lib/features/counter` and `test/features/counter`.
- Remove the counter module call from `service_locator.dart` and its routes from `app_router.dart`.
- Clean up navigation references in the Home screen.
- Update integration tests in `app_test.dart`.

Review the diff afterward. For customized Counter code or wiring, remove the
references manually rather than relying on the template-specific text edits.

---

## Upgrading Existing Apps

Apps are copies, so template improvements do not reach them automatically.
Ask an agent, from the app's root, to follow the
[flutterforge-upgrade skill](.agents/skills/flutterforge-upgrade/SKILL.md)
with this repository's path. It runs one helper:

```bash
uv run --no-project <template>/.agents/skills/flutterforge-upgrade/prepare_upgrade.py --template <template> --dry-run
```

The helper rebuilds what the generator shipped at the app's original template
commit and at the target commit, then plans every changed file against the
app: files the app never touched are updated, files both sides changed are
3-way merged (conflict markers where edits overlap), new files are added only
where the app has that area, and changes to things the app removed are
skipped. Nothing is staged or committed; apps that diverged heavily get the
plan only. The agent then resolves conflicts (the app's own conventions win),
applies the reported dependency changes, adopts opt-in code migrations, and
runs `./scripts/fverify.sh --fix`. Each upgrade writes `.flutterforge.json` so the next one knows its starting point.

---

## Development Commands

These commands run inside a generated app, which has a `pubspec.yaml`:

```bash
flutter pub get                    # Install dependencies
flutter gen-l10n                  # Generate localization
dart run build_runner build --delete-conflicting-outputs # Generate freezed models
flutter analyze                   # Lint code
flutter test                     # Run tests
./scripts/fverify.sh --fix       # dart fix + dart format, then format check + analyze + tests
./scripts/fverify.sh             # Non-mutating gate only (what CI runs)
```

---

## Testing

Comprehensive testing documentation can be found in the [test/README.md](test/README.md) file. It covers:

- Unit, Widget, and Integration tests.
- Best practices for mocking with `mocktail`.
- Naming conventions and checklist.

## Testing the template itself

This repository ships its own verification harness (`tools/test_template.py`,
run with `uv`) with two documented levels:

```bash
./scripts/verify_template.sh          # fast: fake tools — refusals, argument
                                      # parsing, staging, shell contract (~seconds)
./scripts/verify_template.sh --full   # + real-Flutter smoke suite: generates
                                      # apps in throwaway directories, exercises
                                      # every fgen combination, wires DI/routes
                                      # for a generated feature, removes the
                                      # counter (twice), and records versions,
                                      # the template git revision and the
                                      # resolved pubspec.lock (minutes)
```

`verify_template.sh` is the template repository's gate; it is distinct from the
generated apps' `./scripts/fverify.sh` (format check + analyze + test inside an
app) and never invokes itself. The template root intentionally has **no
`pubspec.yaml`** — it is a generator and template source, not a runnable app —
so template-level checks run either against fake tools (fast level) or through
disposable generated apps (full smoke). CI
(`.github/workflows/template-verification.yml`) has been added and validated
locally only; it has not yet run remotely. It targets the fast suite plus the
full smoke on Linux (pinned 3.50.0 baseline and current stable) and macOS
(baseline). Supported SDK/tool prerequisites and the minimum-version policy are
documented in [docs/compatibility.md](docs/compatibility.md).

---

## Customization

### Adding Packages

Edit `packages_to_add.json` in the template root before running `create_project.dart`:

```json
{
  "dependencies": ["package_name"],
  "dev_dependencies": ["dev_package_name"]
}
```

### Changing Default Org

```bash
dart create_project.dart --org=com.mycompany my_app
```

Default org is `fr.yofardev`.

---

## License

MIT License - feel free to use in your projects.
