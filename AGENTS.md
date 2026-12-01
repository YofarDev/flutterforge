# Agent starting point

- The table below is the complete tool catalogue; do not read the README to choose a tool. Open [README.md → CLI Tools](README.md#cli-tools) (generated app) or [template-README.md → CLI Tools](template-README.md#cli-tools) (template repository) only when a tool's exact arguments or failure behavior matter.
- Use the repository-local commands below from the project root. Personal shell aliases (`fgen`, `fstr`, etc.) are optional and must not be assumed to exist.
- Project skills live in `.agents/skills/<name>/SKILL.md` (the canonical source; edit it rather than synchronized copies). If your agent does not list them, skim their frontmatter `description` to pick one. Read [flutter-architecture](.agents/skills/flutter-architecture/SKILL.md) before adding a feature or refactoring, and [app-localization](.agents/skills/app-localization/SKILL.md) before translating the app into new languages.

# Available tools

These commands are included in generated apps. Select the tool relevant to the task; advisory scans do not replace verification or manual review.

| Command | When to use it | File effects / constraints |
| --- | --- | --- |
| `./scripts/fmap.sh` | Start of a session, before exploring files. | Read-only: one line per feature (routes, wiring, layers, barrel dependencies). Orientation only. |
| `./scripts/ftest.sh [paths] [--slowest[=N]]` | Running tests: with paths while iterating (`./scripts/ftest.sh test/features/<f>/`), never a bare `flutter test`. `--slowest` before optimizing a slow suite. | Machine-wide queue shared with every project. A full run (no paths) groups test files into shards that share an isolate (tests must not leak global state) and skips the architecture gate when `lib/` is unchanged since its last green run (`FORGE_ARCH_ALWAYS=1` forces it). `FORGE_QUEUE=0` disables the queue, `FORGE_TEST_AGGREGATE=0` the shared isolate. |
| `./scripts/fverify.sh --fix` | Before finishing any app change. | Runs `dart fix --apply` + `dart format` on the source dirs, then the gate (format check, analyze, tests); refuses `dart fix` when it would touch more than 25 files (an SDK migration — decide separately). Without `--fix`: the same gate, no rewrites (CI form). |
| `./scripts/fgen.sh feature_name [--with-service] [--with-dto]` | Add a new feature. | Writes a lean scaffold with its module, barrel, tests and translations, and wires the module into DI, router and the DI test at the `// fgen:` markers; refuses existing feature directories. |
| `./scripts/fstr.sh key "French" "English" [key "French" "English"]...` | Add localization keys. | Updates both ARB files once and regenerates localization once; pass several triples in one call. Placeholders must match; keys must be new. |
| `./scripts/fl10n.sh` | Find hardcoded user-facing strings. | Read-only scan; review findings, then add keys with `./scripts/fstr.sh`. |
| `./scripts/farb.sh check [arb-dir] [--lang xx]` | After writing or changing translations (ARB files). | Read-only, blocking gate: keys, placeholders, ICU syntax, CLDR plural categories, glossary (`l10n/glossary.yaml`), script, length. One line per failure, non-zero exit; `fverify.sh` runs it when uv is present. `score` is a stub. |
| `<flutterforge>/scripts/fshots.sh <cmd>` (run from an app root; not copied into apps) | App Store / Play screenshots for an app with a `store_shots.yaml` and a kit-based integration-test harness: `refresh`, or `capture`, `render`, `copy-parents`, `qa`, `diff`, `sheet`, `copy-check`, `kit`, `status`. | `capture` boots one ASC simulator at a time and refuses if any simulator is booted; `render`/`copy-parents` write `assets/appstore/<version>/` (gitignored); the rest are read-only apart from `build/store_shots/`. One `FSHOTS <cmd> ok\|fail` summary line, non-zero exit on problems. See the `play-store-screenshots` skill. |
| `<flutterforge>/scripts/fplay.sh <cmd>` (run from an app root; not copied into apps) | Update the Google Play listing through the Play Developer API instead of Play Console: `check` (offline), `diff` (read-only), `push` (text, screenshots, feature graphic, all languages in one edit), `pull` (live listing to files), `notes` (release notes). Config `play_listing.yaml`. | `push` and `notes` commit an edit: with `--changes-not-sent-for-review` it is a draft, without it the changes are sent for review (needs explicit approval). Needs a service-account key outside the repo (`~/.config/flutterforge/play-service-account.json`). One `FPLAY <cmd> ok\|fail` line; exit 3 = credentials/access. See the `play-store-aso` skill §6a. |
| `./scripts/fimp.sh` then `./scripts/fimp.sh --apply` | Investigate and repair broken imports. | Preview writes nothing. Apply repairs static URI tokens; edits remain if analysis or unresolved repairs cause failure. Review proposals first. |
| `./scripts/fdead.sh` | Investigate potentially unreferenced files. | Advisory, read-only scan; never deletes files and cannot prove deletion is safe. |
| `./scripts/fcheck.sh [package_name]` | Review dependencies or one package's direct imports. | Advisory, read-only inventory; inspect indirect usage, exports, code generation, assets, and platform channels before removal. |
| `./scripts/fanal.sh [project_path]` | Gather leads for an architecture/code audit. | Writes or overwrites `flutter_analysis.md`; findings are heuristic and require source review. |
| `./scripts/sync_skills.sh --check` / `./scripts/sync_skills.sh` | Check skill drift / synchronize edited canonical skills. | Check is read-only; sync updates matching skills in existing optional project targets. `--user` also targets existing user-level copies; use only when that scope is requested. |
| `./remove_counter.sh` | Remove the untouched Counter demo from a freshly generated app when requested. | Deletes Counter files and rewrites demo wiring/tests. Review the diff and run the app quality gate afterward. |

Prerequisites: Bash and Flutter/Dart on `PATH`; `uv` is also required by `fgen`, `fstr`, `fl10n`, `farb`, `fimp`, and `remove_counter.sh`. See the README catalogue for arguments, limitations, and failure behavior. `fimp.py`, `render_feature.py`, and `feature_templates/` are supporting assets invoked by the shell tools.

The FlutterForge template repository intentionally has no `pubspec.yaml`. Its own gate is `./scripts/verify_template.sh`; use `--full` for real generated-app smoke checks when changing generation or shipped tooling. Run app preparation and `./scripts/fverify.sh` inside a generated app. `verify_template.sh`, `tools/test_template.py`, and `personal_tools/` are template-repository tools and are not installed into generated apps.

# Flutter

- Run Python with `uv run` (never bare `python`/`pip`).
- `flutter pub add <package>` (never edit pubspec.yaml manually).
- Log with the static methods of `AppLogger` (e.g. `AppLogger.info('...', tag: '...')`) — never `print()` in app code. (`create_project.dart`, the standalone generator CLI, writes to plain `stdout`/`stderr` instead.)
- `@freezed` classes go in a `models/` or `bloc/` folder, `@JsonSerializable`/`fromJson` classes in `models/`: `build.yaml` runs codegen only there (one-file rebuilds take ~1 s instead of ~30 s). Elsewhere they get no generated part ("Target of URI doesn't exist: '….freezed.dart'"); move the class or extend `build.yaml`.
- Run tests with `./scripts/ftest.sh <paths>` (only the affected area while iterating), never a bare `flutter test`: it queues behind other projects' runs on this machine.
- Run `./scripts/fverify.sh --fix` before finishing any app change and fix everything it reports (lints such as `always_specify_types` and deprecations fail it). Plain `./scripts/fverify.sh` is the non-mutating gate.
- Resolve dependencies and regenerate localization/Freezed/JSON outputs when needed before analysis (`flutter pub get`, `flutter gen-l10n`, `dart run build_runner build --delete-conflicting-outputs`). The gate never runs code generation.
- Keep `test/architecture_test.dart` green: it enforces the layering rules listed in the flutter-architecture skill (dynamic coupling stays review guidance). Add a rule there with a negative test when a skill gains one; the checker's own fixtures live in the template repository (`tools/checker_tests/`).
