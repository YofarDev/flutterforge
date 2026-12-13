# Plan: tooling wave 2 (after the review follow-ups)

Status: 2026-12-13, revision 3. **Steps 0–11 are implemented on branch
`tooling-wave-2`** (on top of `review-followups`) and merged into `main`
(fast-forward to `b9beb22`). Every step was verified in a generated app; steps 6, 8 and 9 had an
independent review whose findings were fixed before merging. The benchmark
measurement (step 11, "Measure") ran on 2026-12-13 with GLM-5.3-Flash through
zcode; the table is below.

| Step | Commit (merge into `tooling-wave-2`) |
| --- | --- |
| 0 Benchmark tasks 06, 07 | `60747c4` |
| 1 `fout.sh`, `fcodegen` | `e2e30b8` |
| 2 `farb diff`, `internal/git_changes.py` | `4755b7e`, fix `1c1bd6b` |
| 3 `fstr --update`, `internal/icu.py`, `internal/arb.py` | `037c947` |
| 4 `fl10n` paths and `--changed` | `33e3dac` |
| 5 Inter, `testLayout`, `flayout` | `00cc882`, fix `a770b85` |
| 6 `fstr --rename`, `fdart.dart l10n-refs` | `c6ca0b3` (review findings included) |
| 7 `fmap --api` | `3856f60` |
| 8 `fgen --check` | `5ac7e31`, review findings `3a22b18`, lint fix `94a5b7f` |
| 9 `fgen --batch` | `146da5c` (review findings included) |
| 10 `fdead` on two graphs | `7aa20d1` |
| 11 Docs | `756bc36` |

`verify_template.sh --full` is green at `756bc36` (300 tests, 1 skipped).

### Benchmark, before / after

Engine `zcode`, GLM-5.3-Flash, 2 runs per side: `ee0644f` (before the wave)
against `57fa9ab` (after). Results: `tools/agent_bench/results/2026-12-13-*`.
zcode gives only a total token count (input + output, about 97 % cache reads).
Each cell: accept / tokens / minutes, run 1 then run 2.

| Task | Before (`ee0644f`) | After (`57fa9ab`) | Read |
| --- | --- | --- | --- |
| 01 static help | ✓ 1.04M 10.4 · ✓ 0.85M 6.3 | ✓ 1.07M 8.2 · ✓ 1.02M 7.6 | Neutral |
| 02 invoice list | ✓ 3.15M 15.2 · ✓ 3.15M 18.9 | ✓ 6.01M 26.7 · ✓ 5.11M 30.6 | **Worse**: +76 % tokens |
| 04 Spanish | ✗ 1.31M 9.7 · ✓ 2.50M 10.3 | ✗ 0.98M 2.5 · ✗ 1.09M 16.1 (rate limit) | Not comparable |
| 06 update source text | ✓ 0.39M 3.3 · ✓ 0.38M 3.2 | ✓ 0.48M 2.5 · ✓ 0.81M 3.3 | Worse on tokens; small task |
| 07 three features | ✓ 9.95M 34.1 · ✗ 4.61M 30.7 (rate limit) | ✓ 6.30M 20.0 · ✓ 5.48M 34.5 (rate limit) | **Better**: −37 % tokens, −41 % time on the complete runs |

What the session logs (`~/.zcode-executor/runs/<id>/events.jsonl`) show:

- **07**: both "after" runs used `fgen --batch` and ran no `gen-l10n` or
  `build_runner` by hand. The "before" run that completed ran `fgen` 4 times,
  `gen-l10n` twice, `build_runner` once and `ftest` 15 times. This is the
  expected effect.
- **06**: both "after" runs used `fstr --update` as intended. The extra tokens
  come from exploration (`fmap`, `farb` twice), not from reading ARB files.
  The expected saving does not show on a three-line change.
- **02**: the "after" agents ran many of the new checks on top of the gate:
  `fgen --check`, `flayout`, `fl10n --changed`, `fcheck`, `fverify` up to 3
  times, `fcodegen` 3 times, `ftest` 5 times. Tokens and time grew with them.
  A larger tool catalogue makes GLM flash over-verify. Follow-up: say in
  `AGENTS.md` that the advisory scans are for when their question comes up,
  and that `fverify --fix` once at the end is the gate. Then measure 02 again.
  Done in `3d43283`. The re-measure was inconclusive: both runs hit the GLM
  rate limit before their final `fverify`, after 3.92M and 3.48M tokens
  (34.7 and 29.3 min). Run 1 passed acceptance but not fverify; run 2's
  invoice tests failed. Tool use did shrink: no `fgen --check`, `fl10n`,
  `fcheck` or extra `fverify`, and one `flayout`. Run 02 again when the GLM
  quota allows.
- **04**: neither side is meaningful. The app-localization skill hands the
  translation to a background translator agent, and a single headless zcode
  turn ends while it waits ("waiting on the translator agent"). The task needs
  a different setup for zcode (translate inline) before it measures anything.

Measurement caveats:

- Three runs were cut short by GLM rate limits (`1302`, HTTP 429). Their
  tokens were recovered from the session logs. The "after" 07 run 2 still
  passed both checks.
- zcode's permission reviewer often failed to parse its own "allow" verdict
  (`review-failed`) and escalated to a human. The runner denies every
  escalation, so legitimate calls were refused: 8 before and 15 after,
  including `fmap.sh`, `fl10n --changed` and a `fgen --batch` YAML written
  under `/tmp`. This penalizes the "after" side slightly.
- Two runs per side on a weak model: differences under about 30 % are noise.

Original status (before implementation): prerequisites had landed.
`docs/plans/review-followups.md` phases 1–8 (all but 8.1, the benchmark
comparison) are committed on branch `review-followups`, and `--full` is green
at `ee0644f` (204 tests).

This plan builds on what those phases added:
- the benchmark runner (`tools/agent_bench/run.py`);
- `fdeps.py`, `fmap <feature>`, `ftest --changed`;
- `fgen --screen-only`;
- the Cubit-factory DI smoke check;
- the whole-tree allowlist test.

File and line references are to `ee0644f`.

Source: an external review of FlutterForge's scripts (2026-12-13), then the
same reviewer's critique of revision 1 of this plan. Both are kept outside the
repository. Each objection was re-checked against the code before going in
here. The owner asked for all of the recommendations.

## Changes since revision 2

- Line references moved to `ee0644f`; dependencies on review-followups
  removed from the order table, since that plan has landed.
- The owner decided that the template theme uses Inter.
- Step 2 extracts the git helpers from `fdeps.py` instead of writing new
  ones. It also gives `--changed=REF` the same merge-base meaning in
  `ftest`, `fl10n` and `farb diff`.
- Step 10 builds on `fdeps.py`'s existing `resolve_import`.

## Changes since revision 1

1. **The benchmark tasks come first** (step 0). Revision 1 defined them in the
   last step but measured with them before step 2.
2. **`fstr --update` and `--rename` are separate steps** (3 and 6), because
   their risk is very different.
