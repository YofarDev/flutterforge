# Maintaining FlutterForge

Detail for people changing the template itself. Using it: [README.md](../README.md).
Using a generated app: [template-README.md](../template-README.md).

## Generator contract

`dart create_project.dart [options] <destination>` (options: README →
Generator CLI contract).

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

## Shipped tooling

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

## fgen contract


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

## Testing the template

`./scripts/verify_template.sh` (fast, fake tools) and `--full` (real-Flutter
smoke on generated apps) are described in README → Testing the template
itself.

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

## Skill drift checks

`tools/test_template.py` checks the app-facing skills (`flutter-architecture`,
`flutter-testing`) against the template sources, so a renamed file or class
fails `./scripts/verify_template.sh`.

| Check | Level | Rule |
| --- | --- | --- |
| Paths | fast | A backticked `lib/…`, `test/…` or `scripts/…` path must exist. Placeholders (`<f>`, `<name>`, `X`, `[feature]`, `...`) are skipped. |
| Classes | fast | A backticked PascalCase name (`HomeCubit`, `Either<…>`) must appear in the Dart files of `lib/` or `test/`. |
| Snippets | `--full` | A marked Dart block must pass `dart analyze` inside a generated app. |

Names that are absent on purpose go in `ILLUSTRATIVE_PATHS` or
`ILLUSTRATIVE_CLASSES` in the harness.

Fenced blocks are not read by the first two checks, so a wrong name inside a
snippet is only caught if the block is marked. To mark one, put this line right
before its fence:

````markdown
<!-- compile -->
```dart
import 'package:my_flutter_app/core/models/failure.dart';

const Failure example = Failure.unauthorized();
```
````

Each marked block is analyzed as its own library, so it must declare its own
imports. `package:my_flutter_app/` is rewritten to the generated app's name.
Most snippets are illustrative (`Auth*`, `Avatar*`) and stay unmarked.
