# Agent starting point

- The table below is the tool catalogue; do not read the README to choose a tool. Open [README.md → CLI Tools](README.md#cli-tools) (generated app) or [template-README.md → CLI Tools](template-README.md#cli-tools) (template repository) only when a tool's exact arguments or failure behavior matter.
- Use the repository-local commands below from the project root. Personal shell aliases (`fgen`, `fstr`, etc.) are optional and must not be assumed to exist.
- Project skills live in `.agents/skills/<name>/SKILL.md` (the canonical source; edit it rather than synchronized copies). If your agent does not list them, skim their frontmatter `description` to pick one. Read [flutter-architecture](.agents/skills/flutter-architecture/SKILL.md) before adding a feature or refactoring, and [app-localization](.agents/skills/app-localization/SKILL.md) before translating the app into new languages.

# Available tools

Included in generated apps; scans are advisory and replace neither verification nor manual review.

| Command | When to use it | Effects |
| --- | --- | --- |
| `./scripts/fmap.sh [feature]` | Start of a session, before exploring files; with a feature: its routes, consumers, tests and a test command. | Read-only: one line per feature (one block with a feature; needs `uv`). |
| `./scripts/ftest.sh [paths] [--changed[=REF]] [--slowest[=N]]` | Running tests, with paths or `--changed` (tests affected by the git diff, full suite when in doubt) while iterating; never a bare `flutter test`. | Waits in a machine-wide queue. Full runs share isolates: tests must not leak global state. |
| `./scripts/fverify.sh --fix` | Before finishing any app change. | Applies `dart fix` + `dart format`, then checks format, ARB, analysis and tests. Without `--fix`: no rewrites. A pre-commit hook refuses app code that has not passed it. |
| `./scripts/fgen.sh feature_name [--with-service] [--with-dto] \| [--screen-only]` | Add a new feature; `--screen-only` for a standalone page with no data (help, legal, about). | Writes the scaffold, tests and translations, and wires DI and router (router only with `--screen-only`: module routes, screen, flow test). |
| `./scripts/fstr.sh key "French" "English" [key "French" "English"]...` | Add localization keys (several triples per call). | Updates both ARB files, regenerates localization. |
| `./scripts/fl10n.sh` | Find hardcoded user-facing strings. | Read-only. |
| `./scripts/farb.sh check [arb-dir] [--lang xx]` | After changing translations. | Read-only, blocking. |
| `./scripts/fimp.sh`, then `--apply` | Repair broken imports. | Preview writes nothing: review it first. Apply keeps its edits even if it then fails. |
| `./scripts/fdead.sh` | Find potentially unreferenced files. | Read-only; cannot prove deletion is safe. |
| `./scripts/fcheck.sh [package_name]` | Review dependencies or one package's imports. | Read-only; check indirect usage before removing a package. |
| `./scripts/fclean.sh [app_path...]`, then `--apply` | Disk space is low, or when leaving an app for a while; `--except build` keeps build caches of an app in use. | Dry run lists sizes. Apply removes git-ignored build caches (with the app's Xcode DerivedData), old store renders, `node_modules`/`.venv`, clean idle agent worktrees and merged agent branches (unmerged ones kept), then runs `flutter pub get`. `--xcode-orphans` adds machine-wide DerivedData of deleted projects. |
| `./scripts/fanal.sh [project_path]` | Gather leads for an audit. | Overwrites `flutter_analysis.md`; heuristic. |
| `./scripts/sync_skills.sh [--check]` | After editing a canonical skill. | Updates existing project copies; `--user` (user-level copies) only when requested. |
| `./remove_counter.sh` | Remove the untouched Counter demo from a fresh app, when requested. | Deletes files and rewrites wiring/tests. |

Prerequisites: Bash and Flutter/Dart on `PATH`; most tools also need `uv`.

Store screenshots (`fshots.sh`) and Google Play listings (`fplay.sh`) run from the template checkout: see the `store-screenshots` and `play-store-aso` skills.

The FlutterForge template repository intentionally has no `pubspec.yaml`. Its own gate is `./scripts/verify_template.sh`; use `--full` for real generated-app smoke checks when changing generation or shipped tooling. `verify_template.sh`, `tools/` and `personal_tools/` are not installed into generated apps.

# Flutter

- Run Python scripts with `uv run` (never bare `python`/`pip`).
- `flutter pub add <package>` (never edit pubspec.yaml dependencies manually).
- Log with the static methods of `AppLogger` (e.g. `AppLogger.info('...', tag: '...')`). `create_project.dart`, the standalone generator CLI, writes to `stdout`/`stderr` instead.
- The gate never runs code generation. When needed, first run `flutter pub get`, `flutter gen-l10n`, `dart run build_runner build --delete-conflicting-outputs`.
- Build iOS with `flutter build ios [--simulator]` or `flutter run`. Never pass `-derivedDataPath`, `BUILD_DIR` or `SYMROOT` pointing into the checkout: each one is another multi-GB copy of the app. Simulator install: `xcrun simctl install booted build/ios/iphonesimulator/Runner.app`.
- After merging an agent's worktree branch, remove it: `git worktree remove <path>` (`--force` if locked), then `git branch -d <branch>`. `./scripts/fclean.sh --only worktrees` lists the ones left behind.
- Keep `test/architecture_test.dart` green: fix the code, not the checker. When the flutter-architecture skill gains a rule, add it to the checker with a negative test (fixtures: the template's `tools/checker_tests/`).