3. **The rename resolves references before it writes anything.** Revision 1
   renamed the ARB files first, then used analyzer errors to find the Dart
   references. That approach has three gaps:
   - it missed `UNDEFINED_METHOD`, so parameterized messages would not have
     been renamed;
   - it found nothing behind a `dynamic` receiver;
   - the analyzer's machine output cannot tell two classes named
     `AppLocalizations` apart.

   The rename now uses resolved elements, and the preview shows exactly the
   edits that `--apply` makes.
4. **fstr uses farb's ICU parser.** fstr's placeholder regex (`fstr.sh:102`)
   sees no argument in `{count, plural, …}`, so a FR/EN mismatch on a plural
   or select argument passes today. Step 3 moves farb's parser into a shared
   module and uses it for adds too.
5. **`fgen --check` checks meaning, not generated lines.** The template's own
   features already differ from what `fwire.py` writes: Home registers with
   `registerHomeFeature(getIt, remoteDataSource: …)`
   (`service_locator.dart:20`) and its route is `/`, not `/home`. Several
   other fixes:
   - `l10n.key` through a local variable, the form `screen.dart.tpl:18`
     generates, is now recognised (revision 1 only looked for
     `AppLocalizations.of(context).key`);
   - file dates (mtime) are no longer a criterion: checkouts and formatting
     change them;
   - results have levels, and only a proven problem fails;
   - it must pass on Home, Counter, a generated feature, a refactored feature
     and a static page.
6. **The layout helper checks which font is really used.** The template ships
   Inter but `app_theme.dart` never selects it, so loading Inter in tests
   would measure nothing. Other fixes: layout files start out isolated
   (`// ftest:isolate`), and the limits of the fake RTL profile are written
   down.
7. **`fmap --api` starts as an MVP.** The module's composition-root functions
   are no longer presented as public API, and the arbitrary "output < 25% of
   source" criterion is gone.
8. **`fgen --batch` prepares all wiring in the stage and checks for
   concurrent edits before publishing.** It reports exactly what was applied
   when something fails part-way through.
9. **`fdead` uses two reachability graphs**, production and tests, so it
   finds lib files that only tests reach, even through intermediate files.
10. **Logs are per run** (kept: the last 10 per tool), and `fcodegen` takes a
    project-local lock.
11. **`farb diff`:**
    - its JSON brief carries the key's metadata;
    - punctuation-only changes are listed for review, not to skip;
    - the localization skill still runs `farb check --lang xx` (a translation
      missing since before the diff is not in it).
12. **`fl10n --changed=REF` uses the merge-base**, like `farb diff` (revision
    1 said so but showed a plain `git diff REF`).
13. **Shared tool code is named:** `scripts/internal/` for the Python modules
    that this wave uses twice, and one Dart tool (`fdart.dart`) for
    everything that needs the analyzer.

## Why

The review keeps every existing script. It finds five gaps that agents still
handle by hand:

1. **Code generation is a sequence that agents have to remember.**
   `flutter pub get`, `flutter gen-l10n`, `dart run build_runner build
   --delete-conflicting-outputs` are spelled out in `AGENTS.md:39`, in the
   `flutterforge-upgrade` and `app-localization` skills, and in the failure
   messages of `fgen.sh` (`:584`).
2. **Stale translations pass every gate.** When the English source of a key
   changes and the other ARB files are not touched, `farb check` reports zero
   failures and zero warnings.
3. **Nothing in a generated app catches layout regressions.** An overflow at
   320 px wide, in German or at 1.5× text scale passes `fverify`.
4. **Editing localization keys means editing ARB files by hand.** `fstr.sh`
   only adds keys and refuses an existing one (`fstr.sh:185`).
5. **Using a feature means reading its implementation.**

It also suggests smaller improvements: running `fgen` for several features at
once, checking an existing feature's wiring again, targeting `fl10n`, and a
better `fdead`.

Principles, in addition to those of the review-followups plan:

- **Extend an existing tool when the job fits its responsibility.** The only
  new commands are `fcodegen` and `flayout`. Everything else is a subcommand
  or a flag of an existing script.
- **Shared code for the tools, extracted at its second use.** FlutterForge
  now carries tool debt as well as app debt: generators, parsers, analyzers.
  This wave adds no parser that already exists elsewhere:

  | Module | Used by (this wave) | Created in |
  | --- | --- | --- |
  | `scripts/fout.sh` | every new or changed shell tool | step 1 |
  | `scripts/internal/git_changes.py` | `fdeps.py` (`ftest --changed`), `farb diff`, `fl10n --changed` | step 2, extracted from `fdeps.py` |
  | `scripts/internal/icu.py`, `scripts/internal/arb.py` | `farb`, `fstr` | step 3 |
  | `scripts/fdart.dart` (`package:analyzer`) | `fstr --rename`, `fmap --api`, `fgen --check` | step 6 |
  | `scripts/fdeps.py` (exists: `resolve_import` `:67`, `changed_files` `:253`) | `fmap`, `ftest --changed`, `fgen --check`, `fdead` | — |
  | `scripts/fwire.py` | `fgen`, `fgen --batch` | — |

  No wider reorganisation of `scripts/`. Every new file goes into the
  `create_project.dart` allowlists, which the whole-tree test (6.1) guards.
  Python modules under `internal/` are stdlib-only unless their caller's shim
  already supplies the package (farb supplies PyYAML and Babel). Scripts that
  run Python from a heredoc (`fstr.sh:87`) put the script directory on
  `sys.path` explicitly.
- **When a tool is unsure, it says so instead of guessing.** A check that
  cannot decide prints an explicit info line. It neither fails nor passes
  silently.
- **Advisory stays advisory.** `farb diff`, `fdead` and `fl10n` never fail a
  gate. Layout tests that a developer adds for a screen do fail it: an
  overflow is a real bug.
- **An error carries its fix:** the step that failed, the relevant lines, the
  next command, and the log path.

## Order and file ownership

| # | Step | Priority | Depends on |
| --- | --- | --- | --- |
| 0 | Benchmark tasks, and the baseline | High | — |
| 1 | `fout.sh` output convention + `fcodegen` | High | — |
| 2 | `farb diff` (+ `internal/git_changes.py`) | High | — (may run alongside 1) |
| 3 | `fstr --update` + shared ICU/ARB modules | High | 1, 2 |
| 4 | `fl10n` paths and `--changed` | High | 2 |
| 5 | Inter in the template theme, layout test helper + `flayout` | High | 1 |
| 6 | `fstr --rename`, resolved (+ `fdart.dart`) | Medium | 3 |
| 7 | `fmap <feature> --api` (MVP) | Medium | 6 |
| 8 | `fgen --check` | Medium | 1, 6 |
| 9 | `fgen --batch` | Medium | 8 |
| 10 | `fdead` on two reachability graphs | Low | — |
| 11 | Final measurement, docs and gate | High | all |

Shared files: `tools/test_template.py`, `create_project.dart`
(`shippedScripts` / `shippedScriptAssets`, `:157-201`), `AGENTS.md`,
`template-README.md`, `docs/maintaining.md`, the skills, `farb.py`
(steps 2 and 3) and `fdart.dart` (steps 6, 7, 8). **At most one agent at a
time writes to a shared file**, and its work lands before the next step
starts. Step 2 touches only `farb.py`, `farb.sh`, `tools/test_farb.py` and
the new `internal/git_changes.py`, so it may run alongside step 1. Every
other step runs in sequence. The main session owns `create_project.dart` and
the docs, and integrates each step.

