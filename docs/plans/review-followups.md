# Plan: follow-ups from the 2026-12-13 external review

Status: 2026-12-13, revision 2. Phases 1–7, 8.2 and 8.3 done on branch
`review-followups` (one commit per phase). Open: 8.1 (baseline and comparison
benchmark runs, real paid agent sessions: `tools/agent_bench/run.py --rev 353b602`
for the baseline, then at the branch tip). Source: an external review of
revision `144869e` (the report is kept outside the repo, in
`~/.codex/visualizations/2026/12/13/…/revue-flutterforge.md`), then the same
reviewer's critique of revision 1 of this plan. Each finding and each objection
was re-checked against the code before going in here. File and line references
are to `144869e`.

Changes since revision 1: the factory runtime test is kept and extended; the
Home and Counter test steps are corrected (the earlier version was wrong about
both); the Counter write queue handles reset and exceptions; the test count is
no longer a success criterion; new files are added to `create_project.dart`'s
allowlist; `ftest --changed` falls back to the full suite when in doubt; the
benchmark is reduced to an MVP that runs before the test changes; the phases run
in sequence.

## Why

The review keeps the architecture. Its findings fall into three groups:

1. **Gates that let failures through.** `fclean --apply` can delete a worktree
   with untracked work. A filtered `ftest` run can mark the architecture gate as
   green. A singleton Cubit passes every test. The locale test fails for any
   third language. CI can skip the ARB gate. A test file with an async `main`
   fails only in full runs.
2. **Tests that cost more than they catch.** The generated flow test misses a
   Cubit that no longer emits `loading`. The Home and Counter examples (which
   agents copy) repeat what the flow test and the core tests already cover.
3. **Context agents pay for.** `fgen.sh` and the skills disagree about which
   tests to write. A static page gets the full data scaffold. `fmap` cannot
   zoom in on one feature. Nothing selects tests from a diff. Nothing measures
   what a task costs.

Principles:

- **A test is worth what it catches.** Every new test must fail on the current
  code, or on a planted regression, before the fix lands. Every removed test
  must name, in its commit message, either the remaining test that catches the
  same regression or why the behaviour has no value for the project. The test
  count is recorded, but it is not a target.
- **When a tool is unsure, it does the safe thing.** `fclean` keeps,
  `ftest --changed` runs everything, and a stamp is not written.
- **Every new tool must save more work than it costs to maintain.** The
  benchmark (phase 3) is how we check that. Phases 6–8 depend on its numbers.

One contradiction turned up while re-checking:
`.agents/skills/flutter-testing/SKILL.md:19` says the DI smoke test checks that
"cubit factories return fresh instances" for every `fgen` feature, but
`fwire.py` only adds a repository line. Step 2.1 closes the gap, and step 5.1
fixes the text.

## Order and file ownership

| # | Phase | Priority |
| --- | --- | --- |
| 1 | Tool safety: fclean, architecture stamp, async `main` | Immediate |
| 2 | Skeleton correctness: Cubit lifetime, locales, uv in CI, Counter writes, release logs | High |
| 3 | Benchmark MVP and baseline, at the commit after phase 2 | High |
| 4 | Leaner, sharper tests | High |
| 5 | Instructions aligned | High |
| 6 | `fgen --screen-only` and `fmap <feature>` | Medium |
| 7 | `ftest --changed` | Medium, if phase 3 data or usage justify it |
| 8 | Compare to the baseline, then small extras | Low |

The phases run **in sequence**. Several of them touch the same files:
`tools/test_template.py`, the `flutter-architecture` and `flutter-testing`
skills, `AGENTS.md`, `create_project.dart`. At most one agent at a time writes
to a shared file, and it lands before the next one starts. Within a phase the
main session owns the shared files, and delegated agents get only the files
their step names.

Gates: run the targeted tests and the fast `verify_template.sh` while working.
Run `--full` (≈ 9 min, in the background) at the integration points: the end of
phase 2, of phase 4, of phase 6, and once at the very end. Commit once per step,
or once per phase for the small phases.

---

## Phase 1 — Tool safety

### 1.1 `fclean` never removes a worktree with untracked or new work

Confirmed: `scripts/fclean.py:271` runs `git status --porcelain`, which
follows `status.showUntrackedFiles`. With that set to `no`, a new
`lib/draft.dart` is invisible, the worktree is planned as clean, and `apply()`
(`:471-472`) unlocks it and runs `git worktree remove --force`.

Changes in `scripts/fclean.py`:

- **Explicit status.** Extract `worktree_changes(path) -> list[str] | None`
  (`None` means git failed). It runs
  `git --no-optional-locks status --porcelain --untracked-files=all --ignore-submodules=none`.
  The flag overrides the config. Ignored files (`build/`, `.dart_tool/`) still
  don't count. `plan_worktrees` uses it.
- **Snapshot in the plan.** The worktree `Item` records the `HEAD` and branch
  seen at planning time (`wt.head`, `wt.branch`). DerivedData items planned
  because their worktree goes (`plan_derived_data` with `gone`) record which
  worktree they belong to (a new `Item.owner: Path | None`).
