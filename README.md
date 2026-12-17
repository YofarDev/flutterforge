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
| `--verbose` | Stream every step and command output. By default the terminal shows a short summary (or, on failure, the end of the log) and the full log goes to `<app>/.dart_tool/flutterforge/create.log`. |
| `-h`, `--help` | Show usage. |

The destination must not exist and must be outside this checkout. Full
contract (validation, staging, failures, template stamp):
[docs/maintaining.md](docs/maintaining.md#generator-contract).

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

The generator copies the app tools into the app's `./scripts`. Their catalogue
is the generated `AGENTS.md`; arguments, effects and failure behavior are in
the generated README ([template-README.md → CLI Tools](template-README.md#cli-tools)).
Bash and Flutter/Dart must be on `PATH`; most tools also need `uv`.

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

How the shipped set is chosen, the optional machine-wide `flutter` shim and
tool internals: [docs/maintaining.md](docs/maintaining.md#shipped-tooling).

### Agent Skills

The template copies `.agents/` (the canonical skill source) and `AGENTS.md` into generated projects — and `.codex/` too when a `.codex/` copy exists in the template root (it is an optional sync target; the canonical location is `.agents/skills/`):

- **flutter-architecture** - Enforces clean architecture, proper DI, file cohesion.
- **flutter-testing** - What to test per layer, what to fake, and pointers to working tests.
- **flutter-audit** - Analyzes codebase for architecture violations.
- **flutter-bloc-provider** - Fixes provider errors, dialog/sheet patterns.
- **flutter-widget-refactor** - Presentation-layer cleanups (widget extraction/merging, rebuild scope) with no behavior change.
- **mobile-ux-audit** - Hands-on UI/UX audit of the running app (investigates and recommends only).
- **flutterforge-upgrade** - Upgrades an app generated from an older template version (3-way merge that keeps the app's customizations).
- **play-store-aso** - Audits and rewrites a Google Play listing (competitors, keywords, copy, limits), then updates Play Console with approval.
- **[app-store-featuring](.agents/skills/app-store-featuring/SKILL.md)** - Evaluates editorial opportunities early, prepares a nomination and tracks Apple drafts and submissions with separate approvals.
- **store-listing** - Audits, prepares or refreshes store listings, including ASO text, screenshots for every device class, graphics, icon, film and landing page. [The inventory](.agents/skills/store-listing/scripts/listing_status.py) checks one source per store with `--pilot` and reports files, creative approvals and publishing permissions separately.
- **store-screenshots** - Localised App Store and Play screenshots, feature graphic and App Store header / search assets from real app captures: the `fshots.sh` harness pipeline, a caption gate, and the bundled Script4Me generator (`scripts/app_store_promo_generator.py`) with its automated QA.
- **app-icon** - Designs or redoes the launcher icon: concept, hand-written SVG directions checked on a rendered review sheet (sizes, masks, safe zone, themed icon, peers), then iOS / Android adaptive / Play exports via `flutter_launcher_icons`.
- **flutter-lowend-perf** - Low-end Android performance: a scripted profile-mode take on a real device (safe install guards), per-screen frame stats, widget-build traces, Rive per-animation cost (census + ablation), and fixes such as resting idle Rive loops and adaptive lite motion.

These instructions are available immediately in generated projects instead of recreating them by hand.

`AGENTS.md` carries the complete app command catalogue, maps tasks to
project-local skills, and distinguishes app verification from this template
repository's gate. Skills cover development practices; the README is the
detailed script reference.

---

## Project Structure

Feature folders (`data/`, `domain/`, `presentation/`, a public barrel and a
DI/route module per feature) over an infrastructure-only `core/`. The
annotated tree is in the generated README
([template-README.md → Project Structure](template-README.md#project-structure));
in an app, `./scripts/fmap.sh` prints the live map.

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

- **Lean default**: freezed domain model, repository interface, placeholder
  data source, repository with typed failures, cubit, union state, one screen,
  and one flow test over a scripted fake data source.
- **`--with-dto`**: adds a transport DTO with JSON serialization and a DTO
  mapping test, for real transport schemas.
- **`--with-service`**: adds a placeholder domain service (no tests: it only
  forwards). It must gain real rules, with tests, or be removed.

`fgen` wires the feature itself: it generates `lib/features/<name>/<name>_module.dart`
(the feature's registrations and routes) and inserts it at the `// fgen:` markers
in `service_locator.dart`, `app_router.dart`, `route_constants.dart` and the DI
smoke test, plus a flow test that drives the module's route over a fake data
source. If a marker is missing, it refuses before writing anything and names
the marker line to restore. Then replace the placeholder data source with
real I/O and run `./scripts/fverify.sh --fix`. Name validation and failure
behavior: [docs/maintaining.md](docs/maintaining.md#fgen-contract).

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
./scripts/ftest.sh [paths]      # Run tests (never a bare flutter test)
./scripts/fverify.sh --fix       # dart fix + dart format, then format check + analyze + tests
./scripts/fverify.sh             # Non-mutating gate only (what CI runs)
```

---

## Testing

Run tests with `./scripts/ftest.sh [paths]` and gate a change with
`./scripts/fverify.sh --fix`. What to test per layer, what to fake, and
working examples are in the
[flutter-testing skill](.agents/skills/flutter-testing/SKILL.md);
[test/README.md](test/README.md) is the short version.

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

How the harness, CI and SDK support fit together:
[docs/maintaining.md](docs/maintaining.md#testing-the-template) and
[docs/compatibility.md](docs/compatibility.md).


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