Gates: while working, the step's targeted tests and the fast
`./scripts/verify_template.sh`. Run `--full` (in the background) after step 5,
after step 9, and at the end. Commit once per step.

**Decided 2026-12-13 (owner): the template theme selects Inter** (see 5.1).
Inter already ships in every app (`create_project.dart:960`), and nothing
used it until now. Step 5 makes the change.

---

## Step 0 — Benchmark tasks and baseline

The benchmark from review-followups phase 3 keeps its tasks in
`tools/agent_bench/tasks/<nn_name>/`, each with a `spec.md` (the prompt) and
an `accept.sh` (acceptance, run from the app root). Add two tasks:

- **`06_update_source_text`.** The app has three languages (the task's setup
  adds a third ARB file). The spec: "The `<key>` button now deletes the draft
  instead of saving it. Update its text in every language."
  - `accept.sh`: the English and French values changed; the third language's
    value changed; `farb.sh check` is green; `ftest.sh test/core/l10n/` is
    green.
- **`07_three_features`.** The spec asks for three small features in one
  task: a static "about" page, a list with a repository, and a settings page
  with a service.
  - `accept.sh`: the three routes resolve; `fverify.sh` is green (no
    `--fix`); the analyzer is clean.

Run both, plus the existing tasks that touch l10n or `fgen` (`01`, `02`,
`04`), with `run.py --rev ee0644f` (or the merge commit on `main`), at the same
model, effort and permissions as the phase-3 baseline.
- Review-followups 8.1 still has to run the existing tasks at that revision.
  If it has already run them, reuse its numbers and run only `06` and `07`.
- Record tokens, tool calls, wall time and acceptance in this plan's status.
  This is the "before" for step 11.

**Done when:** both tasks pass `accept.sh` when done by hand, and the
baseline numbers are in the status.

**Who:** main session (the specs) and `run.py`.

---

## Step 1 — Output convention (`fout.sh`) and `fcodegen`

### 1.1 The convention

Write it in `docs/maintaining.md` under a new "Script output" section, and
apply it to every script this plan creates or changes. Existing scripts adopt
it when they are next changed, not in one big rewrite.

| Situation | Output |
| --- | --- |
| Success | One line on stdout: `FCODEGEN ok steps=deps,l10n,models duration=3.2s`. Step lines before it only when they carry information. |
| Failure | On stderr: `FCODEGEN failed step=models`, then at most 30 relevant lines (errors only, project-relative paths), then `Next: <one command or edit>`, then `Log: <path>`. |
| Levels | Checks print `✓` ok, `✗` error (fails), `!` warning (does not fail), `–` not applicable, `i` cannot decide (does not fail, says why). |
| `--verbose` | Streams the tools' output live. The log is still written. |
| `--json` | Only where another tool or a subagent brief consumes the output (`farb diff`, `fdeps.py`, `fdart.dart`). |
| `--check` / `--apply` | `--check` is read-only verification. `--apply` is required for sensitive rewrites (`fimp`, `fclean`, `fstr --rename`). |
| Exit codes | New tools: 0 ok, 1 failure, 2 usage. Existing tools keep their codes, because tests, `fguard` and the hooks rely on them (`fgen` keeps 64 for usage). |
| Colour | Only on a TTY, and never with `NO_COLOR`. |

**Logs, one per run:**
- the path is `.dart_tool/flutterforge/logs/<tool>-<YYYYmmdd-HHMMSS>-<pid>.log`,
  so two agents in the same app never overwrite each other's diagnostics;
- each run deletes the same tool's logs beyond the 10 newest;
- the `Log:` line always gives the exact path of the run's own log.

### 1.2 `scripts/fout.sh`

`scripts/fout.sh` is sourced the way `fqueue.sh` is, and must work under
Bash 3.2.

```bash
. "$SCRIPT_DIR/fout.sh"
fout_init FCODEGEN "$APP_ROOT"          # per-run log path, start time, prunes old logs
fout_step deps flutter pub get          # runs into the log (live with --verbose); returns the status
fout_fail deps "fix pubspec.yaml, then ./scripts/fcodegen.sh" fout_extract_tail
fout_ok steps=deps,l10n,models          # appends duration=
```

`fout_fail` takes an extractor function name. The helper provides
`fout_extract_tail N` and `fout_extract_grep REGEX`.

### 1.3 `scripts/fcodegen.sh`

```
./scripts/fcodegen.sh                 # = --all: deps, l10n, models
./scripts/fcodegen.sh --l10n          # flags combine: --deps --l10n --models
./scripts/fcodegen.sh --models --verbose
```

- Steps always run in this order: `deps` (`flutter pub get`), `l10n`
  (`flutter gen-l10n`), `models` (`dart run build_runner build
  --delete-conflicting-outputs`). The `models` step is always a full build,
  never `--build-filter` (`fgen.sh:577`). It stops at the first failure.
- A step that does not apply is skipped, and the summary says so: `l10n`
  without `l10n.yaml`, `models` without `build_runner` in `pubspec.yaml`.
- It does not detect changed files: the generators are already incremental.
- **Project-local lock:**
  - two build_runner runs in the same app get in each other's way;
    different apps may still generate in parallel;
  - the lock is `.dart_tool/flutterforge/locks/fcodegen`. Reuse `fqueue.sh`'s
    mkdir-slot primitive with `FORGE_QUEUE_DIR` pointed there and one slot,
    if its API allows it; otherwise use a `mkdir` lock with stale-pid
    detection;
  - a waiting run prints one line:
    `fcodegen: waiting for another run in this app (pid 4312)`.
- Failure extraction and `Next:` for each step:
  - `deps`: last 20 lines. "Next: fix pubspec.yaml (see above), then
    `./scripts/fcodegen.sh`".
  - `l10n`: last 20 lines. "Next: fix the ARB message, then
    `./scripts/fcodegen.sh --l10n` (`./scripts/farb.sh check` locates ICU
    errors)".
  - `models`: `[SEVERE]` and `error` lines, at most 30. "Next: fix the model,
    then `./scripts/fcodegen.sh --models`".
- Outside an app: exit 2. At the template root, the same message as `fmap`
  (`fmap.sh:26-29`).
- `fverify` stays independent of code generation. Its "missing generated
  file" failures get a hint: "run `./scripts/fcodegen.sh`".
- Callers:
  - `fgen.sh` replaces its build_runner block (`:574-586`) with
    `fcodegen.sh --models`, and checks that the script exists among its
    prerequisite checks (`:332`).
  - `fstr.sh` keeps its own `gen-l10n`, because it restores the ARB files
    when that fails.
- Distribution: add `scripts/fcodegen.sh` and `scripts/fout.sh` to
  `shippedScripts`.
- **Tests** (`tools/test_template.py`, with the `FAKE_FLUTTER` / `FAKE_DART`
  stubs, `:72-87`):
  - the step order and the commands run, for each flag combination;
  - a failure stops the later steps, prints `step=`, `Next:` and `Log:`
    (pointing at an existing file), and exits 1;
  - skipped steps;
  - `--verbose`;
  - a usage error exits 2;
  - two concurrent runs in one app: the second waits and says so (a fake
    `dart` that sleeps);
  - runs in two different apps do not wait;
  - logs are pruned beyond 10.

  In `--full`: `fcodegen.sh` in a generated app gives exit 0 and one `ok`
  line.