- **Re-check right before removal**, in `apply()`. Read the status again, plus
  `git -C <path> rev-parse HEAD` and `git -C <path> symbolic-ref -q HEAD`. If
  any change appeared, if HEAD or the branch moved, or if any of these git calls
  fails, **keep** the worktree and print `kept <path>: <reason>`. Then:
  - also keep its branch: drop the matching `branch` item, because
    `git branch -d` succeeds on a merged branch;
  - also keep the DerivedData items whose `owner` is that worktree.
  Process worktree items before branch and DerivedData items, so these
  decisions are known in time.
- **No `--force`.** Git then refuses a tree with modifications or untracked
  files, which is a second safety net. Keep the `unlock` before it: our
  worktrees are only locked by the agent tooling. A removal git refuses is
  reported, and that worktree's branch and DerivedData are kept the same way.

Tests in `tools/test_fclean.py`, using the git fixture at `:153`:

- `test_untracked_files_hidden_by_config_keep_the_worktree`: set
  `git config status.showUntrackedFiles no`, add an untracked `lib/draft.dart`,
  and check that the plan keeps the worktree with "1 uncommitted change(s)".
- `test_change_between_plan_and_apply_keeps_worktree_branch_and_derived_data`:
  build the plan (with a fake DerivedData folder owned by that worktree), write
  a file into the worktree, then call `apply`. The worktree, its branch and the
  DerivedData folder must all still exist.
- `test_commit_between_plan_and_apply_keeps_the_worktree`: after the plan, commit
  in the worktree. HEAD moved, so the worktree is kept.
- The existing `test_clean_idle_worktree_is_removed_and_merged_branch_deleted`
  must still pass without `--force`. Give the fixture worktree an ignored
  `build/` directory if it has none.

Done when: the new tests fail on `144869e` and pass after the change, and the
fast `verify_template.sh` is green.

### 1.2 A filtered run never stamps the architecture gate

Confirmed: `./scripts/ftest.sh --name 'x'` has no path, so it takes the heavy
lane and passes `--name` to `flutter test`. The architecture test is a target
but gets filtered out, `flutter test` exits 0, and `:377-379` writes the stamp.
The next `fverify` then skips the gate.

Changes in `scripts/ftest.sh`:

- In the argument loop (`:76-92`), add `STAMPABLE=true`. Any option other than
  the ones the script knows to be harmless (`-r/--reporter*`,
  `-j/--concurrency*`) sets `STAMPABLE=false`. It is an allowlist, so a new
  `flutter test` filter flag cannot reopen the hole.
- Stamp only when `STATUS -eq 0`, `RUN_ARCH = true` and `STAMPABLE = true`.
- **Invalidate old stamps.** Prefix the stamp content with a format version
  (`v2 <cksum>`). A stamp written by the old script never matches, so the first
  full run after the upgrade runs the gate. That covers stamps the bug may have
  written wrongly.
- In the header comment (`:29-32`), say that only an unfiltered full run
  records the stamp.

Tests in `tools/test_template.py`, next to `:2144`, reusing its shim fixture:

- `test_filtered_full_run_never_stamps_the_architecture_gate`: after
  `ftest.sh --name x`, there is no stamp, and the next plain run passes
  `test/architecture_test.dart` to the shim.
- `test_old_format_stamp_forces_the_architecture_gate`: write a bare
  `<cksum>` stamp matching the current tree, and check that the plain run still
  runs the gate.

Done when: both tests fail on `144869e` and pass after the change. Until it
lands, the workaround is `FORGE_ARCH_ALWAYS=1 ./scripts/fverify.sh`.

### 1.3 Async `main` files get their own isolate

Confirmed: the shard calls each file's `main()` inside a `group` without
awaiting it (`:328-336`). A `main` that awaits before declaring tests fails with
"Can't call test() once tests have begun running", but passes when run alone. A
`group` cannot await, so the fix is in how files are classified.

- In the STANDALONE classification (`:256-266`), add a `returns_future_main`
  check that works on the file **with its newlines joined**
  (`tr '\n' ' ' < "$file"`), so signatures split over several lines are caught.
  It matches either a `main` whose declared return type is a `Future`
  (`Future[[:space:]]*(<[^>]*>)?[[:space:]]+main[[:space:]]*\(`, with or without
  `async`, e.g. `Future<void> main() => setUp().then(...)`) or a `main` marked
  `async` (`main[[:space:]]*\([[:space:]]*\)[[:space:]]*async`). A false
  positive only costs one extra isolate.
- Add "files whose `main` returns a Future" to the header list (`:22-27`).
- `.agents/skills/flutter-testing/SKILL.md:91-95`: a file that passes alone but
  fails in a full run has either leaked global state or (with an older ftest)
  an async `main`. Prefer a synchronous `main` with `setUpAll` for async setup;
  ftest isolates async mains by itself. The text lands in 5.1, together with the
  other skill edits.

