# Agent starting point

- The table below is the tool catalogue; do not read the README to choose a tool. Open [README.md → CLI Tools](README.md#cli-tools) (generated app) or [template-README.md → CLI Tools](template-README.md#cli-tools) (template repository) only when a tool's exact arguments or failure behavior matter.
- Use the repository-local commands below from the project root. Personal shell aliases (`fgen`, `fstr`, etc.) are optional and must not be assumed to exist.
- Project skills live in `.agents/skills/<name>/SKILL.md` (the canonical source; edit it rather than synchronized copies). If your agent does not list them, skim their frontmatter `description` to pick one. Read [flutter-architecture](.agents/skills/flutter-architecture/SKILL.md) before adding a feature or refactoring, and [app-localization](.agents/skills/app-localization/SKILL.md) before translating the app into new languages.

# Available tools

Included in generated apps; scans are advisory and replace neither verification nor manual review.

Run a tool when its question comes up, not as a routine check. `./scripts/fverify.sh --fix` is the gate: run it once when the change is done, and again only after fixing what it reported. While iterating, run only the changed area's tests with `ftest.sh`. Do not add `fgen --check`, `flayout`, `fl10n`, `fcheck`, `fdead` or `farb` runs the task does not call for.

| Command | When to use it | Effects |
| --- | --- | --- |
| `./scripts/fmap.sh [feature [--api]]` | Start of a session, before exploring files; with a feature: its routes, consumers, tests and a test command; `--api`: the feature's public contracts (what its barrel exports) instead of reading its files. | Read-only: one line per feature (one block with a feature; needs `uv`). |
| `./scripts/ftest.sh [paths] [--changed[=REF]] [--slowest[=N]]` | Running tests, with paths or `--changed[=REF]` (tests affected by the git diff, against HEAD or merge-base(REF, HEAD); full suite when in doubt) while iterating; never a bare `flutter test`. | Waits in a machine-wide queue. Full runs share isolates: tests must not leak global state. |
| `./scripts/fverify.sh --fix` | Before finishing any app change. | Applies `dart fix` + `dart format`, then checks format, ARB, analysis and tests. Without `--fix`: no rewrites. A pre-commit hook refuses app code that has not passed it. |
| `./scripts/fgen.sh feature_name [--with-service] [--with-dto] \| [--screen-only]` | Add a new feature; `--screen-only` for a standalone page with no data (help, legal, about). | Writes the scaffold, tests and translations, and wires DI and router (router only with `--screen-only`: module routes, screen, flow test). |
| `./scripts/fgen.sh --batch features.yaml` | Add several features at once (YAML `features:` list with `name`, `screen_only`, `service`, `dto`): wiring, `gen-l10n` and `build_runner` run once. Only the features the task implements. | Same writes as one `fgen` per feature, then one `FGEN ok features=N files=M` line. Nothing is rolled back after publication: on failure run `./scripts/fgen.sh --check`. Needs `uv`; usage errors exit 64. |
| `./scripts/fgen.sh [feature_name] --check` | After a refactor that touches wiring (DI, router, route constants, DI smoke test), or to see what a feature lacks; no name: every feature. | Read-only, resolved by the analyzer (`fdart.dart`). Lines `✓` ok, `✗` proven problem, `!` warning, `–` not applicable, `i` cannot decide. Exit 0, 1 on any `✗`, 2 unknown feature, 64 usage. |
| `./scripts/fstr.sh key "French" "English" [key "French" "English"]...` | Add localization keys (several triples per call). | Updates both ARB files, regenerates localization. |
| `./scripts/fstr.sh --update key "French" "English" [...]` | Change the text of existing keys. | Rewrites both ARB values in place (position and `@key` metadata kept), regenerates localization. |
| `./scripts/fstr.sh --rename old new [--apply]` | Rename a key everywhere (every ARB file and the Dart code). | Preview by default: the exact edit list, written nowhere; references are resolved by the analyzer, dynamic uses are listed under "To check by hand". `--apply` writes, runs `gen-l10n` and `dart analyze`, and restores on failure. |
| `./scripts/fl10n.sh [paths] [--changed[=REF]]` | Find hardcoded user-facing strings; with paths or `--changed` only in those files or the lines changed against HEAD (or merge-base(REF, HEAD)). | Read-only. |
| `./scripts/farb.sh check [arb-dir] [--lang xx]` | After changing translations. | Read-only, blocking. |
| `./scripts/farb.sh diff [arb-dir] [--base REF] [--lang xx] [--json]` | After the source text of keys changed: which translations to look at again (potentially outdated, missing, kept after a deletion). Pair with `check --lang xx`. | Read-only, advisory; against merge-base(REF, HEAD), uncommitted changes included. Exit 0 whatever it finds, 2 on usage or an unresolved base. |
| `./scripts/fimp.sh`, then `--apply` | Repair broken imports. | Preview writes nothing: review it first. Apply keeps its edits even if it then fails. |
| `./scripts/fdead.sh` | Find potentially unreferenced files. | Read-only; resolved imports, from production roots and from tests: dead files, and a test-only section (reachable only from tests). Needs `uv`; cannot prove deletion is safe. |
| `./scripts/fcheck.sh [package_name]` | Review dependencies or one package's imports. | Read-only; check indirect usage before removing a package. |
| `./scripts/fcodegen.sh [--deps] [--l10n] [--models] [--verbose]` | Regenerate code: `pub get`, `gen-l10n`, `build_runner` (no flag: all three, in that order). | Writes generated files. One `FCODEGEN ok ...` line on success; on failure a short block ending in `Log:`. Exit 0, 1 failure, 2 usage. |
| `./scripts/flayout.sh [test files]` | Check a screen against sizes, languages, text scales and RTL (tests calling `testLayout`). | Runs those tests; prints which screen overflows, at what size, language and scale. Exit 1 on any failure; needs `uv`. |
| `./scripts/fclean.sh [app_path...]`, then `--apply` | Disk space is low, or when leaving an app for a while; `--except build` keeps build caches of an app in use. | Dry run lists sizes. Apply removes git-ignored build caches (with the app's Xcode DerivedData), old store renders, `node_modules`/`.venv`, clean idle agent worktrees and merged agent branches (unmerged ones kept), then runs `flutter pub get`. `--xcode-orphans` adds machine-wide DerivedData of deleted projects. |
| `./scripts/fanal.sh [project_path]` | Gather leads for an audit. | Overwrites `flutter_analysis.md`; heuristic. |
| `./scripts/sync_skills.sh [--check]` | After editing a canonical skill. | Updates existing project copies; `--user` (user-level copies) only when requested. |
| `./remove_counter.sh` | Remove the untouched Counter demo from a fresh app, when requested. | Deletes files and rewrites wiring/tests. |

Prerequisites: Bash and Flutter/Dart on `PATH`; most tools also need `uv`.

Store screenshots (`fshots.sh`) and Google Play listings (`fplay.sh`) run from the template checkout: see the `store-screenshots` and `play-store-aso` skills. For a whole listing (text, every image, film, landing page), start with the `store-listing` skill.

The FlutterForge template repository intentionally has no `pubspec.yaml`. Its own gate is `./scripts/verify_template.sh`; use `--full` for real generated-app smoke checks when changing generation or shipped tooling. `verify_template.sh`, `tools/` and `personal_tools/` are not installed into generated apps.

# Flutter

- Run Python scripts with `uv run` (never bare `python`/`pip`).
- `flutter pub add <package>` (never edit pubspec.yaml dependencies manually).
- Log with the static methods of `AppLogger` (e.g. `AppLogger.info('...', tag: '...')`). `create_project.dart`, the standalone generator CLI, writes to `stdout`/`stderr` instead.
- The gate never runs code generation. When needed, run `./scripts/fcodegen.sh` (`--l10n`, `--models`).
- Build iOS with `flutter build ios [--simulator]` or `flutter run`. Never pass `-derivedDataPath`, `BUILD_DIR` or `SYMROOT` pointing into the checkout: each one is another multi-GB copy of the app. Simulator install: `xcrun simctl install booted build/ios/iphonesimulator/Runner.app`.
- After merging an agent's worktree branch, remove it: `git worktree remove <path>` (`--force` if locked), then `git branch -d <branch>`. `./scripts/fclean.sh --only worktrees` lists the ones left behind.
- Keep `test/architecture_test.dart` green: fix the code, not the checker. When the flutter-architecture skill gains a rule, add it to the checker with a negative test (fixtures: the template's `tools/checker_tests/`).