**Done when:** those tests pass, the fast gate is green, and `fgen.sh`'s
failure message names `./scripts/fcodegen.sh --models`.

**Who:** `sonnet`, `medium`. Its brief is this step, `fgen.sh:525-600` and
the `fqueue.sh` header.

---

## Step 2 — `farb diff`: which translations to look at again

```
$ ./scripts/farb.sh diff --base main
ARB changes since main (merge-base 3f2a1c0), source: app_localizations_en.arb
Added       4 keys
Modified    2 keys (1 punctuation/whitespace only: review the adaptation)
Deleted     1 key

Potentially outdated translations
  draftAction       22 locales
  invoiceSubtitle   18 locales   (punctuation/whitespace)
Missing translations
  invoiceTotal      22 locales
Still present after deletion
  oldBanner         3 locales (de, it, pl)
```

```
$ ./scripts/farb.sh diff --base main --lang de --json
{"base": "main", "mergeBase": "3f2a1c0", "lang": "de",
 "outdated": {"draftAction": {"previousSource": "Save this draft",
                              "currentSource": "Delete this draft",
                              "currentTranslation": "Entwurf speichern",
                              "change": "text",
                              "meta": {"description": "Primary action on the draft sheet"}}},
 "missing":  {"invoiceTotal": {"currentSource": "Total: {amount}",
                               "meta": {"description": "Total on the invoice screen",
                                        "placeholders": {"amount": {"type": "String"}}}}},
 "stale":    ["oldBanner"]}
```

- **Base and changes**, in a new `scripts/internal/git_changes.py`:
  - Extract `git()` and `changed_files()` from `fdeps.py` (`:249-271`) rather
    than writing them again. `fdeps.py` imports the module, and its
    `tools/test_fdeps.py` tests must pass unchanged.
  - Add the merge-base resolution and the changed line ranges, for step 4.
  - **One meaning for `--changed=REF` across tools.** `ftest --changed=REF`
    diffs against `REF` itself today. Switch it to `merge-base(REF, HEAD)`,
    so that on a feature branch, commits added to `main` after the branch
    point no longer select tests. `--changed` alone still means `HEAD`.
    Add the test case to `tools/test_fdeps.py`, and update the ftest header
    and its row in `AGENTS.md`.
  - `--base REF` compares against `git merge-base REF HEAD`.
  - Without `--base`, it uses the merge-base with `main`, or `master`, or
    `HEAD` when neither branch exists. On `main` itself, this means
    uncommitted changes.
  - The header always prints the base it used.
  - The current state is the working tree. The old state is
    `git show <merge-base>:<path>`. A file absent at the base counts as all
    keys added.
  - Git is called through `subprocess` with list arguments.
- **Classification**, on the template (source) ARB file:
  - added / deleted / modified keys. A modification that only changes
    whitespace or punctuation is tagged `"change": "punctuation"` and stays in
    the list: punctuation can change the meaning or need a language-specific
    adaptation, so translators review it too, knowing what kind of change it
    is.
  - **Potentially outdated:** a modified key whose target value is the same at
    the base and now. A locale whose value also changed counts as updated.
  - **Missing:** a locale that lacks an added or modified key.
  - **Stale:** a deleted key still present in a target file.
- **Metadata:** each JSON entry carries the template's `@key` object verbatim
  as `meta` (description, placeholders, and any other field), so the
  translator never has to open the English file.
- Truncation: the text output lists at most 40 keys per bucket, then "… N
  more (use `--json`)". Without `--lang`, the JSON maps each key to its
  locales.
- **Scope is the diff only.** A translation missing since before the base is
  not listed. The `app-localization` skill runs `farb.sh check --lang xx` as
  well, and says why.