Test in `tools/test_template.py`: a fixture app with one ordinary file and three
Future-returning files: a single-line `async` one, one whose `Future<void>` and
`main() async {` are on separate lines, and an `=>` one without `async`. None of
the three may appear in a generated `shard_*_test.dart`, and each must be passed
to the shim on its own.

Done when: that test is green.

**Who (phase 1):** the main session. These are three small script edits, and
the regression tests define the behaviour.

---

## Phase 2 — Skeleton correctness

### 2.1 Cubit lifetime: a static rule and a runtime check

Confirmed: replacing `registerFactory<InvoiceCubit>` with
`registerLazySingleton` leaves every test green. Each flow test uses its own
`GetIt`, and fwire only adds a repository line. The reviewer also showed that
static analysis alone is not enough: `registerFactory(() => shared)` returns
the same, already closed, instance. So we do both.

**Static rule `cubit-lifetime`** in `test/support/architecture_checker.dart`, in
the visitor that already handles `registration-outside-di` (`:1165`):

- On any invocation of a method whose name starts with `register` and whose
  target is a `GetIt`, take the registered type: the explicit type argument,
  otherwise the static type of the instance or the factory's return type. If it
  is a `BlocBase` subtype, the method must be in the allowlist
  `registerFactory`, `registerFactoryParam`, `registerFactoryAsync`,
  `registerFactoryParamAsync`. Anything else is a violation, including
  `registerLazySingleton(Async)`, `registerSingleton*`, `registerCachedFactory*`
  and `registerSingletonIfAbsent`. An allowlist again, so a new get_it method
  cannot slip through.
- Reuse the BlocBase detection of `stored-cubit` (`:1301-1354`), which already
  handles typedefs and subtypes.
- **Exemption: `lib/app_state/`** (`appStatePrefix`, `:107`). App-wide state is
  the place for Cubits whose lifetime is global by design (the skill, `:60`).
  The violation message says so: "Route Cubits are closed with their route:
  register them with registerFactory so each route gets a fresh instance. A
  Cubit that must live for the whole app belongs in lib/app_state/."
- Negative fixtures in `tools/checker_tests/architecture_checker_test.dart`: a
  lazy singleton Cubit, a singleton Bloc instance without a type argument, a
  `registerCachedFactory` Cubit, and a Cubit behind a typedef. Positive
  fixtures: `registerFactory`, `registerFactoryParam`, a lazy singleton of a
  non-Bloc type, and a lazy singleton Cubit declared under `lib/app_state/`.
- Add the rule to `flutter-architecture/reference.md` → Executable Rules (text
  in 5.1).

**Runtime check, kept and generated:**

- In `test/core/di/service_locator_test.dart`, turn the existing test
  (`:32-49`) into a private helper and one line per route Cubit:

  ```dart
  /// Resolves T twice: a route Cubit must be a fresh instance each time
  /// (a shared one would come back already closed after its route popped).
  void expectFreshInstances<T extends BlocBase<Object?>>() {
    final T first = getIt<T>();
    final T second = getIt<T>();
    addTearDown(first.close);
    addTearDown(second.close);
    expect(identical(first, second), isFalse, reason: '$T');
  }
  …
  expectFreshInstances<CounterCubit>();
  expectFreshInstances<HomeCubit>();
  // fgen:route-cubits
  ```

- `fwire.py`: a new plan step for the marker `// fgen:route-cubits`, with the
  Cubit's import and the line `expectFreshInstances<{Pascal}Cubit>();`.
  This marker is **optional**, so apps generated before it still work: `check`
  doesn't require it, and `apply` without the marker prints the manual line as
  a note without making fgen fail. `--screen-only` features (6.1) have no Cubit
  and skip it.
- fwire unit test: apply adds the line and the import; a missing marker gives a
  note and exit 0.

**Planted regressions in the `--full` smoke** (near `:3706`): in a generated
feature, (a) switch to `registerLazySingleton`, which must make
`test/architecture_test.dart` fail with `cubit-lifetime`; and (b) switch to
`final shared = …; registerFactory(() => shared)`, which must make
`service_locator_test.dart` fail. Restore after each.

Done when: the checker tests with the new fixtures, the fwire tests and both
planted regressions are green.
**Who:** `sonnet`, `medium`, for the checker rule and its fixtures. Its brief is
this section plus the lean-output rules, and it reads
`.agents/skills/flutter-architecture/SKILL.md` first. The main session does the
runtime helper, fwire and the smoke checks, and reviews the rule.

### 2.2 The locale test works for every language and region

Confirmed: `test/core/l10n/app_localization_delegates_test.dart:31-35` expects
`'Cancel'` for every non-French locale and compares `app.localeName` to the
language code only.

- Capture `Localizations.localeOf(context)`, `MaterialLocalizations.of(context)`
  and `AppLocalizations.of(context)` in the `Builder`. Then three separate
  guarantees:
  - `expect(Localizations.localeOf(context), locale)`: the app resolved the
    requested locale, script and region included.
  - `expect(app.localeName, Intl.canonicalizedLocale(locale.toString()))`: the
    app's own resources are the ones for that locale. Check this against
    gen-l10n's `localeName` format for `fr_CA` when writing it.
  - `expect(material.cancelButtonLabel, (await GlobalMaterialLocalizations.delegate.load(locale)).cancelButtonLabel)`:
    material_ui's table for that locale, so a fallback to English fails with no
    hard-coded text.
- Keep the doc comment about the generated delegates.
- Template coverage in the `--full` smoke: use a **separate copy** of the
  generated app (or remove the files and regenerate afterwards, in a `finally`).
  Add `lib/core/l10n/app_localizations_es.arb` (a minimal copy) and
  `app_localizations_fr_CA.arb` (one overridden key), following the template's
  prefix and `farb`'s. Run `flutter gen-l10n`, then
  `./scripts/ftest.sh test/core/l10n/`. The fixtures must not leak into later
  checks on the same app.

Done when: that `--full` step passes. (The old test fails for `es` by
construction: it expects "Cancel".)
**Who:** the main session.

### 2.3 CI really runs the ARB gate

Confirmed: `templates/github/workflows/flutter-ci.yml` never installs `uv`, and
`scripts/fverify.sh:183-184` then skips the ARB gate with a notice.

- `flutter-ci.yml`: add `uses: astral-sh/setup-uv@<current major>` before
  "Verify". Look up the current major when writing it.
- `fverify.sh`: when `CI=true` and `uv` is missing, the ARB gate fails
  (`ARB_OK=false`, with a message) instead of skipping. Locally, it still skips
  with a notice.
- Tests: extend `test_generated_app_has_standalone_ci_workflow` (`:1716`) to
  assert the setup-uv step comes before verify. Add a test where fverify runs
  with `CI=true` and a `PATH` without uv, and must fail with the ARB message.

**Who:** the main session.

### 2.4 Counter writes apply in gesture order

Confirmed: `counter_cubit.dart:29-56` applies each write when its settings read
returns. Clamping makes `+` and `−` non-commutative: at 0 with a minimum of 0,
if the second read returns first, the result is 1 instead of 0.

**Decision: an ordered write queue** (a general pattern for agents to copy),
built so that a stuck read, a reset or an exception cannot break it:

```dart
Future<void> _tail = Future<void>.value();

Future<void> _step(int Function(CounterSettings) apply) {
  final int generation = _generation;
  final Future<void> run = _tail.then((_) => _run(apply, generation));
  _tail = run;
  return run;
}

Future<void> _run(int Function(CounterSettings) apply, int generation) async {
  if (isClosed || generation != _generation) return;   // stale before the read
  try {
    final result = await _counterService.getSettings();
    if (isClosed || generation != _generation) return; // stale after the read
    result.fold(/* fallback / apply, as today */);
  } catch (error, stackTrace) {
    AppLogger.error('Counter operation failed', tag: 'CounterCubit',
        error: error, stackTrace: stackTrace);         // the queue goes on
  }
}

void reset() {
  _generation++;
  _tail = Future<void>.value(); // new operations never wait behind stale ones
  emit(const CounterState());
}
```