- **Exit codes:** 0 whatever the findings (advisory). 2 for usage, config,
  not a git repository, or a base that does not resolve ("Next: pass
  `--base <ref>`").
- **`farb.sh`:** accept `diff`, teach the `HAS_DIR` scan that `--base` takes a
  value (`farb.sh:36-45`), and document `diff` in the help.
- **Tests** (`tools/test_farb.py`, a throwaway git repository per test):
  - an English change with the target untouched gives outdated;
  - the target changed too gives nothing;
  - an added key gives missing;
  - a deleted key still in a target gives stale;
  - a punctuation-only change is listed and tagged;
  - `meta` is copied verbatim;
  - the `--lang` filter, and the JSON shape with and without `--lang`;
  - uncommitted changes count;
  - the merge-base default on a feature branch;
  - a file absent at the base;
  - an unresolvable `--base` exits 2;
  - outside a git repository exits 2;
  - truncation.

**Done when:** `tools/test_farb.py` is green, and the reviewer's scenario
(only the English text of one key changes) lists that key as outdated for
every locale.

**Who:** `sonnet`, `medium`. It may run alongside step 1.

---

## Step 3 — `fstr --update`, on farb's ICU parser

### 3.1 Shared modules

- **`scripts/internal/icu.py`:** move farb's ICU parser out of `farb.py`
  (`ParseError` and the parser, `farb.py:48-217`; `parse_icu` and the node
  walkers `walk`, `arg_kinds`, `simple_names`, `plain`, `:218-260`; and the
  `Msg` wrapper, `:613`, if it has no Babel dependency).
  - It stays stdlib-only. Plural rules (`plural_info`, which needs Babel) stay
    in `farb.py`.
  - `farb.py` imports it. All `tools/test_farb.py` tests must pass unchanged.
- **`scripts/internal/arb.py`:** the strict ARB loader (duplicate keys,
  non-JSON constants, root type: `farb.py:382-433`, also duplicated in
  fstr's heredoc) and `l10n_settings(root)` (arb-dir, template file,
  `relax-syntax`, `use-escaping`, from `load_config`).
  - If it needs PyYAML, fstr runs its Python with `--with 'pyyaml>=6'` the way
    farb.sh does.
- **`fstr.sh` adds keys through these modules.** The FR↔EN comparison becomes
  the set of `(argument name, kind)` from `arg_kinds`, so
  `{count, plural, …}` against `{number, plural, …}` is refused. A message
  that does not parse is refused before anything is written. This is a
  stricter add, so the commit message says so.

### 3.2 `--update`

The subcommands are **flags, not words**: `update` and `rename` are valid key
names, and `fstr.sh update "Mettre à jour" "Update"` already adds a key named
`update`. A key can never start with `--`.

```
./scripts/fstr.sh --update homeTitle "Accueil" "Home" [key fr en]... [projectPath]
```

- Each key must exist in the FR **and** EN files. Otherwise: "Key 'x' does
  not exist; add it with `./scripts/fstr.sh x "…" "…"`", and nothing is
  written.
- It keeps the key's position and its `@key` metadata, and runs the same ICU
  comparison as an add.
- When the arguments of the new text no longer match the
  `@key.placeholders` metadata, it refuses, and the message names the
  metadata to edit.
- All or nothing: both files are validated and written, then one
  `gen-l10n`, and both files are restored if that fails.
- Success line: `FSTR ok updated=1 other_locales_unchanged=22`, then a
  pointer to `./scripts/farb.sh diff --lang <xx> --json` for the translators.
- **Tests** (next to the existing fstr class, `tools/test_template.py:1063`):
  - the plural argument-name mismatch above is refused on add and on update;
  - a message that does not parse is refused on add;
  - every existing fstr test passes;
  - update changes the value, keeps the position and the metadata, and
    leaves the other locales untouched;
  - update on an unknown key changes nothing;
  - update with a mismatch against the metadata changes nothing;
  - update with a `gen-l10n` failure restores both files;
  - a key named `update` can still be added.

**Done when:** those tests and `tools/test_farb.py` pass.

**Who:** `sonnet`, `medium`.

---

## Step 4 — `fl10n` on paths and on changes

```
./scripts/fl10n.sh lib/features/invoices/   # restrict to paths
./scripts/fl10n.sh --changed                # lines changed against HEAD (staged + unstaged) + untracked files
./scripts/fl10n.sh --changed=main           # lines changed against merge-base(main, HEAD), working tree included
```

- Paths (files or directories) restrict the scan. They combine with `--test`.
- `--changed[=REF]`, through `internal/git_changes.py` (step 2):
  - The base is `HEAD` without a value, else `git merge-base REF HEAD`.
  - Changed lines come from the `+c,d` hunk headers of
    `git diff -U0 <base> -- '*.dart'` (working tree against the base), plus
    every line of untracked Dart files.
  - Only findings on those lines are reported. An older string elsewhere in
    the same file is not.
- The header gives the scope: `fl10n: 3 changed files since merge-base(main)
  3f2a1c0, 2 findings`.
- Not a git repository, or a ref that does not resolve: exit 2 with a `Next:`.
  The other exit codes do not change.
- **Tests:**
  - a path restricts the findings;
  - `--changed` reports a new string and not an old one in the same file;
  - an untracked file is scanned completely;
  - `--changed=main` on a branch uses the merge-base: a commit on `main`
    after the branch point is not counted;
  - not a git repository exits 2;
  - the Bash 3.2 test (`:906`) covers the new flags.

**Done when:** those tests pass.

**Who:** `sonnet`, `low` (or `zcode`).

---

## Step 5 — Layout tests: `test/support/layout_matrix.dart` and `flayout`

### 5.1 The helper

```dart
// ftest:isolate
import '../../support/layout_matrix.dart';

void main() {
  testLayout('SettingsScreen', () => const SettingsScreen());
  testLayout(
    'SubscriptionScreen (trial)',
    () => BlocProvider<SubscriptionCubit>.value(
      value: FakeSubscriptionCubit(SubscriptionState.trial()),
      child: const SubscriptionScreen(),
    ),
    interact: (tester) => tester.tap(find.byKey(const Key('plans'))),
  );
}
```

- `testLayout(subject, build, {profiles = LayoutProfile.defaults, interact,
  settle = true})` declares one `testWidgets` per profile, named
  `'<subject> [320x568 en x1.0]'`.
- Default profiles, with languages resolved against
  `AppLocalizations.supportedLocales`:

  | Label | Size (logical px) | Language | Text scale | Direction |
  | --- | --- | --- | --- | --- |
  | compact | 320×568 | template language | 1.0 | LTR |
  | standard | 390×844 | second supported language, else template | 1.0 | LTR |
  | long text | 360×740 | first supported of de, fi, nl, ru, pt, fr, es, it | 1.0 | LTR |
  | accessibility | 390×844 | template language | 1.5 | LTR |
  | rtl | 390×844 | first supported of ar, he, fa, ur | 1.0 | RTL |

  Profiles that resolve to the same combination run once.
- **Fake RTL (`rtl*`), with its limits written down.** When no RTL language
  is supported, the rtl profile forces `TextDirection.rtl` on the template
  language.
  - It catches what Flutter reports: overflows, and assertion errors from
    widgets that require directionality.
  - It does **not** catch a misplaced `EdgeInsets.only(left: 16)` or a
    hard-coded `Alignment.centerLeft`. Those render without an error.
  - The helper's doc comment and the `flutter-testing` skill say so, and
    recommend `EdgeInsetsDirectional` / `AlignmentDirectional`. The profile
    is a robustness check, not an RTL review.
- Each test:
  - sets `tester.view.physicalSize` and `devicePixelRatio = 1.0`, with
    `addTearDown(tester.view.reset)`;
  - pumps the app's real theme and localization delegates (reuse what
    `lib/app.dart` and the existing test helpers use, not a second copy of
    the `MaterialApp` setup);
  - applies `MediaQuery` `textScaler: TextScaler.linear(scale)`;
  - waits with `pumpAndSettle` under a 5 s limit. A screen that never settles
    fails with "pass settle: false for screens with endless animations";
  - runs `interact`, then pumps again.

  Flutter already reports overflows as test failures.
- **Fonts: measure with the font the theme really selects.**
  - `loadAppFonts()` registers every family in `FontManifest.json` (through
    `rootBundle` and `FontLoader`), once per isolate.
  - The first test of each file then reads the family the theme resolves
    (`Theme.of(context).textTheme.bodyMedium?.fontFamily`) and checks that it
    is among the loaded families. If it is not, the test fails with a clear
    message: "layout tests would measure with the test font: the theme's
    font '<family>' is not bundled. Set ThemeData.fontFamily to a bundled
    family, or pass fontCheck: false to accept approximate widths."
  - **Template change (decided):** set `fontFamily: 'Inter'` in
    `lib/core/theme/app_theme.dart`, light and dark themes, as the first
    change of this step. Every new app then renders in Inter.
    - Check that the template's own tests still pass, and that the font is
      declared in the generated `pubspec.yaml` (`create_project.dart:1007`).
    - The template repository itself has no `pubspec.yaml`, so the font only
      loads in generated apps. Layout tests therefore run in `--full` only.
    - `fontCheck: false` remains for apps that use a platform font on purpose.
- **Isolation:** layout test files start with `// ftest:isolate` (the
  existing mechanism, `ftest.sh:324`), because font loading changes state for
  the whole isolate. Sharing an isolate is a later optimisation, after a
  measurement.
- **Examples and cost:**
  - In the template: `test/features/home/home_layout_test.dart` (not
    Counter: `remove_counter.sh` would have to learn about it).
  - `fgen` does not generate layout tests.
  - The `flutter-testing` skill says when to add one: important screens,
    shared components, dense rows, long user or translated text, before a
    release. Once added, the test is blocking through `fverify`.

### 5.2 `scripts/flayout.sh`

```
$ ./scripts/flayout.sh
Layout checks: 15 passed, 2 failed

FAIL SettingsScreen
  320x568 / de / x1.0
  RenderFlex overflowed by 24 pixels on the right
FAIL SubscriptionScreen (trial)
  390x844 / en / x1.5
  RenderFlex overflowed by 42 pixels on the bottom

Log: .dart_tool/flutterforge/logs/flayout-20261213-101500-4312.json
```

- Without arguments, it runs every test file under `test/` that calls
  `testLayout(`. With paths, only those.
- It goes through `ftest.sh`, so the queue applies. It reuses the JSON file
  reporter mechanism of `ftest.sh --slowest` rather than writing a second
  one.