- The generation is checked **before** the settings read (a queued operation
  dropped by a reset doesn't read at all) and **after** it.
- `reset()` **replaces the tail**, so an old read that never completes can only
  hold up operations from before the reset, which get dropped anyway.
- `_run` catches everything, so one failure doesn't block the operations after
  it.
- Class doc: "Increments and decrements apply in the order the user made them
  (clamping makes them non-commutative). reset() drops the ones still queued,
  and new operations never wait behind them."

Tests in `counter_cubit_test.dart`, `async lifecycle` group:

- **Keep** "two overlapping increments are both applied": it protects a
  different behaviour (no lost write).
- **New:** "+ then − at the lower bound apply in gesture order even when
  responses arrive reversed". Use `minValue: 0` and hold two reads; complete the
  second first, then the first. Expect `[CounterState(count: 1),
  CounterState(count: 0)]`. It must fail on `144869e`, which ends at 1.
- **New:** "reset then increment works while an older read is still pending".
  Hold the first read and never complete it; call `increment()`, `reset()`,
  then `increment()` again with an immediate read. Expect the count to be 1, and
  the old read completing late changes nothing.
- **New:** "an unexpected exception does not block the next operation". The
  first read throws (a fake that throws once, not a `Left`); the next increment
  still applies.
- Keep "reset invalidates an earlier pending operation" and "a pending
  operation after close does not emit or throw". Re-check both against the
  queue.
- `flutter-architecture` reference, async lifecycle section, one line (text in
  5.1): "writes that don't commute → serialize them in gesture order; a reset
  starts a new queue (`CounterCubit`)".

Done when: `./scripts/ftest.sh test/features/counter/` is green, each new test
fails against the old Cubit, and so does the "reset then increment" test
against a queue whose `reset()` keeps the tail.
**Who:** the main session.

### 2.5 No raw exception text in release logs

From the code: `exception_mapper.dart:24-29` passes the raw error and stack to
`AppLogger.error`. In release `minimumLevel` is `warning` (`logger.dart:33`), so
`error.toString()` and the full stack (`:184-198`) reach the device log.

- `AppLogger`: add `static bool redactErrors = kReleaseMode;`. When it is true,
  the error block prints only `error.runtimeType` and drops the stack. Doc
  comment: provider exceptions can carry user content, so release logs get a
  category, not the payload. A crash reporter added later gets the raw error
  through its own SDK.
- `test/core/utils/logger_test.dart`: capture output by overriding
  `debugPrint`, with `enabled` and `redactErrors` set and restored in
  `tearDown`. `FormatException('secret@mail')` must print `FormatException` and
  neither `secret@mail` nor a stack line.

**Who:** the main session.

**End of phase 2:** run `--full`.

---

## Phase 3 — Benchmark MVP and baseline

This phase moved ahead of the test changes because the baseline has to exist
before the optimizations it measures. The benchmark is also kept small, so it
doesn't become a project of its own.

Location: `tools/agent_bench/`. It is template-only (not shipped to apps), never
runs in `verify_template.sh`, and only runs when asked.

- **Five tasks**, each a markdown spec plus an **independent acceptance script**
  (`accept.sh`, run after the agent finishes; pass or fail):
  1. A static help screen reachable from Home: the route can be reached from the
     app, and the ARB keys exist in both languages.
  2. An invoice list from an API (fake data source): the list renders, the flow
     test covers loading, error and retry, and `fverify` is green.
  3. A business rule change: the Counter step doubles past a milestone. The
     acceptance script ships its own hidden test of the rule.
  4. Add Spanish: `farb.sh check` passes and `es` resolves.
  5. Fix an async regression planted by the runner (Home's Cubit loses
     `LatestRequestWins`). The spec only describes the symptom, and the hidden
     test reproduces the stale response.
- **A runner, `tools/agent_bench/run.py`** (`uv run`):
  - `--rev <git-rev>`: builds the template at that revision with
    `git worktree add --detach` into a scratch folder (on
    `/Volumes/ExternalDiskYo` when it is mounted), generates the app from that
    checkout's `create_project.dart`, then removes the worktree. This is what
    makes a baseline at an older commit possible.
  - Per task: a fresh app, `git init` and a first commit, then the engine runs
    the spec, then the acceptance script, then a final `fverify.sh`.
  - **Engine interface.** `Engine.run(spec, cwd) -> Usage`, with one
    implementation for now, `ClaudeEngine`:
    `claude -p … --output-format json --model <m> --permission-mode <p>`, with
    effort fixed. Model, effort and permissions are recorded in the result. A
    second engine is added only when needed.
  - **MVP measures:** pass or fail (independent of the agent), input, output and
    cache tokens, wall time, number of turns, and files changed according to
    `git diff --stat` against the first commit.
  - **Output:** one JSON file per run in `tools/agent_bench/results/`
    (`<date>-<rev>-<model>.json`) and a printed markdown table. No comparator: a
    diff of two tables is enough for now.
- **Noise:** one run per task by default, with the same model, effort and
  permissions every time. A difference that would change a decision gets 2 more
  runs per task on both sides before any conclusion.
- **Later, only if the MVP is useful:** files read (from tool events), which
  skills were opened, a comparator, the auto-loaded skill description size.
  Don't trim the 33 shipped skills before there is data.
- **Baseline:** run it at the commit that closes phase 2.

Done when: `run.py --rev <phase-2 commit>` produces a result file for the five
tasks, and the acceptance scripts fail on an untouched app and pass on a
hand-made solution (check this for at least tasks 1 and 5).
**Who:** the main session writes the specs and acceptance scripts (the hard
part). `sonnet`, `medium` writes `run.py` from them. Cost: five real agent
sessions per run, which the runner prints up front.

---

## Phase 4 — Leaner, sharper tests

The Home and Counter examples and the fgen templates are what agents copy, so
their shape matters more than their count. For each step, record the test count
before and after in the commit, as information only.

### 4.1 Generated flow test: one retry scenario with a controlled delay

Confirmed: responses complete at once, and the timeout and retry tests go
through the same error. Removing `onStart` leaves all three tests green.

- Keep `renders the loaded data`.
- Replace the timeout and retry tests with the review's Completer scenario: the
  error is visible and the data is absent; after a tap on retry and a `pump()`,
  the spinner is visible and the error is gone; after completion, the data is
  visible and `calls == 2`.
- Doc comment: this pins the skeleton's choice (a spinner and no stale error
  while reloading). If a screen keeps data visible during a refresh, change the
  test to that contract.
- Planted regression in the `--full` smoke: delete `onStart:` from the generated
  Cubit, which must make the feature's flow test fail. Restore it afterwards.
- `fgen.sh:463-464`: update the comment.

### 4.2 DTO template: map a representative payload, no outbound JSON

`dto_test.dart.tpl`: one test, `Dto.fromJson(json).toDomain()` equals the
expected domain object. Comment: add a `toJson` test when the app sends this
DTO.

### 4.3 Home examples (corrected)

The facts, checked: `home_repository_impl.dart:22` catches everything into
`mapExceptionToFailure`; it knows no specific exception. In
`home_repository_test.dart`, the "malformed date" (`:61`) and "malformed JSON"
(`:76`) tests have the **mock throw** a `FormatException` and a `TypeError`, so
the DTO conversion never runs. The real malformed-conversion test is
`home_flow_test.dart:104` (a real `HomeDataDto` with a bad date, through the real
repository).

- `home_repository_test.dart`: keep **one** test, a real `HomeDataDto` mapped to
  the full `HomeData` with the date compared. It merges `:31` and `:103`.
  Remove `:48` (unknown exception), `:61` and `:76` (mock throws), and `:90`
  (timeout):
  - the classification is pinned by `test/core/errors/exception_mapper_test.dart`;
  - the fact that the repository really catches conversion errors is pinned by
    `home_flow_test.dart:104`.
  Each commit-message line names those two tests.
- `home_cubit_test.dart`: remove the `blocTest`s that only replay
  `loading → loaded` and `loading → error`, which the flow test observes. Keep
  the preservation of failure diagnostics, if it is a contract, and the reload
  from an already-loaded state.
- `home_flow_test.dart:123-127` and `test/app_test.dart:46`: replace the
  literals (`'An error occurred'`, `'Retry'`, `'Home'`) with
  `lookupAppLocalizations(const Locale('en'))` keys.
- `home_screen_test.dart`: unchanged. It is the reference for the fake Cubit
  with `pushState()`.

### 4.4 Counter repository (corrected)

The facts, checked: `CounterLocalDataSource` is **in memory** (a
`CounterSettingsDto` field, with no SharedPreferences and no JSON). No
dependency gets added for tests. `counter_repository_impl.dart` catches in both
`getSettings` (`:21`) and `saveSettings` (`:34`).

`counter_repository_test.dart` goes from 10 tests to three scenarios:

1. Defaults: the real data source with nothing saved reads default
   `CounterSettings`.
2. Round trip: with the real data source, save non-default settings (milestones
   included) and read them back as equal settings. This replaces "converts
   domain to DTO", "maps DTO to domain", "persists milestone settings" and both
   "on success" tests.
3. Save failure: a fake data source whose `saveSettings` throws gives a `Left`
   `Failure`. This is the only proof that `saveSettings` catches; the mapper
   test cannot show it.