- `scripts/flayout.py` (stdlib) summarises the report:
  - the subject and the profile come from the test name;
  - the error is the first `overflowed by [0-9.]+ pixels` line, else the first
    line of the failure;
  - a compile error is reported once, with a `Next:`.
- Exit 1 when anything fails.
- Distribution: `flayout.sh` in `shippedScripts`, `flayout.py` in
  `shippedScriptAssets`. `test/support/layout_matrix.dart` ships with
  `test/`, which `create_project.dart:873` copies whole.
- **Tests:**
  - fast: `flayout.py` on canned reports (an overflow, a pass, a compile
    error, a failure that is not an overflow).
  - `--full`, in a generated app:
    - the Home layout test is green in every profile;
    - plant a `Row` that overflows at 320 px: `flayout` prints `FAIL`,
      `320x568` and `overflowed by`, and exits 1;
    - with the theme font set to an unbundled family, the font check fails
      with its message;
    - the file passes in a full `ftest.sh` and in a scoped run.

**Done when:** those checks pass, and the template's Home layout test is
green in all its profiles (en, fr, `rtl*`) with Inter selected.

**Who:** `sonnet`, `medium`. It reads the flutter-testing skill and
`ftest.sh` first. The main session checks the helper's API against this
section before the example is written.

---

## Step 6 — `fstr --rename`, resolved before anything is written

```
./scripts/fstr.sh --rename oldTitle newTitle [projectPath]           # preview: the exact edit list
./scripts/fstr.sh --rename oldTitle newTitle --apply [projectPath]
```

### 6.1 `scripts/fdart.dart`

`scripts/fdart.dart` is the one Dart tool for anything that needs the
analyzer. It is run from the app root with `dart run scripts/fdart.dart
<command>`, with `package:analyzer`, which is a direct dev dependency of every
app (`packages_to_add.json`). It is shipped in `shippedScriptAssets`, and kept
lint-clean, because `analysis_options.yaml` does not exclude `scripts/`.

- Measure the cold start. If it is above about 3 s, cache a kernel snapshot
  in `.dart_tool/flutterforge/fdart.dill`, rebuilt when `fdart.dart` or
  `pubspec.lock` changes.
- This step adds the `l10n-refs <key> --json` command. Steps 7 and 8 add
  `api` and `feature-check`.

### 6.2 `l10n-refs <key>`

It uses an `AnalysisContextCollection` over `lib/` and `test/`, with full
resolution.

- **Target identity:** the generated localization class, identified by its
  **library URI** and class name. Both come from `l10n.yaml`: `output-dir`,
  `output-localization-file`, and `output-class` (default
  `AppLocalizations`). A class with the same name in another library never
  matches.
- **Exact references:** every `SimpleIdentifier` whose resolved element is
  the `oldKey` getter **or method** declared on that class, or the
  overriding member in its generated subclasses. This covers `l10n.oldTitle`,
  `l10n.oldCount(2)` and tear-offs, whatever the receiver's form: a local
  variable, `AppLocalizations.of(context)`, or a field. Edits are (file,
  offset, length).
- **To check by hand** (listed, never edited):
  - property accesses and invocations named `oldKey` on a `dynamic` or
    unresolved receiver;
  - string literals equal to `'oldKey'`.
- **Excluded:** the generated output directory. It is regenerated, not
  edited.

### 6.3 The rename

- **Preview (the default):**
  - the ARB edits: every file in the arb-dir (all locales) that holds
    `oldKey` and `@oldKey`;
  - the exact Dart edits (`file:line:col`);
  - the "to check by hand" list;
  - any collision: `newKey` existing anywhere refuses.

  The preview and `--apply` compute the list with the **same** code.
- **`--apply`:**
  1. Compute the plan again, and record a content hash of every file it
     touches.
  2. Just before writing, compare the hashes. If any file changed since
     planning, write nothing ("re-run the preview").
  3. Back up the touched files. Write the ARB edits (key and `@key` renamed in
     place) and the Dart edits (per file, from the last offset to the
     first).
  4. Run `flutter gen-l10n`, then `dart analyze` on `lib/` and `test/`.
  5. On failure (gen-l10n, or new analyzer errors), restore **only the files
     whose content is still what the rename wrote**. A file that someone
     else edited in the meantime is left alone and named, so concurrent work
     is never overwritten. Exit 1.
  6. On success: `FSTR ok renamed=oldTitle->newTitle arb_files=24
     dart_edits=7`, plus the "to check by hand" list when it is not empty.
- `newKey` is validated like an add (lowerCamelCase, reserved members).
- **Tests:**
  - fast, on the shell side, with a fake `dart` that returns a canned plan:
    - the preview writes nothing;
    - a collision refuses;
    - a file changed between planning and apply means nothing is written;
    - a gen-l10n failure restores the files, but not a file that was edited
      concurrently.
  - `--full`, with fixtures in `tools/fdart_tests/`, copied into a generated
    app and run the way `tools/checker_tests/` is (`test_template.py:3871`):
    - getter, method with placeholders, tear-off;
    - `l10n` as a local variable, as `AppLocalizations.of(context)`, as a
      field;
    - a second `AppLocalizations` class in another library is untouched;
    - a `dynamic` receiver is listed and not edited;
    - after `--apply`, the analyzer is clean and the app's tests pass.

**Done when:** those tests pass.

**Who:** `sonnet`, `high`. Review: `opus`, `high`, because the step rewrites
user files.

---

## Step 7 — `fmap <feature> --api` (MVP)

```
$ ./scripts/fmap.sh wallet --api
wallet — public API (3 files via wallet.dart)

// lib/features/wallet/domain/models/wallet.dart
class Wallet {            // freezed
  final int balance;
  final DateTime updatedAt;
}

// lib/features/wallet/domain/repositories/wallet_repository.dart
abstract class IWalletRepository {
  Future<Either<Failure, Wallet>> getWallet();
  Future<Either<Failure, void>> saveWallet(Wallet wallet);
}

// lib/features/wallet/domain/services/wallet_service.dart
class WalletService {
  WalletService(IWalletRepository repository);
  bool canAfford(int price);
  Future<Either<Failure, Wallet>> spend(int amount);
}
```

- **Command:** `fdart.dart api <feature>`, on the unresolved AST
  (`parseString`). No resolution is needed, so it is fast.
- **Scope:** the files the barrel `lib/features/<f>/<f>.dart` exports.
  - It follows `export` transitively, with a visited set so cycles end, and
    honours `show`/`hide`.
  - Without a barrel, it prints "no barrel: nothing in <f> is public outside
    the feature".
- **The module's functions are not listed.** `register<F>Feature` and
  `<f>Routes` belong to the composition roots, and showing them as API would
  invite other features to import them. `fmap <feature>` (6.2) already shows
  DI and router status.
- **MVP content:**
  - public classes with modifiers, `extends` and `implements`;
  - public fields; Freezed models, whose unnamed `const factory` parameters
    become fields;
  - constructors, and method and getter signatures, without bodies, with
    multi-line parameter lists folded onto one line;
  - public enums with their values; public top-level functions.

  It leaves out private members, `@visibleForTesting` members, overrides of
  `toString`, `==` and `hashCode`, generated parts, and all comments.