Also consider a read-failure test only if the read path differs from save in a
way the flow or Cubit tests don't cover; otherwise leave it out and say so in
the commit. Remove "maps timeouts" and the duplicate "unknown exceptions" (the
mapper's job). If `test/support/fake_counter_data_source.dart` loses its last
user, delete it (`./scripts/fdead.sh`).

Done when (phase 4): `./scripts/ftest.sh test/features/ test/app_test.dart` is
green, `--full` is green, every removed test names its covering test (or why it
had no value) in the commit, and every regression found along the way has a
protection.
**Who:** `sonnet`, `medium`, one agent for 4.3 and 4.4. Its brief is this
section. It reads both skills first, and it reports each removed test with what
covers it. The main session does 4.1 and 4.2 (they need the `--full` harness)
and reviews the removals; that review is the judgment call in this phase.

**End of phase 4:** run `--full`.

---

## Phase 5 — Instructions aligned

### 5.1 Remove the contradictions, and record phases 1–4 in the skills

- `scripts/fgen.sh:22-33` (header): the lean default generates one flow test,
  plus the DTO mapping test with `--with-dto`, and no repository, Cubit, screen
  or service tests (the policy already written at `:438-442`).
- `flutter-architecture/SKILL.md:163-164` (workflow item 6): "Tests: the flow
  test `fgen` wrote; add others only where the flutter-testing matrix says so."
- `flutter-architecture/SKILL.md:178-181`: Cubit lifetimes are now enforced
  (2.1); `lib/app_state/` holds the app-wide ones. Add the rule to
  `reference.md` → Executable Rules.
- `flutter-architecture` reference, async lifecycle: the write-queue line (2.4).
- `flutter-testing/SKILL.md:19` (DI smoke row): "each registration resolves;
  each route Cubit resolves as a fresh instance (`fgen` adds its line); the
  architecture test enforces factory registration". Also: route state that must
  survive go, pop and go again gets a real navigation test.
- `flutter-testing`: the principle "measure a test by the regression it
  catches"; the Completer retry scenario of the flow template as the reference
  pattern; the async `main` nuance (1.3).
- Sweep for the old policy:
  `grep -rn "repository/cubit/screen tests\|repository, cubit and screen tests" README.md template-README.md test/README.md .agents/skills scripts`.
  Fix every hit.
- `./scripts/sync_skills.sh`, then the fast `verify_template.sh` (the
  snippet-drift check from `b8e726f` runs there).

### 5.2 How much structure a screen gets

At the top of the "New feature" workflow in `flutter-architecture/SKILL.md`:

1. A screen that belongs to an existing flow joins that feature: a new route in
   its module and its own screen file.
2. A standalone page with no data (help, legal, about) uses
   `fgen <name> --screen-only` (6.1). Until 6.1 lands, write the route and the
   screen by hand.
3. A feature that reads or writes data uses the default scaffold. Add
   `--with-dto` only when you can name the external schema, and
   `--with-service` only when you can name the rule.

### 5.3 A "done" checklist against generated-looking code

A short closing step before `fverify`:

> Before finishing: each abstraction has a responsibility you can name; names
> use the product's vocabulary (no surviving `getData`, `Item`, `data`);
> comments explain non-obvious decisions, not operations; each test protects a
> behaviour that could regress; scaffold leftovers are deleted; and a real path
> through the app reaches the new screen.

Done when (phase 5): the sweep finds nothing, `sync_skills.sh --check` passes,
and the fast `verify_template.sh` is green.
**Who:** the main session.

---

## Phase 6 — Right-sized generation and orientation

### 6.1 `fgen <name> --screen-only`

Output for `fgen help --screen-only`. There is **no barrel**: the checker
checks barrel contents but doesn't require a barrel, so add one when there is
something to expose.

```
lib/features/help/help_module.dart                       helpRoutes(GetIt _) only, no register function
lib/features/help/presentation/screens/help_screen.dart  StatelessWidget: localized title + body
test/features/help/help_flow_test.dart                   pumps the route: title and body render
ARB: helpTitle, helpBody (through fstr)
wired: app_router.dart, route_constants.dart; NOT service_locator.dart, NOT the DI smoke test
```

- `fgen.sh`: a new flag. Combined with `--with-dto` or `--with-service` it is a
  usage error (exit 64). It skips the domain, data and Cubit render jobs, and
  keeps the up-front checks (name, collisions, ARB keys). New templates:
  `module_screen_only.dart.tpl`, `screen_static.dart.tpl` and
  `flow_test_static.dart.tpl`.
- `fwire.py --screen-only`: drops the `service_locator`, DI smoke and
  route-Cubit steps from `plan()`. `check` then only requires the markers it
  uses.
- **Distribution:** add the three templates to `shippedScriptAssets` in
  `create_project.dart:176-198`. The allowlist test
  (`test_generated_app_ships_exactly_the_allowlist`, `tools/test_template.py:1641`)
  only compares the top-level names in `scripts/`. Extend it so it compares the
  whole tree, `feature_templates/` included, against the allowlist.
- **Run the shipped copy:** `run_fgen` (`tools/test_template.py:157`) runs the
  template's own `scripts/fgen.sh` inside the app, so a template file missing
  from the app would go unnoticed. Add a `run_app_fgen(app, ...)` that runs
  `app/scripts/fgen.sh`, and use it in at least one `--full` test per mode
  (default, `--with-service --with-dto`, `--screen-only`).
- Architecture checker: a positive fixture for a feature with only a module and
  `presentation/`.
- `fmap`: shows such a feature as `screen-only`.
- Tests: the exact generated file list (fast); the usage error; fwire check and
  apply with `--screen-only`. In `--full`, run the shipped `fgen.sh
  help --screen-only`, then analyze and `ftest.sh test/features/help/`; both
  must be green.
- Docs: the AGENTS.md table row, template-README → CLI Tools, and the 5.2
  rule (drop "until 6.1 lands").

**Who:** `sonnet`, `medium`. Its brief is this section and the `fgen.sh`
header, and it reads the architecture skill first. The main session owns
`create_project.dart` and the allowlist test, and integrates.

### 6.2 `fmap <feature>` and template-root detection

```
$ ./scripts/fmap.sh invoices
invoices — /invoices — DI ✓ — router ✓
Uses       auth, payments
Used by    dashboard, history
State      InvoicesCubit
Repository IInvoicesRepository
Tests      test/features/invoices/invoices_flow_test.dart
Run        ./scripts/ftest.sh test/features/invoices/ test/features/dashboard/ test/features/history/
```

- **`scripts/fdeps.py`** (stdlib, run with `uv run --no-project`). It reads
  the feature graph from text, like fmap today: it is for orientation, not
  proof. `fdeps.py graph [--feature f]` gives, per feature:
  - routes, from the module's `GoRoute(path: Routes.x)` resolved through
    `route_constants.dart`;
  - uses and used-by, from imports of `features/<f>/<f>.dart` barrels, and
    also of `<f>_module.dart` for the composition roots;
  - state classes, from `class X extends (Cubit|Bloc)<` under
    `presentation/bloc/`;
  - repository contracts, from `I\w+Repository` declared as
    `abstract class` **or** `abstract interface class` (the template generates
    `abstract class`, `repository_contract.dart.tpl:6`) under
    `domain/repositories/`;
  - tests: `test/features/<f>/**` plus any test file that imports
    `package:<pkg>/features/<f>/`.
- `fmap.sh` with no argument: the overview, unchanged. `fmap.sh <feature>`
  prints the block above. "Run" lists the feature's test directory and its
  direct consumers'. An unknown feature lists the known ones and exits 2.
- **Template root:** with no `pubspec.yaml` and `create_project.dart` present,
  print "FlutterForge template repository: no app here. Gate:
  ./scripts/verify_template.sh. Layout: template-README.md." and exit 0.
- **Distribution:** add `scripts/fdeps.py` to `shippedScriptAssets`, covered by
  the allowlist test.
- Tests in a new `tools/test_fdeps.py`, wired into `verify_template.sh` like the
  other pytest suites. A fixture app with a → b ← c: `fmap b` shows "Used by a,
  c"; both repository forms are found; a test outside `test/features/b/` that
  imports b is listed. Also: an unknown feature exits 2; the template-root
  message; and a snapshot showing the overview is unchanged.

**Who:** `sonnet`, `medium`, after 6.1 has landed (both touch
`create_project.dart` and `fmap.sh`).

**End of phase 6:** run `--full`.

---

## Phase 7 — `ftest --changed`

Do this phase only if the phase-3 runs or real use show agents picking test
paths badly or running the full suite too often while iterating. Otherwise,
record that it was skipped and why.

Rule: **in doubt, run the full suite**, and say which file caused it.

- Changed files: `git diff --name-only <ref>` (default `HEAD`, so staged and
  unstaged) plus `git ls-files --others --exclude-standard`.
  `--changed=<ref>` scopes the run to a branch.
- Mapping (`fdeps.py tests-for`):

  | Changed | Result |
  | --- | --- |
  | `test/**/*_test.dart` (not deleted) | that file |
  | `lib/features/<f>/**` except the barrel and the module | `<f>`'s tests (fdeps: its folder and outside files importing it) + its direct consumers' tests |
  | `lib/features/<f>/<f>.dart` (barrel) | the above **plus transitive consumers** (a changed public surface spreads) |
  | `lib/features/<f>/<f>_module.dart` | `<f>`'s tests + `test/core/di/service_locator_test.dart` + `test/app_test.dart` |
  | a feature folder added, deleted or renamed (paths of a feature that no longer or newly exists) | **full** |
  | `lib/core/**`, `lib/app_state/**`, `lib/app.dart`, `lib/main.dart`, `build.yaml`, `pubspec.*`, ARB files, `l10n.yaml`, `analysis_options.yaml`, `test/flutter_test_config.dart` | **full** |
  | any test file that is not `*_test.dart` (a helper under `test/support/` or anywhere else) | **full** |
  | anything fdeps cannot place under the rules above | **full** |
  | only non-code files (`*.md`, images) | "nothing to test", exit 0 |

- Git edge cases: in a repository with no commits, or when `<ref>` doesn't
  resolve, the default ref runs the full suite with a message; an explicit
  invalid `--changed=<ref>` is a usage error (exit 2).
- Each run with `--changed` on `lib/` also includes
  `test/architecture_test.dart`. The scoped (light) lane never stamps.
- **`fverify.sh --changed` is refused** (exit 2, "fverify always runs the full
  gate; use ftest --changed while iterating"), so a partial run can never pass
  for final verification.
- Output: one line, e.g. `[ftest] --changed: invoices (+ consumers dashboard) → 3 paths`
  or `[ftest] --changed: lib/core/router/app_router.dart → full suite`.
- Docs: the ftest header, the AGENTS.md table row, and flutter-testing's tiered
  testing (iterate with `--changed`, finish with `fverify`).
- Tests (`tools/test_fdeps.py` for the mapping, `tools/test_template.py` for the
  wiring through the shim): one per row of the table, plus no commits, an
  invalid explicit ref, an untracked new file, and `fverify --changed` refused.

**Who:** `sonnet`, `medium` (it extends `fdeps.py`).

---

## Phase 8 — Measure again, then small extras

### 8.1 Compare to the baseline

Run `run.py` at the commit closing phase 6 (and phase 7 if done) with the same
model, effort and permissions as the baseline. Write the before/after table into
this plan's status. Any task where tokens or failures got worse gets two more
runs on both sides. If that confirms it, open a follow-up to fix or revert the
cause.

### 8.2 Compact `create_project.dart` output

On success, print only the app path, its name, the template commit and the two
next commands, and write the full log to
`<app>/.dart_tool/flutterforge/create.log`. On failure, everything goes to
`stderr`. `--verbose` restores today's output. Test: the success output is at
most 15 lines and the log file exists.

### 8.3 fguard warns about partially staged files

In `scripts/fguard.sh check`, intersect `git diff --name-only` and
`git diff --cached --name-only` over `PATHS`. If they overlap, print a
non-blocking warning that the committed content differs from what fverify
checked (CI checks the commit). Tests: an overlap gives the warning and exit 0;
no overlap stays silent.

**Who (8.2, 8.3):** the main session or `zcode` (both are checked by their
tests).

---

## Not in scope

- An architecture redesign: the review recommends against new layers.
- Trimming shipped skills, or extending the benchmark beyond its MVP, without
  data from phase 3.
- `fverify --changed`, ever.