- **Later, only if used:** Freezed unions (named factories), extensions,
  mixins, typedefs, the first sentence of doc comments.
- A file that does not parse is named, and the others are still printed. An
  unknown feature exits 2 and lists the known ones.
- `fmap.sh` passes `--api` through. Without it, the 6.2 view is unchanged.
- **Tests** (`tools/fdart_tests/`, in `--full`):
  - a Freezed model;
  - a generic `Future<Either<Failure, List<T>>>`;
  - a multi-line signature;
  - transitive exports with a cycle;
  - `show` and `hide`;
  - private and `@visibleForTesting` members hidden;
  - no method body or initializer text in the output (no `=>`, and no
    statement block after a signature);
  - a file that does not parse;
  - the module functions absent.

  Plus a snapshot of the template's Home feature.

**Done when:** those tests pass.

**Who:** `sonnet`, `medium`, after step 6.

---

## Step 8 — `fgen --check`: integration invariants, not scaffold lines

```
$ ./scripts/fgen.sh invoice --check
invoice (default + dto)
✓ Module: registerInvoiceFeature, invoiceRoutes
✓ DI: registerInvoiceFeature called from lib/core/di/service_locator.dart
✓ Router: invoiceRoutes spread in lib/core/router/app_router.dart; route /invoices
! DI smoke test: no check mentions invoice (test/core/di/service_locator_test.dart)
✓ Localization: 4 keys used, all in the template ARB (2 missing in de: ./scripts/farb.sh diff)
✗ Generated: domain/models/invoice.freezed.dart missing

Next: ./scripts/fcodegen.sh --models
```

- `fgen.sh <feature> --check` checks one feature. `fgen.sh --check` checks
  every feature, then prints `FGEN ok features=6 warnings=1` or
  `FGEN failed features=invoice`. It is read-only.
- Combined with another flag: exit 64. An unknown feature: exit 2, listing
  the known features.
- **Command:** `fdart.dart feature-check <feature> --json`, resolved. The
  invariants come from resolved elements, so any accepted form passes:
  extra arguments, line breaks, a custom route path, `l10n` in a local
  variable.

| Check | ✗ error (exit 1) | ! warning | – / i |
| --- | --- | --- | --- |
| Module | `<f>_module.dart` missing; or it declares no routes function, and no register function either (a feature without a screen) | — | `i` when the module only exports something unusual |
| DI | the module's register function is declared but never invoked under `lib/` | invoked, but not from `setupServiceLocator` (where it is called is printed) | `–` for a screen-only feature |
| Router | the routes function is never spread into a `GoRouter` route list under `lib/`; or a `Routes.x` constant the module uses does not exist | — | the route path is printed whatever it is (`/` is fine) |
| DI smoke test | — | `test/core/di/service_locator_test.dart` references nothing from the feature (whatever form 2.1 settles on) | `–` for a screen-only feature |
| Localization | a getter or method used on the generated localization class under the feature does not resolve, **and** the key is missing from the template ARB | the key is in the template ARB but does not resolve (the generated localization code is out of date: `./scripts/fcodegen.sh --l10n`); keys used are missing in some locales (with "`./scripts/farb.sh diff`") | — |
| Generated | a `part '….freezed.dart'` / `part '….g.dart'` file is missing | analyzer errors in the feature that point to generated code (undefined `_$…` / `_$X` mixins, missing generated members): "generated code looks out of date" | `i` when the analyzer cannot run |

- **No date criterion.** Staleness is inferred only from analyzer errors that
  name generated code. A generated file that is merely older is not
  reported.
- **Structure is not checked against the scaffold.** Deleted placeholders,
  renamed files and extra layers are accepted, as long as the invariants
  above hold. Barrel contents and layer imports stay the architecture
  checker's job.
- `Next:` comes from the first ✗:
  - the call or spread to add, with the file;
  - `./scripts/fstr.sh <key> "…" "…"`;
  - `./scripts/fcodegen.sh --models`.
- **Acceptance (blocking for this step):** all ✓ or `–`, no ✗ and no `!` on:
  - Home (custom register arguments, route `/`);
  - Counter;
  - a fresh `fgen` feature in each mode (default, `--with-service
    --with-dto`, `--screen-only`);
  - a refactored fixture: register call with extra named arguments over
    several lines, custom route path, l10n through a field, placeholder data
    source deleted, files renamed;
  - the template app after `remove_counter.sh`.
- **Tests** (`tools/fdart_tests/` in `--full`, and the shell side fast with a
  fake `dart`):
  - each ✗ row: remove the register call, remove the spread, delete a
    `.freezed.dart`, use a key that is not in the ARB;
  - each `!` row: register called from elsewhere, smoke test without the
    feature, a field added to a Freezed model without regenerating;
  - the acceptance set above;
  - the usage error; an unknown feature; all-features mode aggregates.

**Done when:** the acceptance set and the tests pass.

**Who:** `sonnet`, `high`. Review: `opus`, `high`, on false positives
against the acceptance set.

---

## Step 9 — `fgen --batch`: several features, the costly steps once

The reviewer's caveat holds: a batch makes it cheap to scaffold a whole empty
app. The `flutter-architecture` skill says: batch only the features this task
implements.

```yaml
# ./scripts/fgen.sh --batch features.yaml
features:
  - name: onboarding
    screen_only: true
  - name: authentication
    service: true
    dto: true
  - name: settings
```

- Allowed keys: `name`, `screen_only`, `service`, `dto`. An unknown key,
  `screen_only` combined with `service` or `dto`, or an empty list are errors.
  The file is parsed by a small Python helper run with `uv run --no-project
  --with 'pyyaml>=6'`.
- **One pipeline:** a single invocation is a batch of one. There is no second
  code path, and the existing single-feature tests guard the batch path too.
- **Phases:**
  1. **Validate everything before writing anything:**
     - names;
     - duplicates within the batch, after normalization;
     - existing features;
     - route-constant collisions, with the app and within the batch;
     - ARB key collisions;
     - one analyzer name probe holding every name (today one probe per run,
       `fgen.sh:263-321`).

     All errors are listed. Nothing is written.
  2. **Stage everything:**
     - render every feature into the stage;
     - apply **all** wiring to staged copies of the four wiring files
       (`fwire.py apply` gains a target-directory mode);
     - record the content hash of each real wiring file.

     A wiring failure here (a missing marker, a conflict between two
     entries) stops the run with nothing published.
  3. **Publish under control:**
     - compare the wiring files' hashes again. If one changed during the run
       (a concurrent edit), publish nothing and say which file changed;
     - then move each feature directory into place;
     - then replace each wiring file (`os.replace`, one file at a time).

     When an I/O error interrupts publication, the report states, per
     feature, exactly what is in place:

     ```
     ✓ onboarding      published, wired
     ✓ authentication  published, wired
     ✗ settings        published, NOT wired (app_router.dart: replace failed: <error>)
     ○ profile         not published
     Next: ./scripts/fgen.sh settings --check  (prints the lines to add)
     ```

     Features that were not published can be generated again later. Nothing
     is rolled back automatically, because a rollback could itself fail
     halfway.
  4. **One `fstr.sh` call** with every triple, so a single `gen-l10n` runs.
     If it fails, fstr restores the ARB files. The features stay published
     and wired, the report says that their keys are missing, and it prints
     the exact fstr command to run again.
  5. **One `fcodegen.sh --models`, only if a feature in the batch has a
     model or a DTO.** A batch of screen-only features skips build_runner.
     This also applies to a single `fgen --screen-only`, which runs
     build_runner unconditionally today (`fgen.sh:574`).
  6. **One `dart format`, one `dart analyze`** over every new directory and
     wired file.
- **Output:** one line per feature, then `FGEN ok features=3 files=24
  duration=21.4s`. On any failure after step 3, the output ends with
  `Next: ./scripts/fgen.sh --check`.
- **Tests:**
  - fast, with the stubbed tools:
    - an invalid entry writes nothing and lists every error;
    - duplicates after normalization;
    - a collision with an existing feature;
    - an unknown key; incompatible flags;
    - **a wiring failure in the middle of the batch** (a missing marker for
      entry 3): nothing published;
    - **a concurrent edit** of `app_router.dart` between staging and
      publication: nothing published, the file is named;
    - **an interrupted publication** (a simulated `os.replace` failure on the
      second wiring file): the per-feature report matches what is on disk;
    - **a `gen-l10n` failure after publication**: features wired, ARB files
      restored, fstr command printed;
    - **a batch of only screen-only features**: build_runner is not run;
    - with three entries, `gen-l10n` and build_runner each run once.
  - `--full`: a batch of three (default, screen-only, service+dto); the
    analyzer is clean, `ftest.sh` passes on the three test directories, and
    `fgen.sh --check` is all ✓.
  - Every existing single-feature fgen test passes unchanged.

**Done when:** those tests pass and `--full` is green.

**Who:** `sonnet`, `high`. It refactors about 600 lines of Bash with careful
failure behaviour. Review: `opus`, `high`.

---

## Step 10 — `fdead` on two reachability graphs

Today a file counts as referenced when its **basename** appears in any import
(`fdead.sh:7-20`), so two features with a `repository_impl.dart` hide each
other.

- **`fdeps.py imports`:** a new command built on the existing
  `resolve_import` (`fdeps.py:67`), which `fmap` and `ftest --changed`
  already use. It gives the file-level graph:
  - `package:<self>/x` becomes `lib/x`; a relative URI is normalized; other
    packages are ignored.
  - Every branch of a conditional import counts. Check whether
    `resolve_import`'s callers see conditional branches today, and extend it
    if they do not.
  - `export` and `part` directives are followed as well as imports.
- **Two graphs:**
  - **Production:** reachable from `lib/main*.dart`, `bin/` and `tool/`.
  - **Tests:** reachable from `test/**/*_test.dart` and
    `integration_test/**`.
- **Report:**
  1. **Dead:** `lib/` files that neither graph reaches. Clusters that import
     each other are grouped, which today's scan cannot see.
  2. **Test-only:** `lib/` files reachable from the tests but not from
     production, **including through intermediate files**, with the shortest
     test path as evidence (`test/a_test.dart → lib/x.dart → lib/y.dart`).
  3. The current exclusions (generated files, feature barrels) still apply.
     Keep `test_unimported_feature_barrel_is_not_reported`.
- It stays strictly advisory: no deletion flag. The caveats are updated: the
  basename caveat goes away; the conditional-import and custom-entry-point
  caveats stay.
- **Tests:**
  - same basename in two features, one of them an orphan, is reported;
  - `package:` self imports resolve;
  - the branches of a conditional import stay reachable;
  - a test-only file reached through an intermediate `lib/` file;
  - a dead cluster where A and B import each other;
  - the existing fdead tests (`:963-1027`), with the caveat text updated.

**Done when:** those tests pass.

**Who:** `sonnet`, `medium`.

---

## Step 11 — Final measurement, docs and gate

- **Measure:** run step 0's task set again with `run.py`, at the same
  settings, on the commit that closes step 10. Write the before/after table
  into the status.
  - A task where tokens or failures got worse gets two more runs on both
    sides. If that confirms it, open a follow-up to fix or revert the cause.
  - Expected effects, recorded beforehand so the numbers can disprove them:
    - `06_update_source_text`: fewer ARB file reads and fewer tokens;
    - `07_three_features`: fewer `gen-l10n` / build_runner runs and less wall
      time.
- **`AGENTS.md`:**
  - new rows for `fcodegen` and `flayout`;
  - updated rows for `fstr` (`--update`, `--rename`), `farb` (`diff`), `fl10n`
    (paths, `--changed`), `fmap` (`--api`) and `fgen` (`--check`, `--batch`);
  - line 39 becomes: "The gate never runs code generation. When needed, run
    `./scripts/fcodegen.sh` (`--l10n`, `--models`)."
- **`template-README.md`** and the generated **`README.md`**: CLI Tools.
- **`docs/maintaining.md`:**
  - "Script output";
  - the `scripts/internal/` rule (shared tool code, extracted at its second
    use);
  - the shipped tooling list.
- **Skills:**
  - `flutter-architecture`: `fcodegen`, `fgen --check` after a refactor that
    touches wiring, the batch caveat;
  - `flutter-testing`: when to write a layout test, the fake RTL limits,
    `flayout`;
  - `app-localization`: `farb diff --lang xx --json` together with
    `farb check --lang xx`, and `fstr --update`;
  - `flutterforge-upgrade`: `fcodegen` instead of the three commands
    (`:96`), and the new shipped files (`internal/`, `fdart.dart`,
    `flayout.*`, `fcodegen.sh`, `fout.sh`).

  Then run `./scripts/sync_skills.sh`. The snippet-drift check (`b8e726f`)
  stays green.
- Run `./scripts/verify_template.sh --full`.

**Done when:** `--full` is green, `sync_skills.sh --check` is clean, and the
status lists each step's commit and the before/after table.

---

## After this wave

**Pause adding tools.** Build a few complete apps with FlutterForge first.
The next decisions should come from what those apps show to be costly:

- an agent repeating the same sequence of commands;
- an agent rereading the same files;
- the same mistake appearing in several apps.

Not from hypotheses.

## Not in scope

| Not built | Why |
| --- | --- |
| `faudit` with a global quality score | It invites optimizing an artificial metric. |
| Automatic `frefactor` | Too many business and architecture decisions. |
| `fremove <feature>` | Deletion is dangerous once features depend on each other. |
| `fupdate` for every dependency | Migrations need judgement. |
| `ftestgen` | It would bring back the mechanical tests the follow-ups remove. |
| `fcontext` concatenating "useful" files | It can cost more tokens than it saves. |
| `fcommit` | Git and `fguard` already cover it. |
| A single CLI rewritten in Dart | The migration cost is not justified. |
| A second architecture audit tool | `architecture_checker.dart` is the reference. |
| A wide reorganisation of `scripts/` | Shared code is extracted at its second use, no earlier. |

Also out of scope:

- `fstr --delete`;
- `farb diff --strict`;
- detecting changed files in `fcodegen`;
- `--json` on every tool;
- renumbering the exit codes of existing tools;
- the `fmap --api` extras listed under step 7 until usage asks for them.
