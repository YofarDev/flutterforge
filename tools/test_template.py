#!/usr/bin/env python3
"""Regression tests for the FlutterForge generator and CLI scripts.

Run from the repository root (or use scripts/verify_template.sh):

    ./scripts/verify_template.sh                 # fast level (FORGE_SKIP_SLOW=1)
    ./scripts/verify_template.sh --full          # + real-Flutter smoke suite
    uv run --no-project tools/test_template.py                          # full suite
    uv run --no-project tools/test_template.py -k Refusals              # refusal tests only
    FORGE_SKIP_SLOW=1 uv run --no-project tools/test_template.py        # skip real-Flutter e2e

Note: `unittest -k` matches case-sensitively against test ids and each flag is
an independent pattern (multiple flags are OR'ed); composite expressions with
`or`/`and` are not supported by the CLI.

Two documented levels live here (see docs/compatibility.md):

* FAST tests use controlled fake `flutter`/`dart` executables — never real
  Flutter. They prove that the generator refuses unsafe destinations, parses
  arguments deterministically, stages and publishes at the right paths, and
  reports subprocess failures; that fgen refuses invalid names and existing
  features; that the shipped scripts honor the Bash 3.2 shell contract; that
  `packages_to_add.json` carries constrained dependency specs; and that
  `remove_counter.sh` is harmless when there is nothing to remove.
* The FULL smoke class really runs `flutter create`, template copying,
  package installation, build_runner and `scripts/fverify.sh`; verifies the
  published app from its FINAL path; exercises every fgen combination;
  applies the documented DI/route wiring for a generated feature and proves
  resolution + rendering through the real router; removes the counter feature
  from a second, otherwise-fresh generated app (twice); runs skill
  synchronization in check-only mode; and records Flutter/Dart versions, the
  template git revision and the resolved generated pubspec.lock into
  $FORGE_ARTIFACTS_DIR when that variable is set.

Every generated app is created in a fresh `tempfile.TemporaryDirectory`
outside this checkout and removed afterwards.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GENERATOR = REPO_ROOT / "create_project.dart"
FGEN = REPO_ROOT / "scripts" / "fgen.sh"

COMMAND_TIMEOUT = int(os.environ.get("FORGE_TIMEOUT", "300"))
SLOW_TIMEOUT = int(os.environ.get("FORGE_SLOW_TIMEOUT", "1800"))

# Every script that runs tests holds the machine-wide queue (scripts/fqueue.sh).
# The harness gets its own, so it never waits on (or blocks) the developer's
# other projects and its runs stay deterministic.
os.environ.setdefault("FORGE_QUEUE_DIR", tempfile.mkdtemp(prefix="forge-queue-"))

REAL_DART = shutil.which("dart")
if REAL_DART is None:
    sys.exit("dart must be on PATH to run the FlutterForge generator tests.")

# --- Fake tool machinery (fast tests) --------------------------------------------
# Fake `flutter`/`dart` log every invocation (one argument per line, '---'
# separates invocations) and can be told to fail. `create` also creates the
# staging directory and a minimal pubspec.yaml so the generator can proceed.

FAKE_FLUTTER = """#!/bin/sh
printf '%s\\n' "$@" >> "$FORGE_FAKE_LOG"
echo '---' >> "$FORGE_FAKE_LOG"
if [ -n "${FORGE_FAKE_FLUTTER_FAIL:-}" ]; then
  echo 'fake-flutter: simulated failure' >&2
  exit 64
fi
if [ "${1:-}" = "create" ]; then
  for a in "$@"; do :; done
  mkdir -p "$a"
  printf 'name: fake_created_project\\ndescription: placeholder\\nenvironment:\\n  sdk: ">=3.0.0 <4.0.0"\\nflutter:\\n' > "$a/pubspec.yaml"
fi
exit 0
"""

FAKE_DART = """#!/bin/sh
printf '%s\\n' "$@" >> "$FORGE_FAKE_LOG"
echo '---' >> "$FORGE_FAKE_LOG"
if [ -n "${FORGE_FAKE_DART_FAIL:-}" ]; then
  echo 'fake-dart: simulated failure' >&2
  exit 70
fi
if [ "${1:-}" = "fix" ] && [ "${2:-}" = "--dry-run" ]; then
  echo "${FORGE_FAKE_FIX_PREVIEW:-3 proposed fixes in 2 files.}"
fi
exit 0
"""


def fake_tool_env(
    directory: Path, *, flutter_fail: bool = False, dart_fail: bool = False
) -> tuple[dict, Path]:
    """Creates fake `flutter`/`dart` shadowing the real ones on PATH."""
    bin_dir = directory / "fakebin"
    bin_dir.mkdir(exist_ok=True)
    flutter = bin_dir / "flutter"
    flutter.write_text(FAKE_FLUTTER)
    flutter.chmod(0o755)
    dart = bin_dir / "dart"
    dart.write_text(FAKE_DART)
    dart.chmod(0o755)
    log = directory / "fake_tools.log"
    log.touch()
    env = dict(os.environ)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env["FORGE_FAKE_LOG"] = str(log)
    env.pop("FORGE_FAKE_FLUTTER_FAIL", None)
    env.pop("FORGE_FAKE_DART_FAIL", None)
    if flutter_fail:
        env["FORGE_FAKE_FLUTTER_FAIL"] = "1"
    if dart_fail:
        env["FORGE_FAKE_DART_FAIL"] = "1"
    return env, log


def read_invocations(log: Path) -> list[list[str]]:
    if not log.exists():
        return []
    invocations: list[list[str]] = []
    current: list[str] = []
    for line in log.read_text().splitlines():
        if line == "---":
            if current:
                invocations.append(current)
                current = []
        else:
            current.append(line)
    if current:
        invocations.append(current)
    return invocations


def run_generator(args: list[str], cwd: Path, env: dict | None = None, timeout: int = COMMAND_TIMEOUT,
                  generator: Path = GENERATOR) -> subprocess.CompletedProcess:
    command = [REAL_DART, str(generator), *args]
    return subprocess.run(
        command,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def run_fgen(name: str, cwd: Path, timeout: int = COMMAND_TIMEOUT, flags: list[str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["bash", str(FGEN), name, *(flags or [])],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def run_app_fgen(app: Path, name: str, flags: list[str] | None = None, timeout: int = COMMAND_TIMEOUT) -> subprocess.CompletedProcess:
    """Run the fgen.sh SHIPPED inside the generated app (not the template's)."""
    return subprocess.run(
        ["bash", str(app / "scripts" / "fgen.sh"), name, *(flags or [])],
        cwd=str(app),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def run_command(command: list[str], cwd: Path, timeout: int = COMMAND_TIMEOUT) -> subprocess.CompletedProcess:
    return subprocess.run(
        command,
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def fmt(result: subprocess.CompletedProcess) -> str:
    out = (result.stdout or "")[-4000:]
    err = (result.stderr or "")[-4000:]
    return f"\n--- exit: {result.returncode} ---\n--- stdout tail ---\n{out}\n--- stderr tail ---\n{err}"


def tree_snapshot(root: Path) -> list[tuple[str, bytes]]:
    """Sorted (relative path, content) snapshot of a tree, symlink-safe.

    Git's own object store is skipped: background maintenance (gc, the
    `maintenance.lock`) may change it at any time without any tool writing to
    the working tree. Worktree state is what these snapshots protect.
    """
    entries: list[tuple[str, bytes]] = []
    for path in sorted(root.rglob("*")):
        if path.relative_to(root).parts[:2] == (".git", "objects"):
            continue
        if path.is_symlink():
            entries.append((str(path.relative_to(root)), os.readlink(path).encode()))
        elif path.is_file():
            entries.append((str(path.relative_to(root)), path.read_bytes()))
        else:
            entries.append((str(path.relative_to(root)), b"<dir>"))
    return entries


def make_fake_app(parent: Path, name: str = "fake_app") -> Path:
    """Minimal app skeleton for fgen refusal tests (never runs Flutter)."""
    app = parent / name
    (app / "lib").mkdir(parents=True)
    (app / "pubspec.yaml").write_text("name: fake_app\ndescription: fake\n")
    return app


# ----------------------------------------------------------------------------------
# Fast: argument parsing, staging paths, publication (fake tools)
# ----------------------------------------------------------------------------------


class TestArgumentParsing(unittest.TestCase):
    """Supported argument orderings produce the intended destination and metadata.

    Success here (with fake tools) proves argument handling, staging paths and
    publication only — real Flutter creation is covered by the e2e class.
    """

    def test_attached_org_before_destination(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_arg_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir)
            result = run_generator(
                ["--org=com.example.custom", "--no-open", "my_app"], cwd=workdir, env=env
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            invocations = read_invocations(log)
            self.assertTrue(invocations, "the generator should invoke the fake tools")
            create = invocations[0]
            self.assertEqual(create[0], "create")
            self.assertIn("--org=com.example.custom", create)
            self.assertIn("--project-name=my_app", create)
            staging = create[-1]
            self.assertTrue(
                staging.startswith(str(workdir) + "/.flutterforge-stage-my_app-"),
                msg=staging,
            )
            for invocation in invocations:
                self.assertNotIn(
                    str(workdir / "my_app"),
                    invocation,
                    "the final destination must not be passed to any tool",
                )
            self.assertTrue((workdir / "my_app").is_dir())

    def test_separate_option_values_after_destination(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_arg_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir)
            result = run_generator(
                [
                    "my_app",
                    "--org",
                    "com.example.custom",
                    "--platforms",
                    "android,ios",
                    "--description",
                    "My custom description",
                    "--no-open",
                ],
                cwd=workdir,
                env=env,
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            create = read_invocations(log)[0]
            self.assertIn("--org=com.example.custom", create)
            self.assertIn("--project-name=my_app", create)
            self.assertIn("--platforms", create)
            self.assertIn("android,ios", create)
            self.assertIn("--description=My custom description", create)

    def test_default_org_used_when_omitted(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_arg_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir)
            result = run_generator(["--no-open", "my_app"], cwd=workdir, env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("--org=fr.yofardev", read_invocations(log)[0])

    def test_explicit_project_name_decouples_package_from_directory(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_arg_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir)
            result = run_generator(
                ["--no-open", "--project-name=custom_name", "weird dir name"],
                cwd=workdir,
                env=env,
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            create = read_invocations(log)[0]
            self.assertIn("--project-name=custom_name", create)
            self.assertNotIn("--project-name=weird dir name", create)
            self.assertTrue((workdir / "weird dir name").is_dir())

    def test_absolute_destination_with_spaces_in_parent(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_arg_") as raw:
            workdir = Path(raw).resolve()
            parent = workdir / "parent dir with spaces"
            parent.mkdir()
            env, log = fake_tool_env(workdir)
            destination = parent / "dest_app"
            result = run_generator(
                ["--no-open", str(destination)], cwd=workdir, env=env
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            create = read_invocations(log)[0]
            staging = create[-1]
            self.assertTrue(
                staging.startswith(str(parent) + "/.flutterforge-stage-dest_app-"),
                msg=staging,
            )
            self.assertIn(" ", staging, "the spaced path must survive as one argument")
            self.assertTrue(destination.is_dir())

    def test_relative_destination_with_spaces_in_parent(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_arg_") as raw:
            workdir = (Path(raw).resolve()) / "spaced parent"
            workdir.mkdir()
            env, log = fake_tool_env(workdir)
            result = run_generator(["--no-open", "my_app"], cwd=workdir, env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            staging = read_invocations(log)[0][-1]
            self.assertTrue(
                staging.startswith(str(workdir) + "/.flutterforge-stage-my_app-"),
                msg=staging,
            )
            self.assertTrue((workdir / "my_app").is_dir())

    def test_multiple_destinations_rejected_before_flutter(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_arg_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir, flutter_fail=True)
            result = run_generator(["first_app", "second_app"], cwd=workdir, env=env)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(read_invocations(log), [])
            self.assertFalse((workdir / "first_app").exists())
            self.assertFalse((workdir / "second_app").exists())

    def test_missing_destination_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_arg_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir, flutter_fail=True)
            result = run_generator(["--no-open"], cwd=workdir, env=env)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(read_invocations(log), [])

    def test_option_value_without_value_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_arg_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir, flutter_fail=True)
            result = run_generator(["--org"], cwd=workdir, env=env)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(read_invocations(log), [])

    def test_help_exits_zero_without_generating(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_arg_") as raw:
            workdir = Path(raw).resolve()
            result = run_generator(["--help"], cwd=workdir)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("Usage", result.stdout)
            self.assertEqual(list(workdir.iterdir()), [])


# ----------------------------------------------------------------------------------
# Fast: destination refusals (fake tools, flutter must not be invoked)
# ----------------------------------------------------------------------------------


class TestDestinationRefusals(unittest.TestCase):
    """Existing targets are refused without changing content."""

    def _run_refusal(self, parent: Path, destination: Path) -> subprocess.CompletedProcess:
        env, log = fake_tool_env(parent, flutter_fail=True)
        result = run_generator(["--no-open", str(destination)], cwd=parent, env=env)
        self.assertEqual(read_invocations(log), [], "flutter must not be invoked")
        return result

    def test_existing_directory_with_sentinel_files_is_refused(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_refuse_") as raw:
            parent = Path(raw).resolve()
            destination = parent / "dest"
            destination.mkdir()
            (destination / "lib").mkdir()
            (destination / "lib" / "user_edit.dart").write_text("// precious user work\n")
            (destination / "sentinel.txt").write_text("user data")
            before = tree_snapshot(destination)
            result = self._run_refusal(parent, destination)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(tree_snapshot(destination), before)
            self.assertIn("already exists", result.stderr)

    def test_empty_directory_is_refused(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_refuse_") as raw:
            parent = Path(raw).resolve()
            destination = parent / "dest"
            destination.mkdir()
            result = self._run_refusal(parent, destination)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(list(destination.iterdir()), [])
            self.assertIn("already exists", result.stderr)

    def test_existing_file_is_refused(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_refuse_") as raw:
            parent = Path(raw).resolve()
            destination = parent / "dest"
            destination.write_text("i am a plain file")
            result = self._run_refusal(parent, destination)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(destination.read_text(), "i am a plain file")

    def test_symlinked_directory_is_refused(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_refuse_") as raw:
            parent = Path(raw).resolve()
            target = parent / "real_dir"
            target.mkdir()
            (target / "keep.txt").write_text("inside")
            destination = parent / "dest"
            destination.symlink_to(target)
            result = self._run_refusal(parent, destination)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertTrue(destination.is_symlink())
            self.assertEqual((target / "keep.txt").read_text(), "inside")

    def test_dangling_symlink_is_refused(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_refuse_") as raw:
            parent = Path(raw).resolve()
            destination = parent / "dest"
            destination.symlink_to(parent / "does_not_exist")
            result = self._run_refusal(parent, destination)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertTrue(destination.is_symlink())
            self.assertFalse((parent / "does_not_exist").exists())

    def test_template_root_itself_is_refused(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_refuse_") as raw:
            parent = Path(raw).resolve()
            env, log = fake_tool_env(parent, flutter_fail=True)
            result = run_generator(["--no-open", str(REPO_ROOT)], cwd=parent, env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(read_invocations(log), [])
            self.assertIn("template root", result.stderr)

    def test_rerunning_project_generation_preserves_edits_and_exits_nonzero(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_refuse_") as raw:
            parent = Path(raw).resolve()
            destination = parent / "dest"
            # Simulate an existing app the user has edited.
            (destination / "lib").mkdir(parents=True)
            (destination / "pubspec.yaml").write_text("name: dest\n")
            (destination / "lib" / "user_edit.dart").write_text("// precious user work\n")
            before = tree_snapshot(destination)
            result = self._run_refusal(parent, destination)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(tree_snapshot(destination), before)
            self.assertIn("never overwrites", result.stderr)


# ----------------------------------------------------------------------------------
# Fast: subprocess failures (fake tools, failure modes)
# ----------------------------------------------------------------------------------


class TestGeneratorEdgeCases(unittest.TestCase):
    """Edge cases of argument parsing, names and failure reporting."""

    def test_trailing_slash_names_the_directory(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_edge_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir)
            result = run_generator(["--no-open", "my_app/"], cwd=workdir, env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("--project-name=my_app", read_invocations(log)[0])
            self.assertTrue((workdir / "my_app").is_dir())

    def test_help_flag_as_an_option_value_is_a_value(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_edge_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir)
            result = run_generator(
                ["--no-open", "--description", "-h", "my_app"], cwd=workdir, env=env
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("--description=-h", read_invocations(log)[0])

    def test_repeated_option_is_rejected_before_any_tool_runs(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_edge_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir)
            result = run_generator(
                ["--no-open", "--org=a.b", "--org=c.d", "my_app"], cwd=workdir, env=env
            )
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("more than once", result.stderr)
            self.assertEqual(read_invocations(log), [])

    def test_dependency_package_name_is_rejected_up_front(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_edge_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir)
            for name in ("go_router", "intl", "flutter_test"):
                with self.subTest(name=name):
                    result = run_generator(["--no-open", name], cwd=workdir, env=env)
                    self.assertNotEqual(result.returncode, 0, msg=fmt(result))
                    self.assertIn("depends on", result.stderr)
                    self.assertFalse((workdir / name).exists())
            self.assertEqual(read_invocations(log), [])

    def test_destination_inside_the_template_is_refused(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_edge_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir)
            inside = REPO_ROOT / "forge_inside_template_probe"
            self.assertFalse(inside.exists())
            result = run_generator(["--no-open", str(inside)], cwd=workdir, env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("inside the template checkout", result.stderr)
            self.assertFalse(inside.exists())

    def test_unexpected_error_takes_the_documented_failure_path(self) -> None:
        """A permission error (not a FailureException) still prints a message
        and exits 1, never a raw unhandled-exception crash (exit 255)."""
        if os.geteuid() == 0:
            self.skipTest("root ignores directory permissions")
        with tempfile.TemporaryDirectory(prefix="forge_edge_") as raw:
            workdir = Path(raw).resolve()
            env, _ = fake_tool_env(workdir)
            parent = workdir / "readonly"
            parent.mkdir()
            parent.chmod(0o555)
            try:
                result = run_generator(["--no-open", str(parent / "my_app")], cwd=workdir, env=env)
            finally:
                parent.chmod(0o755)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("Error: unexpected failure", result.stderr)
            self.assertNotIn("Unhandled exception", result.stderr)


class TestSubprocessFailure(unittest.TestCase):
    """A subprocess failure returns nonzero and never reports setup complete."""

    def _assert_failure_keeps_staging(self, result: subprocess.CompletedProcess, parent: Path) -> None:
        self.assertNotEqual(result.returncode, 0, msg=fmt(result))
        combined = (result.stdout or "") + (result.stderr or "")
        self.assertNotIn("Project setup complete", combined)
        self.assertFalse((parent / "my_app").exists(), "destination must not be published")
        retained = [p for p in parent.iterdir() if p.name.startswith(".flutterforge-stage-")]
        self.assertEqual(len(retained), 1, "failed staging directory should be retained")
        self.assertIn(retained[0].name, combined, "the retained staging path must be reported")

    def test_flutter_create_failure_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fail_") as raw:
            parent = Path(raw).resolve()
            env, log = fake_tool_env(parent, flutter_fail=True)
            result = run_generator(["--no-open", "my_app"], cwd=parent, env=env)
            self._assert_failure_keeps_staging(result, parent)
            self.assertEqual(len(read_invocations(log)), 1)
            # The command's own output went to the log; the failure shows its
            # end on stderr, so nothing needs --verbose to be diagnosed.
            self.assertIn("simulated failure", result.stderr)
            self.assertIn("create.log", result.stderr)

    def test_late_subprocess_failure_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fail_") as raw:
            parent = Path(raw).resolve()
            env, log = fake_tool_env(parent, dart_fail=True)
            result = run_generator(["--no-open", "my_app"], cwd=parent, env=env)
            self._assert_failure_keeps_staging(result, parent)
            self.assertTrue(read_invocations(log), "flutter create should have been attempted")


class TestGeneratorOutput(unittest.TestCase):
    """A success prints a short summary; the full log lands in the app."""

    def test_success_is_short_and_the_log_is_kept(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_out_") as raw:
            workdir = Path(raw).resolve()
            env, _ = fake_tool_env(workdir)
            result = run_generator(["--no-open", "my_app"], cwd=workdir, env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            lines = result.stdout.strip().splitlines()
            self.assertLessEqual(len(lines), 15, msg=result.stdout)
            self.assertIn("Project setup complete", result.stdout)
            self.assertIn("./scripts/fverify.sh --fix", result.stdout)
            self.assertNotIn("▶ flutter create", result.stdout)
            log = workdir / "my_app" / ".dart_tool" / "flutterforge" / "create.log"
            self.assertTrue(log.is_file())
            self.assertIn("▶ flutter create", log.read_text())

    def test_verbose_streams_every_step(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_out_") as raw:
            workdir = Path(raw).resolve()
            env, _ = fake_tool_env(workdir)
            result = run_generator(["--no-open", "--verbose", "my_app"], cwd=workdir, env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("▶ flutter create", result.stdout)
            self.assertIn("Copying 'lib' folder", result.stdout)

    def test_verbose_takes_no_value(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_out_") as raw:
            workdir = Path(raw).resolve()
            env, log = fake_tool_env(workdir)
            result = run_generator(["--verbose=yes", "my_app"], cwd=workdir, env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("does not take a value", result.stderr)
            self.assertFalse(read_invocations(log))


# ----------------------------------------------------------------------------------
# Fast: fgen refusals (no Flutter involved)
# ----------------------------------------------------------------------------------


class TestFgenRefusals(unittest.TestCase):
    """Invalid feature names and execution outside an app write nothing."""

    INVALID_NAMES = [
        "",
        "..",
        ".",
        "foo/bar",
        "foo bar",
        "my-feature",
        "1abc",
        "_abc",
        "foo..bar",
        "with.dot",
        "class",
        "import",
        "return",
        "sealed",
        "UPPER!",
        "new_",
        "abc_",
        "a__b",
    ]

    def test_invalid_names_write_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fgen_") as raw:
            parent = Path(raw).resolve()
            for index, name in enumerate(self.INVALID_NAMES):
                with self.subTest(name=name):
                    app = make_fake_app(parent, f"app_{index}")
                    result = run_fgen(name, cwd=app)
                    self.assertNotEqual(result.returncode, 0, msg=fmt(result))
                    self.assertFalse((app / "lib" / "features").exists(), msg=result.stderr)
                    self.assertFalse((app / "test" / "features").exists(), msg=result.stderr)

    def test_screen_only_with_data_flags_is_a_usage_error(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fgen_") as raw:
            parent = Path(raw).resolve()
            for index, flag in enumerate(["--with-dto", "--with-service"]):
                with self.subTest(flag=flag):
                    app = make_fake_app(parent, f"app_{index}")
                    before = tree_snapshot(app)
                    result = run_fgen("help", cwd=app, flags=["--screen-only", flag])
                    self.assertEqual(result.returncode, 64, msg=fmt(result))
                    self.assertIn("--screen-only cannot be combined", result.stderr)
                    self.assertEqual(tree_snapshot(app), before)

    def test_execution_outside_an_app_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fgen_") as raw:
            outside = Path(raw).resolve() / "not_an_app"
            outside.mkdir()
            result = run_fgen("valid_name", cwd=outside)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(list(outside.iterdir()), [])
            self.assertIn("No Flutter application found", result.stderr)

    def test_existing_feature_is_refused_and_preserved(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fgen_") as raw:
            app = make_fake_app(Path(raw).resolve())
            feature_dir = app / "lib" / "features" / "existing" / "domain"
            feature_dir.mkdir(parents=True)
            sentinel = feature_dir / "keep.dart"
            sentinel.write_text("// user edit\n")
            result = run_fgen("existing", cwd=app)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(sentinel.read_text(), "// user edit\n")
            self.assertIn("already exists", result.stderr)
            self.assertFalse((app / "test" / "features" / "existing").exists())

    def test_existing_test_dir_only_is_refused_without_publishing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fgen_") as raw:
            app = make_fake_app(Path(raw).resolve())
            (app / "test" / "features" / "pair").mkdir(parents=True)
            result = run_fgen("pair", cwd=app)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertFalse((app / "lib" / "features" / "pair").exists())

    def test_l10n_key_collision_is_refused_before_writing(self) -> None:
        """A feature whose '<camel>Title' key already exists is refused cleanly.

        The screen references '<camel>Title'/'<camel>Data'; colliding with an
        existing ARB key must be a refusal BEFORE anything is staged or
        published — not a post-publish fstr failure leaving a half-feature.
        """
        with tempfile.TemporaryDirectory(prefix="forge_fgen_") as raw:
            app = make_fake_app(Path(raw).resolve())
            arb_dir = app / "lib" / "core" / "l10n"
            arb_dir.mkdir(parents=True)
            for locale in ("en", "fr"):
                (arb_dir / f"app_localizations_{locale}.arb").write_text(
                    '{\n  "collidedTitle": "Already used"\n}\n'
                )
            result = run_fgen("collided", cwd=app)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            # Nothing was written: no feature directories were created.
            self.assertFalse((app / "lib" / "features").exists(), msg=result.stderr)
            self.assertFalse((app / "test" / "features").exists(), msg=result.stderr)
            # The failure identifies the colliding key and the ARB path (the
            # English ARB is checked first, so it is the one named).
            self.assertIn("collidedTitle", result.stderr)
            self.assertIn("app_localizations_en.arb", result.stderr)

    def test_symlinked_feature_dir_is_refused(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fgen_") as raw:
            app = make_fake_app(Path(raw).resolve())
            target = app / "elsewhere"
            target.mkdir()
            link = app / "lib" / "features" / "linked"
            link.parent.mkdir(parents=True)
            link.symlink_to(target)
            result = run_fgen("linked", cwd=app)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertTrue(link.is_symlink())
            self.assertEqual(list(target.iterdir()), [])

    def test_subdirectory_of_app_resolves_root(self) -> None:
        """The app root is resolved from ancestors, not the current directory."""
        with tempfile.TemporaryDirectory(prefix="forge_fgen_") as raw:
            app = make_fake_app(Path(raw).resolve())
            nested = app / "lib" / "core"
            nested.mkdir(parents=True)
            # An invalid name is enough to prove the root resolved: the error
            # must be about the name, not about a missing application.
            result = run_fgen("class", cwd=nested)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertNotIn("No Flutter application found", result.stderr)


# ----------------------------------------------------------------------------------
# Fast: shell contract — shipped scripts must run under macOS's stock Bash 3.2
# ----------------------------------------------------------------------------------


SYSTEM_BASH = "/bin/bash" if Path("/bin/bash").exists() else "bash"
SHIPPED_SCRIPTS = sorted((REPO_ROOT / "scripts").glob("*.sh")) + [
    REPO_ROOT / "remove_counter.sh"
]


class TestFgenCheckShell(unittest.TestCase):
    """fgen.sh --check with a fake `dart` that prints canned `fdart feature-check`
    JSON: usage errors, unknown features, every row's level, aggregation. The
    resolved analysis itself is covered end to end (test_35)."""

    FAKE_DART_CHECK = """#!/bin/sh
printf '%s\\n' "$@" >> "$FORGE_FAKE_LOG"
echo '---' >> "$FORGE_FAKE_LOG"
case "$1" in
  --version) echo "Dart SDK version: 1.0.0" ;;
  compile) exit 0 ;;
  run)
    if [ -n "${FORGE_FAKE_FCHECK_FAIL:-}" ]; then echo 'boom' >&2; exit 1; fi
    cat "$FORGE_FAKE_FCHECK_JSON" ;;
esac
exit 0
"""

    @staticmethod
    def facts(feature: str, **changes) -> dict:
        pascal = "".join(word.capitalize() for word in feature.split("_"))
        camel = pascal[0].lower() + pascal[1:]
        value = {
            "feature": feature,
            "analyzed": True,
            "module": {
                "file": f"lib/features/{feature}/{feature}_module.dart",
                "exists": True,
                "registerFunction": f"register{pascal}Feature",
                "routesFunction": f"{camel}Routes",
                "reexported": False,
            },
            "registerCalls": [{"file": "lib/core/di/service_locator.dart", "line": 20,
                               "caller": "setupServiceLocator", "fromSetup": True}],
            "routesUses": [{"file": "lib/core/router/app_router.dart", "line": 23, "spread": True,
                            "used": True, "inRoutesArgument": True}],
            "routePaths": [f"/{feature}"],
            "routeConstants": [{"name": camel, "file": "x", "line": 1, "exists": True, "value": f"/{feature}"}],
            "l10n": {
                "class": "AppLocalizations", "generated": True, "templateFound": True,
                "locales": ["en", "fr"],
                "keys": [{"name": f"{camel}Title", "resolved": True, "inTemplate": True,
                          "missingIn": [], "file": "x", "line": 1}],
            },
            "parts": [{"file": f"lib/features/{feature}/domain/models/{feature}.dart",
                       "uri": f"{feature}.freezed.dart", "exists": True, "generated": True}],
            "generatedErrors": [],
            "files": [f"lib/features/{feature}/{feature}_module.dart"],
        }
        for key, replacement in changes.items():
            value[key] = replacement
        return value

    def make_app(self, parent: Path, features: list[str]) -> Path:
        app = make_fake_app(parent)
        for name in features:
            (app / "lib" / "features" / name).mkdir(parents=True)
        (app / "scripts").mkdir()
        (app / "scripts" / "fdart.dart").write_text("// fake\n")
        (app / "test" / "core" / "di").mkdir(parents=True)
        (app / "test" / "core" / "di" / "service_locator_test.dart").write_text(
            "".join(f"import 'package:fake_app/features/{name}/{name}.dart';\n" for name in features)
        )
        return app

    def run_check(self, app: Path, parent: Path, facts: list[dict], arguments: list[str],
                  fail: bool = False):
        env, log = fake_tool_env(parent)
        fake = parent / "fakebin" / "dart"
        fake.write_text(self.FAKE_DART_CHECK)
        fake.chmod(0o755)
        payload = parent / "facts.json"
        payload.write_text(json.dumps({"features": facts}))
        env["FORGE_FAKE_FCHECK_JSON"] = str(payload)
        if fail:
            env["FORGE_FAKE_FCHECK_FAIL"] = "1"
        result = subprocess.run(
            ["bash", str(FGEN), *arguments], cwd=str(app), env=env, capture_output=True,
            text=True, timeout=COMMAND_TIMEOUT,
        )
        return result, read_invocations(log)

    def test_usage_errors_exit_64_and_write_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["alpha", "beta"])
            before = tree_snapshot(app)
            for arguments in (["--check", "--screen-only"], ["alpha", "--check", "--with-dto"],
                              ["alpha", "beta", "--check"], ["--check", "--bogus"]):
                with self.subTest(arguments=arguments):
                    result, calls = self.run_check(app, parent, [], arguments)
                    self.assertEqual(result.returncode, 64, msg=fmt(result))
                    self.assertEqual(calls, [])
            self.assertEqual(tree_snapshot(app), before)

    def test_unknown_feature_exits_2_and_lists_the_known_ones(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["alpha", "beta"])
            result, calls = self.run_check(app, parent, [], ["gamma", "--check"])
            self.assertEqual(result.returncode, 2, msg=fmt(result))
            self.assertIn("unknown feature 'gamma'", result.stderr)
            self.assertIn("alpha, beta", result.stderr)
            self.assertEqual(calls, [])

    def test_healthy_feature_prints_every_row_and_exits_0(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["alpha", "beta"])
            result, calls = self.run_check(app, parent, [self.facts("alpha")], ["alpha", "--check"])
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            lines = result.stdout.splitlines()
            self.assertEqual(lines[0], "alpha (default)")
            self.assertEqual(
                lines[1:],
                [
                    "✓ Module: registerAlphaFeature, alphaRoutes",
                    "✓ DI: registerAlphaFeature called from lib/core/di/service_locator.dart",
                    "✓ Router: alphaRoutes spread in lib/core/router/app_router.dart; route /alpha",
                    "✓ DI smoke test: test/core/di/service_locator_test.dart references alpha",
                    "✓ Localization: 1 key used, all in the template ARB",
                    "✓ Generated: 1 generated file present",
                ],
            )
            run = [call for call in calls if "feature-check" in call]
            self.assertEqual(len(run), 1, msg=str(calls))
            self.assertEqual(run[0][-3:], ["feature-check", "alpha", "--json"])

    def test_camel_case_name_is_normalized(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["my_feature"])
            result, calls = self.run_check(app, parent, [self.facts("my_feature")], ["myFeature", "--check"])
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertTrue(result.stdout.startswith("my_feature (default)"), msg=fmt(result))

    def test_screen_only_feature_skips_di_rows(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["about"])
            facts = self.facts("about")
            facts["module"]["registerFunction"] = None
            facts["registerCalls"] = []
            facts["parts"] = []
            result, _ = self.run_check(app, parent, [facts], ["about", "--check"])
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("about (screen-only)", result.stdout)
            self.assertIn("– DI: screen-only feature", result.stdout)
            self.assertIn("– DI smoke test: screen-only feature", result.stdout)
            self.assertIn("– Generated: no generated files", result.stdout)

    def test_each_error_row_exits_1_and_the_first_one_gives_the_next_step(self) -> None:
        def no_register(f):
            f["registerCalls"] = []

        def no_spread(f):
            f["routesUses"] = [dict(f["routesUses"][0], used=False)]

        def missing_constant(f):
            f["routeConstants"] = [{"name": "typo", "file": "x", "line": 1, "exists": False, "value": None}]

        def missing_part(f):
            f["parts"][0]["exists"] = False

        def missing_key(f):
            f["l10n"]["keys"] = [{"name": "alphaGone", "resolved": False, "inTemplate": False,
                                  "missingIn": ["en", "fr"], "file": "x", "line": 1}]

        def no_module(f):
            f["module"].update(exists=False, registerFunction=None, routesFunction=None)

        def empty_module(f):
            f["module"].update(registerFunction=None, routesFunction=None)

        cases = (
            (no_register, "✗ DI: registerAlphaFeature is never called under lib/",
             "Next: call registerAlphaFeature(getIt); in setupServiceLocator (lib/core/di/service_locator.dart"),
            (no_spread, "✗ Router: alphaRoutes is never spread into a route list under lib/",
             "Next: add ...alphaRoutes(getIt), to the routes list in lib/core/router/app_router.dart"),
            (missing_constant, "✗ Router: Routes.typo is used by the feature and does not exist",
             "Next: add static const String typo"),
            (missing_part, "✗ Generated: domain/models/alpha.freezed.dart missing",
             "Next: ./scripts/fcodegen.sh --models"),
            (missing_key, "✗ Localization: alphaGone used but not in the template ARB",
             "Next: ./scripts/fstr.sh alphaGone"),
            (no_module, "✗ Module: lib/features/alpha/alpha_module.dart missing", "Next: create"),
            (empty_module, "✗ Module: lib/features/alpha/alpha_module.dart declares no routes function",
             "Next: declare"),
        )
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["alpha"])
            for change, row, hint in cases:
                with self.subTest(row=row):
                    facts = self.facts("alpha")
                    change(facts)
                    result, _ = self.run_check(app, parent, [facts], ["alpha", "--check"])
                    self.assertEqual(result.returncode, 1, msg=fmt(result))
                    self.assertIn(row, result.stdout)
                    self.assertIn(hint, result.stdout)

    def test_each_warning_row_exits_0(self) -> None:
        def elsewhere(f):
            f["registerCalls"] = [{"file": "lib/other.dart", "line": 4, "caller": "later", "fromSetup": False}]

        def stale_generated_l10n(f):
            f["l10n"]["keys"][0].update(resolved=False)

        def missing_locale(f):
            f["l10n"]["keys"][0]["missingIn"] = ["fr"]

        def stale_models(f):
            f["generatedErrors"] = [{"file": "lib/features/alpha/domain/models/alpha.dart", "line": 8,
                                     "code": "redirect_to_invalid_function_type", "message": "bad redirect"}]

        cases = (
            (elsewhere, "! DI: registerAlphaFeature called from lib/other.dart:4 in later, not from setupServiceLocator"),
            (stale_generated_l10n, "! Localization: alphaTitle in the template ARB but AppLocalizations does not have it"),
            (missing_locale, "! Localization: 1 missing in fr (./scripts/farb.sh diff)"),
            (stale_models, "! Generated: generated code looks out of date: 1 analyzer error, first "
                           "lib/features/alpha/domain/models/alpha.dart:8 bad redirect"),
        )
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["alpha"])
            for change, row in cases:
                with self.subTest(row=row):
                    facts = self.facts("alpha")
                    change(facts)
                    result, _ = self.run_check(app, parent, [facts], ["alpha", "--check"])
                    self.assertEqual(result.returncode, 0, msg=fmt(result))
                    self.assertIn(row, result.stdout)
                    self.assertNotIn("Next:", result.stdout)
            # The smoke test that mentions nothing from the feature.
            (app / "test" / "core" / "di" / "service_locator_test.dart").write_text("void main() {}\n")
            result, _ = self.run_check(app, parent, [self.facts("alpha")], ["alpha", "--check"])
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("! DI smoke test: no check mentions alpha", result.stdout)

    def test_every_register_function_is_checked(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["alpha"])
            facts = self.facts("alpha")
            facts["module"]["registerFunctions"] = ["registerAlphaFeature", "setupAlphaCache"]
            facts["registerCalls"] = [{"function": "registerAlphaFeature",
                                       "file": "lib/core/di/service_locator.dart", "line": 20,
                                       "caller": "setupServiceLocator", "fromSetup": True}]
            result, _ = self.run_check(app, parent, [facts], ["alpha", "--check"])
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("✓ Module: registerAlphaFeature, setupAlphaCache, alphaRoutes", result.stdout)
            self.assertIn("✓ DI: registerAlphaFeature called from lib/core/di/service_locator.dart",
                          result.stdout)
            self.assertIn("✗ DI: setupAlphaCache is never called under lib/", result.stdout)
            self.assertIn("Next: call setupAlphaCache(getIt);", result.stdout)
            # Called, but from elsewhere: only a warning, named per function.
            facts["registerCalls"].append({"function": "setupAlphaCache", "file": "lib/x.dart", "line": 3,
                                           "caller": "Ext.go", "fromSetup": False})
            result, _ = self.run_check(app, parent, [facts], ["alpha", "--check"])
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("! DI: setupAlphaCache called from lib/x.dart:3 in Ext.go, not from "
                          "setupServiceLocator", result.stdout)

    def test_router_row_needs_the_routes_to_reach_a_route_list(self) -> None:
        def use(**fields):
            base = {"file": "lib/core/router/app_router.dart", "line": 9, "spread": False,
                    "used": True, "inRoutesArgument": False}
            base.update(fields)
            return base

        cases = (
            ([use()], 0, "! Router: alphaRoutes is used but never spread into a route list "
                         "(lib/core/router/app_router.dart:9)"),
            ([use(inRoutesArgument=True)], 0, "✓ Router: alphaRoutes used in lib/core/router/app_router.dart"),
            ([use(tearOff=True)], 0, "✓ Router: alphaRoutes used in lib/core/router/app_router.dart"),
            ([use(), use(spread=True, file="lib/b.dart")], 0, "✓ Router: alphaRoutes spread in lib/b.dart"),
            ([use(used=False)], 1, "✗ Router: alphaRoutes is never spread into a route list under lib/"),
        )
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["alpha"])
            for uses, code, row in cases:
                with self.subTest(row=row):
                    facts = self.facts("alpha", routesUses=uses)
                    result, _ = self.run_check(app, parent, [facts], ["alpha", "--check"])
                    self.assertEqual(result.returncode, code, msg=fmt(result))
                    self.assertIn(row, result.stdout)

    def test_routes_class_not_imported_is_not_a_missing_constant(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["alpha"])
            facts = self.facts("alpha", routeConstants=[
                {"name": "settings", "file": "lib/features/alpha/alpha_module.dart", "line": 4,
                 "prefixResolved": False, "exists": False, "value": None}])
            result, _ = self.run_check(app, parent, [facts], ["alpha", "--check"])
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("✗ Router: Routes is not imported in lib/features/alpha/alpha_module.dart",
                          result.stdout)
            self.assertIn("Next: import the Routes class (lib/core/router/route_constants.dart)", result.stdout)
            self.assertNotIn("does not exist", result.stdout)

    def test_regional_locale_falls_back_to_its_base_language(self) -> None:
        def facts_for(missing_in, fallbacks):
            facts = self.facts("alpha")
            facts["l10n"]["locales"] = ["en", "fr", "fr_CA"]
            facts["l10n"]["fallbacks"] = fallbacks
            facts["l10n"]["keys"][0]["missingIn"] = missing_in
            return facts

        cases = (
            # An override-only fr_CA: fr has the key.
            (["fr_CA"], {"fr_CA": ["fr"]}, None),
            # No fr file: the template covers it.
            (["fr_CA"], {"fr_CA": []}, None),
            # Neither fr_CA nor fr has it.
            (["fr", "fr_CA"], {"fr_CA": ["fr"]}, "! Localization: 1 missing in fr, 1 missing in fr_CA"),
            (["fr"], {"fr_CA": ["fr"]}, "! Localization: 1 missing in fr (./scripts/farb.sh diff)"),
        )
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["alpha"])
            for missing_in, fallbacks, row in cases:
                with self.subTest(missing_in=missing_in, fallbacks=fallbacks):
                    result, _ = self.run_check(app, parent, [facts_for(missing_in, fallbacks)],
                                               ["alpha", "--check"])
                    self.assertEqual(result.returncode, 0, msg=fmt(result))
                    if row is None:
                        self.assertNotIn("missing in", result.stdout)
                        self.assertIn("✓ Localization: 1 key used", result.stdout)
                    else:
                        self.assertIn(row, result.stdout)

    def test_all_features_aggregate_in_one_analysis(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["alpha", "beta"])
            broken = self.facts("beta", registerCalls=[])
            warned = self.facts("alpha")
            warned["l10n"]["keys"][0]["missingIn"] = ["fr"]
            result, calls = self.run_check(app, parent, [warned, broken], ["--check"])
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("alpha (default)", result.stdout)
            self.assertIn("beta (default)", result.stdout)
            self.assertTrue(result.stdout.rstrip().endswith("FGEN failed features=beta"), msg=fmt(result))
            run = [call for call in calls if "feature-check" in call]
            self.assertEqual(len(run), 1, msg=str(calls))
            self.assertEqual(run[0][-4:], ["feature-check", "alpha", "beta", "--json"])
            result, _ = self.run_check(app, parent, [warned, self.facts("beta")], ["--check"])
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertTrue(result.stdout.rstrip().endswith("FGEN ok features=2 warnings=1"), msg=fmt(result))

    def test_analysis_failure_is_a_tool_failure_not_a_verdict(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent, ["alpha"])
            result, _ = self.run_check(app, parent, [], ["alpha", "--check"], fail=True)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("fdart feature-check failed", result.stderr)
            self.assertNotIn("✓", result.stdout)


class TestFgenBatch(unittest.TestCase):
    """fgen --batch (and the single-feature run, a batch of one) with fake
    `flutter`/`dart`: validation writes nothing, wiring is staged then
    published under control, and the costly steps run once."""

    WIRING_FILES = (
        "lib/core/di/service_locator.dart",
        "lib/core/router/app_router.dart",
        "lib/core/router/route_constants.dart",
        "test/core/di/service_locator_test.dart",
    )

    def make_app(self, parent: Path) -> Path:
        app = make_fake_app(parent, "batch_app")
        (app / "pubspec.yaml").write_text(
            "name: batch_app\ndescription: fake\ndev_dependencies:\n  build_runner: ^2.0.0\n"
        )
        files = {
            "lib/core/di/service_locator.dart": (
                "import 'package:get_it/get_it.dart';\n\nvoid setup() {\n"
                "  // fgen:register-features\n}\n"
            ),
            "lib/core/router/app_router.dart": (
                "import 'package:go_router/go_router.dart';\n\nfinal List<RouteBase> r = <RouteBase>[\n"
                "  // fgen:routes\n];\n"
            ),
            "lib/core/router/route_constants.dart": (
                "abstract final class Routes {\n  static const String home = '/';\n"
                "  // fgen:route-constants\n}\n"
            ),
            "test/core/di/service_locator_test.dart": (
                "import 'package:flutter_test/flutter_test.dart';\n\nvoid main() {\n"
                "  test('x', () {\n    // fgen:resolve\n  });\n"
                "  test('y', () {\n    // fgen:route-cubits\n  });\n}\n"
            ),
        }
        for relative, text in files.items():
            path = app / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        l10n = app / "lib" / "core" / "l10n"
        l10n.mkdir(parents=True)
        (l10n / "app_localizations_en.arb").write_text('{\n  "@@locale": "en",\n  "hello": "Hello"\n}\n')
        (l10n / "app_localizations_fr.arb").write_text('{\n  "@@locale": "fr",\n  "hello": "Bonjour"\n}\n')
        # The app's own fstr.sh and its helpers (fgen calls $APP_ROOT/scripts/fstr.sh).
        (app / "scripts").symlink_to(REPO_ROOT / "scripts")
        return app

    THREE = (
        "features:\n"
        "  - name: onboarding\n    screen_only: true\n"
        "  - name: authentication\n    service: true\n    dto: true\n"
        "  - name: settings\n"
    )

    def batch(self, app: Path, parent: Path, yaml_text: str | None, *, env_extra: dict | None = None,
              flutter_fail: bool = False, arguments: list[str] | None = None):
        env, log = fake_tool_env(parent, flutter_fail=flutter_fail)
        env["NO_COLOR"] = "1"
        env.update(env_extra or {})
        if arguments is None:
            file = parent / "features.yaml"
            file.write_text(yaml_text or "")
            arguments = ["--batch", str(file)]
        result = subprocess.run(
            ["bash", str(FGEN), *arguments], cwd=str(app), env=env, capture_output=True,
            text=True, timeout=COMMAND_TIMEOUT,
        )
        return result, read_invocations(log)

    @staticmethod
    def source_snapshot(app: Path) -> list[tuple[str, bytes]]:
        """The app's files outside .dart_tool (the run log lives there)."""
        return [(name, data) for name, data in tree_snapshot(app)
                if not name.startswith(".dart_tool") and not name.startswith("scripts")]

    @staticmethod
    def hook(parent: Path, body: str) -> dict:
        script = parent / "hook.sh"
        script.write_text("#!/bin/sh\n" + body)
        script.chmod(0o755)
        return {"FGEN_BATCH_HOOK": str(script)}

    # -- usage and file errors --------------------------------------------------

    def test_batch_cannot_be_combined_and_needs_a_file(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            before = self.source_snapshot(app)
            for arguments in (["--batch"], ["x", "--batch", "f.yaml"], ["--batch", "f.yaml", "--screen-only"],
                              ["--batch", "f.yaml", "--check"], ["--batch", "a.yaml", "b.yaml"]):
                with self.subTest(arguments=arguments):
                    result, calls = self.batch(app, parent, None, arguments=arguments)
                    self.assertEqual(result.returncode, 64, msg=fmt(result))
                    self.assertEqual(calls, [])
            self.assertEqual(self.source_snapshot(app), before)

    def test_features_file_errors_are_all_listed_and_write_nothing(self) -> None:
        cases = (
            ("features: []\n", ["non-empty list"]),
            ("", ["root must be a mapping"]),
            ("features:\n  - name: a\n    colour: red\n", ["unknown key 'colour'"]),
            ("features:\n  - name: a\n    screen_only: true\n    service: true\n",
             ["screen_only cannot be combined with service or dto"]),
            ("features:\n  - name: a\n    dto: yes please\n  - screen_only: true\n",
             ["'dto' must be true or false", "'name' is required"]),
            ("features:\n  - name: a\nbogus: 1\n", ["unknown top-level key"]),
        )
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            before = self.source_snapshot(app)
            for text, needles in cases:
                with self.subTest(text=text):
                    result, calls = self.batch(app, parent, text)
                    self.assertEqual(result.returncode, 64, msg=fmt(result))
                    for needle in needles:
                        self.assertIn(needle, result.stderr)
                    self.assertEqual(calls, [])
            self.assertEqual(self.source_snapshot(app), before)
            missing, _ = self.batch(app, parent, None, arguments=["--batch", str(parent / "nope.yaml")])
            self.assertEqual(missing.returncode, 64, msg=fmt(missing))

    # -- phase 1: validate everything, write nothing ---------------------------------

    def test_invalid_entries_write_nothing_and_every_error_is_listed(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            (app / "lib" / "features" / "taken").mkdir(parents=True)
            before = self.source_snapshot(app)
            result, calls = self.batch(
                app, parent,
                "features:\n  - name: good_one\n  - name: class\n  - name: 1bad\n  - name: taken\n"
                "  - name: my_feature\n  - name: myFeature\n",
            )
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("'class' is a Dart reserved identifier", result.stderr)
            self.assertIn("'1bad' is not a valid feature name", result.stderr)
            self.assertIn("taken' already exists", result.stderr)
            self.assertIn("'my_feature' appears more than once", result.stderr)
            self.assertIn("Nothing was written", result.stderr)
            self.assertEqual(self.source_snapshot(app), before)
            self.assertFalse((app / "lib" / "features" / "good_one").exists())
            self.assertEqual([c for c in calls if "build_runner" in c or "gen-l10n" in c], [])

    def test_missing_marker_refuses_every_entry_before_writing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            router = app / "lib/core/router/app_router.dart"
            router.write_text(router.read_text().replace("  // fgen:routes\n", ""))
            before = self.source_snapshot(app)
            result, _ = self.batch(app, parent, self.THREE)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("lib/core/router/app_router.dart: // fgen:routes", result.stderr)
            self.assertEqual(self.source_snapshot(app), before)

    def test_route_and_l10n_collisions_with_the_app_are_refused(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            constants = app / "lib/core/router/route_constants.dart"
            constants.write_text(constants.read_text().replace(
                "  // fgen:route-constants", "  static const String taken = '/x';\n  // fgen:route-constants"))
            arb = app / "lib/core/l10n/app_localizations_en.arb"
            arb.write_text('{\n  "clashTitle": "x"\n}\n')
            before = self.source_snapshot(app)
            result, _ = self.batch(app, parent, "features:\n  - name: ok_name\n  - name: taken\n  - name: clash\n")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("Routes.taken", result.stderr)
            self.assertIn("clashTitle", result.stderr)
            self.assertEqual(self.source_snapshot(app), before)

    # -- phase 2: a wiring failure stops with nothing published ----------------------

    def test_wiring_failure_in_the_middle_of_the_batch_publishes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            before = self.source_snapshot(app)
            # Entry 3 finds its marker gone in the STAGED router.
            hook = self.hook(parent, (
                'if [ "$1" = before-wire ] && [ "$2" = settings ]; then\n'
                '  grep -v "fgen:routes" "$FGEN_BATCH_STAGE_WIRING/lib/core/router/app_router.dart" > "$FGEN_BATCH_STAGE_WIRING/x"\n'
                '  mv "$FGEN_BATCH_STAGE_WIRING/x" "$FGEN_BATCH_STAGE_WIRING/lib/core/router/app_router.dart"\n'
                "fi\n"
            ))
            result, calls = self.batch(app, parent, self.THREE, env_extra=hook)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("Wiring settings failed", result.stderr)
            self.assertIn("Nothing was published", result.stderr)
            self.assertEqual(self.source_snapshot(app), before)
            self.assertEqual([c for c in calls if "build_runner" in c or "gen-l10n" in c], [])

    # -- phase 3: publication under control ----------------------------------------

    def test_concurrent_edit_of_a_wiring_file_publishes_nothing_and_names_it(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            hook = self.hook(parent, (
                'if [ "$1" = after-stage ]; then\n'
                '  echo "// edited elsewhere" >> "$FGEN_BATCH_APP/lib/core/router/app_router.dart"\n'
                "fi\n"
            ))
            router = app / "lib/core/router/app_router.dart"
            original = router.read_text()
            result, _ = self.batch(app, parent, self.THREE, env_extra=hook)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("lib/core/router/app_router.dart changed during the run", result.stderr)
            self.assertIn("Nothing was published", result.stderr)
            self.assertEqual(router.read_text(), original + "// edited elsewhere\n")
            self.assertEqual(list((app / "lib").glob("features/*")), [])
            self.assertEqual(list((app / "test").glob("features/*")), [])
            self.assertNotIn("registerAuthenticationFeature",
                             (app / "lib/core/di/service_locator.dart").read_text())

    def test_interrupted_publication_reports_what_is_on_disk(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            # The second wiring file (the router) cannot be replaced: a
            # directory takes its place just before.
            hook = self.hook(parent, (
                'if [ "$1" = before-replace ] && [ "$2" = lib/core/router/app_router.dart ]; then\n'
                '  rm "$FGEN_BATCH_APP/$2" && mkdir "$FGEN_BATCH_APP/$2"\n'
                "fi\n"
            ))
            result, calls = self.batch(app, parent, self.THREE, env_extra=hook)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            lines = result.stderr.splitlines()
            self.assertEqual(lines[0], "FGEN failed step=publish")
            report = {line.split()[1]: line for line in lines if line[:1] in "✓✗○"}
            self.assertIn("published, NOT wired (lib/core/router/app_router.dart: replace failed", report["onboarding"])
            self.assertIn("published, only partly wired", report["authentication"])
            self.assertIn("lib/core/router/app_router.dart: replace failed", report["authentication"])
            self.assertIn("lib/core/router/route_constants.dart: not replaced", report["settings"])
            self.assertEqual(lines[-2], "Next: ./scripts/fgen.sh --check")
            # Nothing can read as complete: the keys and the model code are missing.
            for name in ("onboarding", "authentication", "settings"):
                self.assertTrue(report[name].endswith(", keys missing"), msg=report[name])
            self.assertIn("Published features lack their localization keys", result.stderr)
            self.assertIn('Re-run: bash scripts/fstr.sh onboardingTitle "Exemple Onboarding" "Onboarding example" '
                          'onboardingBody', result.stderr)
            self.assertIn('settingsData "Données : {name}" "Data: {name}"', result.stderr)
            self.assertIn("Re-run: ./scripts/fcodegen.sh --models", result.stderr)
            # The report matches the disk: directories published, DI file wired,
            # the router and everything after it untouched.
            for name in ("onboarding", "authentication", "settings"):
                self.assertTrue((app / "lib/features" / name).is_dir())
                self.assertTrue((app / "test/features" / name).is_dir())
            locator = (app / "lib/core/di/service_locator.dart").read_text()
            self.assertIn("registerAuthenticationFeature(getIt);", locator)
            self.assertIn("registerSettingsFeature(getIt);", locator)
            self.assertNotIn("registerOnboardingFeature", locator)
            self.assertTrue((app / "lib/core/router/app_router.dart").is_dir())
            self.assertNotIn("authentication", (app / "lib/core/router/route_constants.dart").read_text())
            # Nothing after publication ran.
            self.assertEqual([c for c in calls if "build_runner" in c or "gen-l10n" in c], [])

    def test_a_target_that_appears_during_the_run_publishes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            hook = self.hook(parent, (
                'if [ "$1" = after-stage ]; then mkdir -p "$FGEN_BATCH_APP/test/features/settings"; fi\n'
            ))
            result, _ = self.batch(app, parent, self.THREE, env_extra=hook)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("test/features/settings appeared during the run", result.stderr)
            self.assertIn("Nothing was published", result.stderr)
            self.assertFalse((app / "lib/features/onboarding").exists())

    def test_a_feature_directory_that_cannot_be_published_wires_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            # Appears between the first and the second feature's move.
            hook = self.hook(parent, (
                'if [ "$1" = before-move ] && [ "$2" = authentication ]; then\n'
                '  mkdir -p "$FGEN_BATCH_APP/lib/features/authentication"\n'
                "fi\n"
            ))
            before_wiring = {rel: (app / rel).read_bytes() for rel in self.WIRING_FILES}
            result, _ = self.batch(app, parent, self.THREE, env_extra=hook)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            report = {line.split()[1]: line for line in result.stderr.splitlines() if line[:1] in "✓✗○"}
            self.assertIn("published, NOT wired", report["onboarding"])
            self.assertTrue(report["authentication"].startswith("✗"), msg=report["authentication"])
            self.assertIn("not published", report["authentication"])
            self.assertEqual(report["settings"], "○ settings        not published")
            # Only the published feature's keys are offered; it is screen-only,
            # so there is no model code to generate.
            self.assertTrue(report["onboarding"].endswith(", keys missing"), msg=report["onboarding"])
            self.assertIn('Re-run: bash scripts/fstr.sh onboardingTitle "Exemple Onboarding"', result.stderr)
            self.assertNotIn("authenticationTitle", result.stderr)
            self.assertNotIn("fcodegen", result.stderr)
            self.assertEqual(result.stderr.splitlines()[-2], "Next: ./scripts/fgen.sh --check")
            self.assertEqual({rel: (app / rel).read_bytes() for rel in self.WIRING_FILES}, before_wiring)
            self.assertTrue((app / "lib/features/onboarding").is_dir())
            self.assertFalse((app / "lib/features/settings").exists())

    # -- phases 4-6: the costly steps run once ---------------------------------------

    def test_three_features_run_gen_l10n_build_runner_format_and_analyze_once(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            result, calls = self.batch(app, parent, self.THREE)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(sum(1 for c in calls if "gen-l10n" in c), 1, msg=str(calls))
            self.assertEqual(sum(1 for c in calls if "build_runner" in c), 1, msg=str(calls))
            self.assertEqual(sum(1 for c in calls if c[0] == "format"), 1, msg=str(calls))
            # One name probe before writing, one analysis of the result.
            self.assertEqual(sum(1 for c in calls if c[0] == "analyze"), 2, msg=str(calls))
            lines = result.stdout.splitlines()
            self.assertEqual(lines[0], "✓ onboarding      published, wired")
            self.assertEqual(lines[1], "✓ authentication  published, wired")
            self.assertEqual(lines[2], "✓ settings        published, wired")
            self.assertTrue(lines[3].startswith("Wired: lib/core/di/service_locator.dart"), msg=lines[3])
            self.assertRegex(lines[-1], r"^FGEN ok features=3 files=\d+ duration=[\d.]+s$")
            # Every key went through one fstr call.
            en = json.loads((app / "lib/core/l10n/app_localizations_en.arb").read_text())
            for key in ("onboardingTitle", "onboardingBody", "authenticationTitle", "authenticationData",
                        "settingsTitle", "settingsData"):
                self.assertIn(key, en)
            # All the wiring, once: DI for the two with data layers, routes for all.
            locator = (app / "lib/core/di/service_locator.dart").read_text()
            self.assertIn("registerAuthenticationFeature(getIt);", locator)
            self.assertIn("registerSettingsFeature(getIt);", locator)
            self.assertNotIn("registerOnboardingFeature", locator)
            router = (app / "lib/core/router/app_router.dart").read_text()
            for camel in ("onboarding", "authentication", "settings"):
                self.assertIn(f"...{camel}Routes(getIt),", router)
            constants = (app / "lib/core/router/route_constants.dart").read_text()
            self.assertIn("static const String authentication = '/authentication';", constants)
            self.assertTrue((app / "lib/features/authentication/data/models/authentication_dto.dart").exists())
            self.assertTrue((app / "lib/features/authentication/domain/services/authentication_service.dart").exists())
            self.assertFalse((app / "lib/features/onboarding/domain").exists())
            self.assertEqual(list((app / ".dart_tool").glob("flutterforge-fgen.*")), [])

    def test_screen_only_batch_does_not_run_build_runner(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            result, calls = self.batch(
                app, parent, "features:\n  - name: help\n    screen_only: true\n  - name: about\n    screen_only: true\n")
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(sum(1 for c in calls if "gen-l10n" in c), 1)
            self.assertEqual([c for c in calls if "build_runner" in c], [])

    def test_single_screen_only_run_does_not_run_build_runner(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            env, log = fake_tool_env(parent)
            env["NO_COLOR"] = "1"
            result = subprocess.run(["bash", str(FGEN), "help", "--screen-only"], cwd=str(app), env=env,
                                    capture_output=True, text=True, timeout=COMMAND_TIMEOUT)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            calls = read_invocations(log)
            self.assertEqual([c for c in calls if "build_runner" in c], [])
            self.assertEqual(sum(1 for c in calls if "gen-l10n" in c), 1)
            self.assertIn("Wired:", result.stdout)
            self.assertRegex(result.stdout.splitlines()[-1], r"^FGEN ok features=1 files=3 duration=[\d.]+s$")

    def test_single_default_feature_runs_build_runner_once(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            env, log = fake_tool_env(parent)
            result = subprocess.run(["bash", str(FGEN), "shopItem", "--with-dto"], cwd=str(app), env=env,
                                    capture_output=True, text=True, timeout=COMMAND_TIMEOUT)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            calls = read_invocations(log)
            self.assertEqual(sum(1 for c in calls if "build_runner" in c), 1)
            self.assertTrue((app / "lib/features/shop_item/data/models/shop_item_dto.dart").exists())

    def test_gen_l10n_failure_after_publication_keeps_features_and_prints_the_fstr_command(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            arbs = {name: (app / "lib/core/l10n" / name).read_bytes()
                    for name in ("app_localizations_en.arb", "app_localizations_fr.arb")}
            result, calls = self.batch(app, parent, self.THREE, flutter_fail=True)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            lines = result.stderr.splitlines()
            self.assertEqual(lines[0], "FGEN failed step=l10n")
            self.assertIn("Published and wired: onboarding, authentication, settings", result.stderr)
            self.assertIn("keys are MISSING", result.stderr)
            self.assertIn('Re-run: bash scripts/fstr.sh onboardingTitle "Exemple Onboarding" "Onboarding example"',
                          result.stderr)
            self.assertIn('settingsData "Données : {name}" "Data: {name}"', result.stderr)
            self.assertEqual(lines[-2], "Next: ./scripts/fgen.sh --check")
            self.assertTrue(lines[-1].startswith("Log: "))
            for name, content in arbs.items():
                self.assertEqual((app / "lib/core/l10n" / name).read_bytes(), content)
            self.assertIn("registerSettingsFeature(getIt);", (app / "lib/core/di/service_locator.dart").read_text())
            self.assertTrue((app / "lib/features/settings").is_dir())
            self.assertEqual([c for c in calls if "build_runner" in c], [])

    def test_build_runner_failure_after_publication_ends_with_the_check_command(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            env, log = fake_tool_env(parent)
            fake = parent / "fakebin" / "dart"
            fake.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$@\" >> \"$FORGE_FAKE_LOG\"\n"
                "echo '---' >> \"$FORGE_FAKE_LOG\"\n"
                'if [ "$1" = run ]; then echo "[SEVERE] boom" >&2; exit 1; fi\n'
                "exit 0\n"
            )
            fake.chmod(0o755)
            file = parent / "features.yaml"
            file.write_text("features:\n  - name: shop\n")
            result = subprocess.run(["bash", str(FGEN), "--batch", str(file)], cwd=str(app), env=env,
                                    capture_output=True, text=True, timeout=COMMAND_TIMEOUT)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("FGEN failed step=models", result.stderr)
            self.assertIn("Re-run: ./scripts/fcodegen.sh --models", result.stderr)
            self.assertEqual(result.stderr.splitlines()[-2], "Next: ./scripts/fgen.sh --check")
            self.assertTrue((app / "lib/features/shop").is_dir())

    # -- review findings --------------------------------------------------------------

    def test_names_with_the_same_camel_case_identifiers_are_refused(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            before = self.source_snapshot(app)
            result, _ = self.batch(app, parent, "features:\n  - name: step2\n  - name: step_2\n  - name: other\n")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("'step_2' and 'step2' produce the same identifiers (step2)", result.stderr)
            self.assertEqual(self.source_snapshot(app), before)

    def test_repeated_yaml_keys_are_refused(self) -> None:
        cases = (
            "features:\n  - name: a\nfeatures:\n  - name: b\n",
            "features:\n  - name: a\n    dto: true\n    dto: false\n",
        )
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            before = self.source_snapshot(app)
            for text in cases:
                with self.subTest(text=text):
                    result, _ = self.batch(app, parent, text)
                    self.assertEqual(result.returncode, 64, msg=fmt(result))
                    self.assertIn("duplicate key", result.stderr)
            self.assertEqual(self.source_snapshot(app), before)

    def test_wiring_symlink_and_mode_survive_publication(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            shared = app / "shared"
            shared.mkdir()
            link = app / "lib/core/router/route_constants.dart"
            real = shared / "route_constants.dart"
            real.write_text(link.read_text())
            real.chmod(0o640)
            link.unlink()
            link.symlink_to(real)
            executable = app / "lib/core/di/service_locator.dart"
            executable.chmod(0o755)
            result, _ = self.batch(app, parent, "features:\n  - name: settings\n")
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertTrue(link.is_symlink())
            self.assertIn("static const String settings = '/settings';", real.read_text())
            self.assertEqual(real.stat().st_mode & 0o777, 0o640)
            self.assertEqual(executable.stat().st_mode & 0o777, 0o755)
            self.assertEqual([p.name for p in shared.iterdir()], ["route_constants.dart"])
            self.assertEqual(list((app / "lib/core/router").glob(".*fgen-*")), [])

    def test_missing_optional_marker_prints_the_line_to_add_by_hand(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            smoke = app / "test/core/di/service_locator_test.dart"
            smoke.write_text(smoke.read_text().replace("    // fgen:route-cubits\n", ""))
            result, _ = self.batch(app, parent, "features:\n  - name: settings\n")
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("Optional, by hand (marker missing):", result.stdout)
            self.assertIn("expectFreshInstances<SettingsCubit>();", result.stdout)
            self.assertRegex(result.stdout.splitlines()[-1], r"^FGEN ok ")

    def _staged_app(self, parent: Path) -> tuple[Path, Path, list[str]]:
        """An app plus a hand-built stage for one screen-only feature (no shell)."""
        app = self.make_app(parent)
        stage = parent / "stage"
        (stage / "f0/lib/features/shop/presentation").mkdir(parents=True)
        (stage / "f0/lib/features/shop/shop_module.dart").write_text("// module\n")
        (stage / "f0/lib/features/shop/presentation/shop_screen.dart").write_text("// screen\n")
        (stage / "f0/test/features/shop").mkdir(parents=True)
        (stage / "f0/test/features/shop/shop_flow_test.dart").write_text("// test\n")
        log = parent / "run.log"
        arguments = ["--app", str(app), "--stage", str(stage), "--project", "batch_app", "--log", str(log),
                     "--feature", "shop,Shop,shop,1"]
        return app, stage, arguments

    @staticmethod
    def run_publish(arguments: list[str]) -> tuple[int, str, str]:
        import contextlib
        import io

        for directory in (REPO_ROOT / "scripts", REPO_ROOT / "scripts" / "internal"):
            if str(directory) not in sys.path:
                sys.path.append(str(directory))
        import fgen_batch
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            status = fgen_batch.publish(arguments)
        return status, out.getvalue(), err.getvalue()

    def test_feature_directories_are_copied_when_the_stage_is_on_another_volume(self) -> None:
        import errno
        from unittest import mock

        def cross_volume(source, target, *args, **kwargs):
            raise OSError(errno.EXDEV, "Invalid cross-device link")

        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app, stage, arguments = self._staged_app(parent)
            with mock.patch("os.rename", cross_volume):
                status, out, err = self.run_publish(arguments)
            self.assertEqual(status, 0, msg=err)
            self.assertIn("✓ shop  published, wired", out)
            self.assertEqual((app / "lib/features/shop/presentation/shop_screen.dart").read_text(), "// screen\n")
            self.assertEqual((app / "test/features/shop/shop_flow_test.dart").read_text(), "// test\n")
            self.assertFalse((stage / "f0/lib/features/shop").exists())
            self.assertIn("...shopRoutes(getIt),", (app / "lib/core/router/app_router.dart").read_text())
            self.assertEqual(list((app / "lib/core/router").glob(".*fgen-*")), [])

    def test_a_copy_that_fails_halfway_is_reported_as_partly_published(self) -> None:
        import errno
        import shutil
        from unittest import mock

        real_copytree = shutil.copytree

        def cross_volume(source, target, *args, **kwargs):
            raise OSError(errno.EXDEV, "Invalid cross-device link")

        def half_copy(source, target, *args, **kwargs):
            (Path(target) / "presentation").mkdir(parents=True)
            (Path(target) / "shop_module.dart").write_text("// module\n")
            raise OSError(errno.ENOSPC, "No space left on device")

        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app, _stage, arguments = self._staged_app(parent)
            router = (app / "lib/core/router/app_router.dart").read_bytes()
            with mock.patch("os.rename", cross_volume), mock.patch("shutil.copytree", half_copy):
                status, _out, err = self.run_publish(arguments)
            self.assertEqual(status, 1)
            self.assertIn("✗ shop  partly published, NOT wired", err)
            self.assertIn("partly copied", err)
            self.assertIn("No space left on device", err)
            self.assertEqual(err.splitlines()[-2], "Next: ./scripts/fgen.sh --check")
            # The report matches the disk: part of the library copy is there, nothing is wired.
            self.assertTrue((app / "lib/features/shop/shop_module.dart").exists())
            self.assertFalse((app / "test/features/shop").exists())
            self.assertEqual((app / "lib/core/router/app_router.dart").read_bytes(), router)
            self.assertIs(shutil.copytree, real_copytree)

    def test_fwire_target_directory_leaves_the_app_untouched_and_accumulates(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_batch_") as raw:
            parent = Path(raw).resolve()
            app = self.make_app(parent)
            target = parent / "wiring"
            before = {rel: (app / rel).read_bytes() for rel in self.WIRING_FILES}
            for snake, pascal, camel in (("alpha", "Alpha", "alpha"), ("beta_two", "BetaTwo", "betaTwo")):
                result = run_command(
                    ["uv", "run", "--no-project", str(REPO_ROOT / "scripts/fwire.py"), "apply", "--target",
                     str(target), str(app), snake, pascal, camel, "batch_app"], cwd=app)
                self.assertEqual(result.returncode, 0, msg=fmt(result))
                self.assertEqual(result.stdout.count("wired: "), 5)
            self.assertEqual({rel: (app / rel).read_bytes() for rel in self.WIRING_FILES}, before)
            router = (target / "lib/core/router/app_router.dart").read_text()
            self.assertIn("...alphaRoutes(getIt),", router)
            self.assertIn("...betaTwoRoutes(getIt),", router)
            # A second wiring of the same name collides inside the staged copy.
            again = run_command(
                ["uv", "run", "--no-project", str(REPO_ROOT / "scripts/fwire.py"), "apply", "--target",
                 str(target), str(app), "alpha", "Alpha", "alpha", "batch_app"], cwd=app)
            self.assertEqual(again.returncode, 1, msg=fmt(again))


class TestFeatureRenderer(unittest.TestCase):
    def test_values_are_literal_and_not_recursively_expanded(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_render_") as raw:
            template = Path(raw) / "feature.dart.tpl"
            template.write_text("{{VALUE}}\n{{OTHER}}\n")
            value = "$(touch sentinel) `touch sentinel` $HOME {{OTHER}}"
            result = run_command([
                "uv", "run", "--no-project", str(REPO_ROOT / "scripts/render_feature.py"),
                str(template), "VALUE", value, "OTHER", "done",
            ], cwd=template.parent)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(result.stdout, value + "\ndone\n")
            self.assertFalse((template.parent / "sentinel").exists())

    def test_missing_values_fail_without_partial_output(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_render_") as raw:
            template = Path(raw) / "feature.dart.tpl"
            template.write_text("before {{MISSING}} after\n")
            result = run_command([
                "uv", "run", "--no-project", str(REPO_ROOT / "scripts/render_feature.py"),
                str(template),
            ], cwd=template.parent)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(result.stdout, "")
            self.assertIn("MISSING", result.stderr)


    def _jobs(self, path: Path, *jobs: tuple[str, ...]) -> None:
        path.write_bytes(b"".join(field.encode() + b"\0" for job in jobs for field in job))

    def test_batch_writes_and_appends_in_order(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_render_") as raw:
            root = Path(raw)
            (root / "a.tpl").write_text("head {{X}}\n")
            (root / "b.tpl").write_text("tail {{Y}}\n")
            jobs = root / "render.jobs"
            out = root / "out.dart"
            self._jobs(
                jobs,
                ("w", str(out), str(root / "a.tpl"), "1", "X", "multi\nline %s"),
                ("a", str(out), str(root / "b.tpl"), "1", "Y", "$(nope)"),
            )
            result = run_command([
                "uv", "run", "--no-project", str(REPO_ROOT / "scripts/render_feature.py"),
                "--batch", str(jobs),
            ], cwd=root)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(out.read_text(), "head multi\nline %s\ntail $(nope)\n")

    def test_batch_failure_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_render_") as raw:
            root = Path(raw)
            (root / "ok.tpl").write_text("{{X}}\n")
            (root / "bad.tpl").write_text("{{MISSING}}\n")
            jobs = root / "render.jobs"
            self._jobs(
                jobs,
                ("w", str(root / "first.dart"), str(root / "ok.tpl"), "1", "X", "x"),
                ("w", str(root / "second.dart"), str(root / "bad.tpl"), "0"),
            )
            result = run_command([
                "uv", "run", "--no-project", str(REPO_ROOT / "scripts/render_feature.py"),
                "--batch", str(jobs),
            ], cwd=root)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("MISSING", result.stderr)
            self.assertFalse((root / "first.dart").exists())


class TestNoCheckoutDerivedData(unittest.TestCase):
    """No shipped code builds iOS into a second folder inside the app checkout.

    A `-derivedDataPath` (or BUILD_DIR/SYMROOT) under the app duplicates the
    multi-GB iOS build that Flutter and Xcode's shared DerivedData already
    hold. Markdown may mention the flag (AGENTS.md forbids it); code may not.
    """

    CODE_SUFFIXES = {".py", ".sh", ".js", ".ts", ".dart", ".rb"}
    ROOTS = (".agents/skills", "scripts", "templates")
    EXEMPT = ("asc-",)  # vendored asc skills: asc keeps its cache outside the checkout

    def test_no_shipped_code_passes_derived_data_path(self) -> None:
        offenders = []
        for top in self.ROOTS:
            for path in (REPO_ROOT / top).rglob("*"):
                rel = path.relative_to(REPO_ROOT)
                if path.suffix not in self.CODE_SUFFIXES or "__pycache__" in rel.parts:
                    continue
                if any(part.startswith(self.EXEMPT) for part in rel.parts[2:3]):
                    continue
                if "-derivedDataPath" in path.read_text(encoding="utf-8", errors="replace"):
                    offenders.append(str(rel))
        self.assertEqual(offenders, [], msg="build iOS without -derivedDataPath (see AGENTS.md)")


class TestShellContract(unittest.TestCase):
    """The documented shell contract (docs/compatibility.md) is enforced.

    On the macOS dev machine /bin/bash IS the stock 3.2.57, so this is a real
    Bash 3.2 parse/run; on Linux it is the system Bash (still a full parse
    and functional run of the helpers).
    """

    def test_every_shipped_script_parses_under_system_bash(self) -> None:
        for script in SHIPPED_SCRIPTS:
            with self.subTest(script=script.name):
                result = run_command([SYSTEM_BASH, "-n", str(script)], cwd=REPO_ROOT)
                self.assertEqual(result.returncode, 0, msg=fmt(result))

    def test_no_bash4_only_constructs_in_shipped_scripts(self) -> None:
        """No mapfile/readarray/namerefs — they break macOS's stock Bash 3.2."""
        for script in SHIPPED_SCRIPTS:
            with self.subTest(script=script.name):
                for lineno, line in enumerate(
                    script.read_text().splitlines(), start=1
                ):
                    code = line.split("#", 1)[0]
                    for forbidden in ("mapfile ", "readarray ", "local -n", "declare -n"):
                        self.assertNotIn(
                            forbidden,
                            code,
                            msg=f"{script.name}:{lineno} uses '{forbidden.strip()}'",
                        )

    def test_fdead_runs_under_system_bash(self) -> None:
        if shutil.which("uv") is None:
            self.skipTest("uv is not on PATH")
        with tempfile.TemporaryDirectory(prefix="forge_shell_") as raw:
            app = Path(raw).resolve() / "app"
            (app / "lib" / "core").mkdir(parents=True)
            (app / "pubspec.yaml").write_text("name: fake_app\n")
            (app / "lib" / "main.dart").write_text("void main() {}\n")
            (app / "lib" / "orphan.dart").write_text("void main() {}\n")
            result = run_command(
                [SYSTEM_BASH, str(REPO_ROOT / "scripts" / "fdead.sh"), "--test"],
                cwd=app,
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("orphan.dart", result.stdout)

    def test_fl10n_runs_under_system_bash(self) -> None:
        if shutil.which("uv") is None:
            self.skipTest("uv is not on PATH")
        with tempfile.TemporaryDirectory(prefix="forge_shell_") as raw:
            app = Path(raw).resolve() / "app"
            (app / "lib").mkdir(parents=True)
            (app / "pubspec.yaml").write_text("name: fake_app\n")
            (app / "lib" / "foo.dart").write_text(
                "import 'package:material_ui/material_ui.dart';\n"
                "class Foo extends StatelessWidget {\n"
                "  const Foo({super.key});\n"
                "  @override\n"
                "  Widget build(BuildContext context) {\n"
                "    return const Text('Hello Wonderful World');\n"
                "  }\n"
                "}\n"
            )
            result = run_command(
                [SYSTEM_BASH, str(REPO_ROOT / "scripts" / "fl10n.sh")], cwd=app
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("Hello Wonderful World", result.stdout)


class TestFdeadAdvisory(unittest.TestCase):
    """fdead.sh is advisory only: no supported invocation deletes anything.

    The textual basename scan cannot prove deletion is safe, so the cleanup
    flags must be refused and ordinary scans must leave the tree untouched.
    """

    def _make_app(self, parent: Path, name: str = "fdead_app") -> Path:
        """App with an orphan, conditional implementation files, and an empty
        directory whose only content is a .gitkeep placeholder."""
        app = parent / name
        (app / "lib").mkdir(parents=True)
        (app / "pubspec.yaml").write_text("name: fdead_app\n")
        (app / "lib" / "main.dart").write_text(
            "import 'feature.dart';\nvoid main() {}\n"
        )
        (app / "lib" / "feature.dart").write_text(
            "import 'impl_stub.dart' if (dart.library.io) 'impl_io.dart';\n"
            "void feature() {}\n"
        )
        (app / "lib" / "impl_stub.dart").write_text("void impl() {}\n")
        (app / "lib" / "impl_io.dart").write_text("void impl() {}\n")
        # Not imported anywhere — the advisory finding.
        (app / "lib" / "orphan.dart").write_text("void orphan() {}\n")
        (app / "lib" / "empty" / ".gitkeep").parent.mkdir()
        (app / "lib" / "empty" / ".gitkeep").write_text("")
        return app

    def _run_fdead(self, app: Path, *flags: str) -> subprocess.CompletedProcess:
        return run_command(
            ["bash", str(REPO_ROOT / "scripts" / "fdead.sh"), *flags], cwd=app
        )

    def test_default_scan_reports_orphans_and_changes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_") as raw:
            app = self._make_app(Path(raw).resolve())
            before = tree_snapshot(app)
            result = self._run_fdead(app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("orphan.dart", result.stdout)
            self.assertIn("Potentially Unreferenced Files", result.stdout)
            self.assertNotIn("--clean-dead", result.stdout)
            self.assertEqual(tree_snapshot(app), before, "a scan must not mutate the tree")

    def test_test_flag_scan_is_non_mutating(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_") as raw:
            app = self._make_app(Path(raw).resolve())
            (app / "test").mkdir()
            (app / "test" / "orphan_test.dart").write_text("void main() {}\n")
            (app / "test" / "unreferenced_helper.dart").write_text("void h() {}\n")
            before = tree_snapshot(app)
            result = self._run_fdead(app, "--test")
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("unreferenced_helper.dart", result.stdout)
            self.assertNotIn("orphan_test.dart", result.stdout, "test entry points are excluded")
            self.assertEqual(tree_snapshot(app), before)

    def test_clean_dead_flag_is_rejected_without_any_change(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_") as raw:
            app = self._make_app(Path(raw).resolve())
            before = tree_snapshot(app)
            result = self._run_fdead(app, "--clean-dead")
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("deletion is disabled", result.stdout + result.stderr)
            self.assertIn("manual review", result.stdout + result.stderr)
            self.assertEqual(tree_snapshot(app), before)

    def test_clean_empty_flag_is_rejected_and_gitkeep_survives(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_") as raw:
            app = self._make_app(Path(raw).resolve())
            before = tree_snapshot(app)
            result = self._run_fdead(app, "--clean-empty")
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("deletion is disabled", result.stdout + result.stderr)
            self.assertEqual(tree_snapshot(app), before)
            self.assertTrue((app / "lib" / "empty" / ".gitkeep").exists())

    def test_unimported_feature_barrel_is_not_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_") as raw:
            app = self._make_app(Path(raw).resolve())
            barrel = app / "lib" / "features" / "shop" / "shop.dart"
            barrel.parent.mkdir(parents=True)
            barrel.write_text("library;\n")
            result = self._run_fdead(app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertNotIn("shop.dart", result.stdout)

    def test_conditional_implementation_files_survive_scan(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_") as raw:
            app = self._make_app(Path(raw).resolve())
            impl_io = app / "lib" / "impl_io.dart"
            content_before = impl_io.read_bytes()
            result = self._run_fdead(app, "--test")
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertTrue(impl_io.exists())
            self.assertEqual(impl_io.read_bytes(), content_before)

    def test_reports_caveats_about_textual_scan(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_") as raw:
            app = self._make_app(Path(raw).resolve())
            result = self._run_fdead(app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            for caveat in ("conditional", "entry"):
                self.assertIn(caveat, result.stdout.lower(), msg=caveat)
            self.assertNotIn("collisions", result.stdout.lower())

    def _write(self, app: Path, files: dict) -> None:
        for rel, text in files.items():
            (app / rel).parent.mkdir(parents=True, exist_ok=True)
            (app / rel).write_text(text)

    def test_same_basename_in_two_features_one_orphan_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_") as raw:
            app = Path(raw).resolve() / "app"
            self._write(app, {
                "pubspec.yaml": "name: app\n",
                "lib/main.dart": "import 'features/a/data/repository_impl.dart';\nvoid main() {}\n",
                "lib/features/a/data/repository_impl.dart": "class A {}\n",
                "lib/features/b/data/repository_impl.dart": "class B {}\n",
            })
            result = self._run_fdead(app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("lib/features/b/data/repository_impl.dart", result.stdout)
            self.assertNotIn("lib/features/a/data/repository_impl.dart", result.stdout)

    def test_package_self_imports_resolve(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_") as raw:
            app = Path(raw).resolve() / "app"
            self._write(app, {
                "pubspec.yaml": "name: my_app\n",
                "lib/main.dart": "import 'package:my_app/util/used.dart';\nimport 'package:other/x.dart';\nvoid main() {}\n",
                "lib/util/used.dart": "export 'package:my_app/util/exported.dart';\n",
                "lib/util/exported.dart": "part 'exported_part.dart';\n",
                "lib/util/exported_part.dart": "part of 'exported.dart';\n",
                "lib/util/lonely.dart": "void l() {}\n",
            })
            result = self._run_fdead(app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("lib/util/lonely.dart", result.stdout)
            for name in ("used.dart", "exported.dart", "exported_part.dart"):
                self.assertNotIn(name, result.stdout)

    def test_conditional_import_branches_stay_reachable(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_") as raw:
            app = self._make_app(Path(raw).resolve())
            result = self._run_fdead(app)
            self.assertIn("orphan.dart", result.stdout)
            for name in ("impl_stub.dart", "impl_io.dart"):
                self.assertNotIn(name, result.stdout)

    def test_test_only_file_through_intermediate_lib_file(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_") as raw:
            app = Path(raw).resolve() / "app"
            self._write(app, {
                "pubspec.yaml": "name: app\n",
                "lib/main.dart": "void main() {}\n",
                "lib/x.dart": "import 'y.dart';\n",
                "lib/y.dart": "void y() {}\n",
                "test/a_test.dart": "import 'package:app/x.dart';\nvoid main() {}\n",
            })
            result = self._run_fdead(app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("test/a_test.dart → lib/x.dart", result.stdout)
            self.assertIn("test/a_test.dart → lib/x.dart → lib/y.dart", result.stdout)
            self.assertNotIn("No test-only", result.stdout)

    def test_dead_cluster_is_grouped(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_") as raw:
            app = Path(raw).resolve() / "app"
            self._write(app, {
                "pubspec.yaml": "name: app\n",
                "lib/main.dart": "void main() {}\n",
                "lib/a.dart": "import 'b.dart';\n",
                "lib/b.dart": "import 'a.dart';\n",
            })
            result = self._run_fdead(app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertRegex(result.stdout, r"cluster[^\n]*lib/a\.dart lib/b\.dart")


class TestFstrInsertion(unittest.TestCase):
    """fstr.sh validates both ARB files strictly and never alters existing
    translations — a failed insertion performs no writes at all."""

    def _make_app(self, parent: Path, name: str = "fstr_app") -> Path:
        app = parent / name
        l10n = app / "lib" / "core" / "l10n"
        l10n.mkdir(parents=True)
        (app / "lib" / "main.dart").write_text("void main() {}\n")
        (l10n / "app_localizations_en.arb").write_text(
            '{\n'
            '  "@@locale": "en",\n'
            '  "hello": "Hello",\n'
            '  "@hello": "Greeting shown on the home screen",\n'
            '  "farewell": "Goodbye"\n'
            '}\n'
        )
        (l10n / "app_localizations_fr.arb").write_text(
            '{\n'
            '  "@@locale": "fr",\n'
            '  "hello": "Bonjour",\n'
            '  "@hello": "Salutation affichée sur l\\u2019écran d\\u2019accueil",\n'
            '  "farewell": "Au revoir"\n'
            '}\n'
        )
        return app

    def _run_fstr(self, app: Path, key: str, fr: str, en: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(REPO_ROOT / "scripts" / "fstr.sh"), key, fr, en, str(app)],
            cwd=str(app),
            env=env,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT,
        )

    def _assert_arbs_unchanged(self, app: Path, before: dict[str, bytes]) -> None:
        l10n = app / "lib" / "core" / "l10n"
        self.assertEqual((l10n / "app_localizations_en.arb").read_bytes(), before["en"])
        self.assertEqual((l10n / "app_localizations_fr.arb").read_bytes(), before["fr"])

    def _arb_snapshot(self, app: Path) -> dict[str, bytes]:
        l10n = app / "lib" / "core" / "l10n"
        return {
            "en": (l10n / "app_localizations_en.arb").read_bytes(),
            "fr": (l10n / "app_localizations_fr.arb").read_bytes(),
        }

    def test_trailing_commas_brackets_and_braces_survive_unchanged(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            env, _ = fake_tool_env(app)
            for language, value in (("en", "Hello, } and, ]"), ("fr", "Bonjour, } et, ]")):
                path = app / f"lib/core/l10n/app_localizations_{language}.arb"
                data = json.loads(path.read_text())
                data["hello"] = value
                path.write_text(json.dumps(data))
            result = self._run_fstr(app, "punctKey", "Nouveau", "New", env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            en = json.loads((app / "lib/core/l10n/app_localizations_en.arb").read_text())
            fr = json.loads((app / "lib/core/l10n/app_localizations_fr.arb").read_text())
            self.assertEqual(en["punctKey"], "New")
            self.assertEqual(fr["punctKey"], "Nouveau")
            self.assertEqual(en["hello"], "Hello, } and, ]")
            self.assertEqual(fr["hello"], "Bonjour, } et, ]")

    def test_reserved_and_generated_member_keys_are_rejected(self) -> None:
        for key in ("localeName", "of", "delegate", "supportedLocales", "localizationsDelegates", "new", "class"):
            with self.subTest(key=key):
                with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
                    app = self._make_app(Path(raw).resolve())
                    env, _ = fake_tool_env(app)
                    before = self._arb_snapshot(app)
                    result = self._run_fstr(app, key, "Nouveau", "New", env=env)
                    self.assertNotEqual(result.returncode, 0, msg=fmt(result))
                    self._assert_arbs_unchanged(app, before)

    def test_failed_gen_l10n_restores_both_arbs_exactly(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            env, _ = fake_tool_env(app, flutter_fail=True)
            before = self._arb_snapshot(app)
            result = self._run_fstr(app, "badIcu", "Use {a, b}", "Use {a, b}", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self._assert_arbs_unchanged(app, before)

    def test_non_json_numeric_constants_change_neither_arb(self) -> None:
        for language in ("fr", "en"):
            for constant in ("NaN", "Infinity", "-Infinity"):
                with self.subTest(language=language, constant=constant):
                    with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
                        app = self._make_app(Path(raw).resolve())
                        path = app / f"lib/core/l10n/app_localizations_{language}.arb"
                        path.write_text('{"hello": "Hello", "@hello": {"value": ' + constant + '}}')
                        env, _ = fake_tool_env(app)
                        before = self._arb_snapshot(app)
                        result = self._run_fstr(app, "newKey", "Nouveau", "New", env=env)
                        self.assertNotEqual(result.returncode, 0, msg=fmt(result))
                        self._assert_arbs_unchanged(app, before)

    def test_escapes_newlines_unicode_and_placeholders_survive(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            env, _ = fake_tool_env(app)
            fr = "Prix: \"€100\"\nPour {userName}, chemin C:\\temp → café"
            en = "Price: \"$100\"\nFor {userName}, path C:\\temp — ok"
            result = self._run_fstr(app, "priceKey", fr, en, env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            en_data = json.loads((app / "lib/core/l10n/app_localizations_en.arb").read_text())
            fr_data = json.loads((app / "lib/core/l10n/app_localizations_fr.arb").read_text())
            self.assertEqual(en_data["priceKey"], en)
            self.assertEqual(fr_data["priceKey"], fr)

    def test_metadata_survives_reserialization(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            env, _ = fake_tool_env(app)
            result = self._run_fstr(app, "newKey", "Nouveau", "New", env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            en = json.loads((app / "lib/core/l10n/app_localizations_en.arb").read_text())
            fr = json.loads((app / "lib/core/l10n/app_localizations_fr.arb").read_text())
            self.assertEqual(en["@hello"], "Greeting shown on the home screen")
            self.assertEqual(en["@@locale"], "en")
            self.assertEqual(fr["@hello"], "Salutation affichée sur l’écran d’accueil")
            self.assertEqual(fr["@@locale"], "fr")

    def test_invalid_fr_json_changes_neither_file(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            (app / "lib/core/l10n/app_localizations_fr.arb").write_text(
                '{\n  "hello": "Bonjour",\n}\n'  # trailing comma: invalid strict JSON
            )
            env, _ = fake_tool_env(app)
            before = self._arb_snapshot(app)
            result = self._run_fstr(app, "newKey", "Nouveau", "New", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self._assert_arbs_unchanged(app, before)
            self.assertFalse(
                list((app / "lib/core/l10n").glob("*.tmp-*")),
                "no temp files may be left behind",
            )

    def test_invalid_en_json_changes_neither_file(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            (app / "lib/core/l10n/app_localizations_en.arb").write_text("{ not json")
            env, _ = fake_tool_env(app)
            before = self._arb_snapshot(app)
            result = self._run_fstr(app, "newKey", "Nouveau", "New", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self._assert_arbs_unchanged(app, before)

    def test_fr_only_collision_changes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            fr_path = app / "lib/core/l10n/app_localizations_fr.arb"
            fr_path.write_text('{\n  "hello": "Bonjour",\n  "collidedKey": "pris"\n}\n')
            env, _ = fake_tool_env(app)
            before = self._arb_snapshot(app)
            result = self._run_fstr(app, "collidedKey", "Nouveau", "New", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("app_localizations_fr.arb", result.stderr)
            self._assert_arbs_unchanged(app, before)

    def test_en_only_collision_changes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            en_path = app / "lib/core/l10n/app_localizations_en.arb"
            en_path.write_text('{\n  "hello": "Hello",\n  "enOnlyKey": "English only"\n}\n')
            env, _ = fake_tool_env(app)
            before = self._arb_snapshot(app)
            result = self._run_fstr(app, "enOnlyKey", "Français", "English only", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("app_localizations_en.arb", result.stderr)
            self._assert_arbs_unchanged(app, before)

    def test_duplicate_json_keys_are_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            (app / "lib/core/l10n/app_localizations_en.arb").write_text(
                '{\n  "hello": "Hello",\n  "hello": "Hi again"\n}\n'
            )
            env, _ = fake_tool_env(app)
            before = self._arb_snapshot(app)
            result = self._run_fstr(app, "newKey", "Nouveau", "New", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("Duplicate JSON key", result.stderr)
            self._assert_arbs_unchanged(app, before)

    def test_successful_insertion_updates_both_languages(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            env, log = fake_tool_env(app)
            result = self._run_fstr(app, "welcomeKey", "Bienvenue", "Welcome", env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            en = json.loads((app / "lib/core/l10n/app_localizations_en.arb").read_text())
            fr = json.loads((app / "lib/core/l10n/app_localizations_fr.arb").read_text())
            self.assertEqual(en["welcomeKey"], "Welcome")
            self.assertEqual(fr["welcomeKey"], "Bienvenue")
            self.assertIn("gen-l10n", read_invocations(log)[0])

    def test_gen_l10n_failure_returns_nonzero_and_rolls_back(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            env, log = fake_tool_env(app, flutter_fail=True)
            result = self._run_fstr(app, "welcomeKey", "Bienvenue", "Welcome", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("gen-l10n", result.stdout + result.stderr)
            # Generation failed, so the ARB update is rolled back.
            en = json.loads((app / "lib/core/l10n/app_localizations_en.arb").read_text())
            self.assertNotIn("welcomeKey", en)

    def test_non_object_root_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            (app / "lib/core/l10n/app_localizations_en.arb").write_text("[1, 2, 3]\n")
            env, _ = fake_tool_env(app)
            before = self._arb_snapshot(app)
            result = self._run_fstr(app, "newKey", "Nouveau", "New", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("not a JSON object", result.stderr)
            self._assert_arbs_unchanged(app, before)

    # --- ICU comparison and --update -------------------------------------

    PLURAL_FR = "{number, plural, one{Un article} other{Plusieurs articles}}"
    PLURAL_EN = "{count, plural, one{One item} other{Many items}}"

    def _run_fstr_args(self, app: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(REPO_ROOT / "scripts" / "fstr.sh"), *args, str(app)],
            cwd=str(app), env=env, capture_output=True, text=True, timeout=COMMAND_TIMEOUT,
        )

    def _make_plural_app(self, parent: Path) -> Path:
        app = self._make_app(parent)
        l10n = app / "lib" / "core" / "l10n"
        for lang, text in (("en", self.PLURAL_EN.replace("count", "n")), ("fr", self.PLURAL_FR.replace("number", "n"))):
            path = l10n / f"app_localizations_{lang}.arb"
            data = json.loads(path.read_text())
            data["items"] = text
            data["@items"] = {"placeholders": {"n": {"type": "int"}}}
            data["tail"] = "Fin" if lang == "fr" else "End"
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        (l10n / "app_localizations_de.arb").write_text('{"@@locale": "de"}\n')
        (l10n / "app_localizations_es.arb").write_text('{"@@locale": "es"}\n')
        return app

    def test_plural_argument_name_mismatch_is_refused_on_add_and_update(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_plural_app(Path(raw).resolve())
            env, _ = fake_tool_env(app)
            before = self._arb_snapshot(app)
            result = self._run_fstr(app, "fresh", self.PLURAL_FR, self.PLURAL_EN, env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("mismatch", result.stderr)
            result = self._run_fstr_args(app, "--update", "items", self.PLURAL_FR, self.PLURAL_EN, env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("mismatch", result.stderr)
            self._assert_arbs_unchanged(app, before)

    def test_unparsable_message_is_refused_on_add(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            env, log = fake_tool_env(app)
            before = self._arb_snapshot(app)
            result = self._run_fstr(app, "broken", "Bonjour {name", "Hello {name", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("not a valid ICU message", result.stderr)
            self._assert_arbs_unchanged(app, before)

    def test_update_changes_value_keeps_position_metadata_and_other_locales(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_plural_app(Path(raw).resolve())
            l10n = app / "lib/core/l10n"
            de_before = (l10n / "app_localizations_de.arb").read_bytes()
            env, log = fake_tool_env(app)
            result = self._run_fstr_args(
                app, "--update", "items",
                "{n, plural, one{Un objet} other{Des objets}}",
                "{n, plural, one{One thing} other{Many things}}", env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("FSTR ok updated=1 other_locales_unchanged=2", result.stdout)
            self.assertIn("farb.sh diff", result.stdout)
            en = json.loads((l10n / "app_localizations_en.arb").read_text())
            fr = json.loads((l10n / "app_localizations_fr.arb").read_text())
            self.assertEqual(en["items"], "{n, plural, one{One thing} other{Many things}}")
            self.assertIn("Un objet", fr["items"])
            self.assertEqual(en["@items"], {"placeholders": {"n": {"type": "int"}}})
            self.assertEqual(list(en), ["@@locale", "hello", "@hello", "farewell", "items", "@items", "tail"])
            self.assertEqual((l10n / "app_localizations_de.arb").read_bytes(), de_before)
            self.assertEqual(len([c for c in read_invocations(log) if "gen-l10n" in c]), 1)

    def test_update_of_unknown_key_changes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            env, _ = fake_tool_env(app)
            before = self._arb_snapshot(app)
            result = self._run_fstr_args(app, "--update", "hello", "Salut", "Hi", "ghost", "Fantôme", "Ghost", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("add it with ./scripts/fstr.sh ghost", result.stderr)
            self._assert_arbs_unchanged(app, before)

    def test_update_against_placeholder_metadata_mismatch_changes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_plural_app(Path(raw).resolve())
            env, _ = fake_tool_env(app)
            before = self._arb_snapshot(app)
            result = self._run_fstr_args(
                app, "--update", "items",
                "{total, plural, one{Un} other{Des}}", "{total, plural, one{One} other{Many}}", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("@items.placeholders", result.stderr)
            self._assert_arbs_unchanged(app, before)

    def test_update_with_gen_l10n_failure_restores_both_files(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            env, _ = fake_tool_env(app, flutter_fail=True)
            before = self._arb_snapshot(app)
            result = self._run_fstr_args(app, "--update", "hello", "Salut", "Hi", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self._assert_arbs_unchanged(app, before)

    def test_key_named_update_can_still_be_added(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fstr_") as raw:
            app = self._make_app(Path(raw).resolve())
            env, _ = fake_tool_env(app)
            result = self._run_fstr(app, "update", "Mettre à jour", "Update", env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            en = json.loads((app / "lib/core/l10n/app_localizations_en.arb").read_text())
            self.assertEqual(en["update"], "Update")


class TestFstrRename(unittest.TestCase):
    """fstr.sh --rename: the plan comes from `dart run scripts/fdart.dart
    l10n-refs` (faked here with canned JSON); the preview writes nothing, a
    file changed since planning blocks every write, and a failure restores
    only the files that still hold what the rename wrote."""

    FAKE_DART_RENAME = """#!/bin/sh
printf '%s\\n' "$@" >> "$FORGE_FAKE_LOG"
echo '---' >> "$FORGE_FAKE_LOG"
refs() {
  cat "$FORGE_FAKE_REFS"
  if [ -n "${FORGE_FAKE_REFS_TOUCH:-}" ]; then echo '// edited while planning' >> "$FORGE_FAKE_REFS_TOUCH"; fi
}
case "$1" in
  --version) echo "Dart SDK version: ${FORGE_FAKE_DART_VERSION:-1.0.0}" ;;
  compile)
    if [ -n "${FORGE_FAKE_COMPILE_OK:-}" ]; then : > "$5"; exit 0; fi
    exit 1 ;;
  run) refs ;;
  *.dill)
    if [ -n "${FORGE_FAKE_SNAPSHOT_BROKEN:-}" ]; then echo 'Invalid SDK hash' >&2; exit 255; fi
    refs ;;
  analyze)
    if [ -n "${FORGE_FAKE_ANALYZE_SAME:-}" ]; then
      echo 'ERROR|COMPILE_TIME_ERROR|UNDEFINED_GETTER|lib/a.dart|1|1|5|Already broken'
      exit 3
    fi
    if [ -n "${FORGE_FAKE_ANALYZE_SWAP:-}" ]; then
      if [ -f "$FORGE_FAKE_ANALYZE_SWAP" ]; then
        echo 'ERROR|COMPILE_TIME_ERROR|NON_ABSTRACT_CLASS_INHERITS_ABSTRACT_MEMBER|lib/a.dart|3|1|5|Missing concrete implementation'
      else
        : > "$FORGE_FAKE_ANALYZE_SWAP"
        echo 'ERROR|COMPILE_TIME_ERROR|UNDEFINED_GETTER|lib/a.dart|2|1|5|The getter is not defined'
      fi
      exit 3
    fi
    if [ -n "${FORGE_FAKE_ANALYZE_AFTER:-}" ]; then
      if [ -f "$FORGE_FAKE_ANALYZE_AFTER" ]; then
        echo 'ERROR|COMPILE_TIME_ERROR|UNDEFINED_GETTER|lib/a.dart|1|1|5|The getter is not defined'
        exit 3
      fi
      : > "$FORGE_FAKE_ANALYZE_AFTER"
    fi ;;
esac
exit 0
"""

    FAKE_FLUTTER_RENAME = """#!/bin/sh
printf '%s\\n' "$@" >> "$FORGE_FAKE_LOG"
echo '---' >> "$FORGE_FAKE_LOG"
if [ -n "${FORGE_FAKE_FLUTTER_INTERRUPT:-}" ] && [ ! -f "$FORGE_FAKE_LOG.interrupted" ]; then
  : > "$FORGE_FAKE_LOG.interrupted"
  kill -INT $PPID
  sleep 1
  exit 0
fi
if [ -n "${FORGE_FAKE_FLUTTER_FAIL:-}" ]; then
  if [ -n "${FORGE_FAKE_FLUTTER_TOUCH:-}" ] && [ ! -f "$FORGE_FAKE_LOG.touched" ]; then
    : > "$FORGE_FAKE_LOG.touched"
    echo '// edited concurrently' >> "$FORGE_FAKE_FLUTTER_TOUCH"
  fi
  echo 'fake-flutter: simulated failure' >&2
  exit 64
fi
exit 0
"""

    DART_SOURCE = (
        "// \U0001F600 emoji before the references (2 UTF-16 units)\r\n"
        "String a(L l) => l.hello + l.hello;\r\n"
    )

    def _make_app(self, parent: Path) -> Path:
        app = parent / "rename_app"
        l10n = app / "lib" / "core" / "l10n"
        l10n.mkdir(parents=True)
        (app / "scripts").mkdir()
        (app / "scripts" / "fdart.dart").write_text("void main() {}\n")
        (app / "l10n.yaml").write_text(
            "arb-dir: lib/core/l10n\n"
            "template-arb-file: app_localizations_en.arb\n"
            "output-dir: lib/core/l10n/generated\n"
        )
        (app / "lib" / "a.dart").write_bytes(self.DART_SOURCE.encode("utf-8"))
        arbs = {
            "en": '{\n  "@@locale": "en",\n  "hello": "Hello",\n  "@hello": {"description": "d"},\n  "farewell": "Bye"\n}\n',
            "fr": '{\n    "@@locale": "fr",\n    "hello": "Bonjour",\n    "farewell": "Au revoir"\n}',
            "de": '{"@@locale": "de", "hello": "Hallo"}\n',
            "es": '{"@@locale": "es"}\n',  # translation missing: nothing to rename
        }
        for lang, text in arbs.items():
            (l10n / f"app_localizations_{lang}.arb").write_text(text)
        return app

    def _env(self, app: Path, parent: Path, **extra: str) -> dict:
        bin_dir = parent / "fakebin"
        bin_dir.mkdir(exist_ok=True)
        for name, body in (("dart", self.FAKE_DART_RENAME), ("flutter", self.FAKE_FLUTTER_RENAME)):
            tool = bin_dir / name
            tool.write_text(body)
            tool.chmod(0o755)
        log = parent / "fake_tools.log"
        log.touch()
        refs = parent / "refs.json"
        text = (app / "lib" / "a.dart").read_bytes().decode("utf-8")
        edits = []
        position = 0
        while True:
            index = text.find("hello", position)
            if index < 0:
                break
            edits.append({
                "file": "lib/a.dart",
                "offset": len(text[:index].encode("utf-16-le")) // 2,
                "length": 5, "line": 2, "col": index,
            })
            position = index + 5
        refs.write_text(json.dumps({
            "key": "hello",
            "target": {"uri": "package:rename_app/core/l10n/generated/app_localizations.dart", "class": "AppLocalizations"},
            "edits": edits,
            "manual": [{"file": "lib/a.dart", "offset": 0, "line": 9, "col": 4, "kind": "dynamic-receiver", "text": "d.hello"}],
        }))
        env = dict(os.environ)
        env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
        env["FORGE_FAKE_LOG"] = str(log)
        env["FORGE_FAKE_REFS"] = str(refs)
        for name in ("FORGE_FAKE_FLUTTER_FAIL", "FORGE_FAKE_FLUTTER_TOUCH", "FORGE_FAKE_REFS_TOUCH",
                     "FORGE_FAKE_ANALYZE_AFTER", "FSTR_RENAME_HOOK_BEFORE_WRITE", "FORGE_FAKE_COMPILE_OK",
                     "FORGE_FAKE_SNAPSHOT_BROKEN", "FORGE_FAKE_ANALYZE_SAME", "FORGE_FAKE_ANALYZE_SWAP",
                     "FORGE_FAKE_FLUTTER_INTERRUPT", "FORGE_FAKE_DART_VERSION"):
            env.pop(name, None)
        env.update(extra)
        return env

    def _run(self, app: Path, env: dict, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(REPO_ROOT / "scripts" / "fstr.sh"), "--rename", "hello", "greeting", *args, str(app)],
            cwd=str(app), env=env, capture_output=True, text=True, timeout=COMMAND_TIMEOUT,
        )

    def _snapshot(self, app: Path) -> dict[str, bytes]:
        return {
            path.relative_to(app).as_posix(): path.read_bytes()
            for path in sorted(app.rglob("*"))
            if path.is_file() and ".dart_tool" not in path.parts
        }

    def _invocations(self, parent: Path) -> list[list[str]]:
        return read_invocations(parent / "fake_tools.log")

    def test_preview_lists_the_edits_and_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            env = self._env(app, parent)
            before = self._snapshot(app)
            result = self._run(app, env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(self._snapshot(app), before)
            for expected in ("app_localizations_en.arb", "app_localizations_fr.arb", "app_localizations_de.arb",
                             "lib/a.dart:2:", "To check by hand", "[dynamic-receiver]"):
                self.assertIn(expected, result.stdout)
            self.assertNotIn("app_localizations_es.arb", result.stdout)
            self.assertFalse(any(call[:1] == ["gen-l10n"] for call in self._invocations(parent)))

    def test_apply_renames_every_locale_and_the_dart_references(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            env = self._env(app, parent)
            before = self._snapshot(app)
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("FSTR ok renamed=hello->greeting arb_files=3 dart_edits=2", result.stdout)
            after = self._snapshot(app)
            l10n = "lib/core/l10n/"
            # Formatting is preserved: only the key literals change.
            self.assertEqual(
                after[l10n + "app_localizations_en.arb"].decode(),
                before[l10n + "app_localizations_en.arb"].decode()
                .replace('"hello"', '"greeting"').replace('"@hello"', '"@greeting"'),
            )
            self.assertEqual(
                after[l10n + "app_localizations_fr.arb"].decode(),
                before[l10n + "app_localizations_fr.arb"].decode().replace('"hello"', '"greeting"'),
            )
            self.assertEqual(after[l10n + "app_localizations_de.arb"], before[l10n + "app_localizations_de.arb"].replace(b'"hello"', b'"greeting"'))
            self.assertEqual(after[l10n + "app_localizations_es.arb"], before[l10n + "app_localizations_es.arb"])
            self.assertEqual(
                after["lib/a.dart"].decode(),
                self.DART_SOURCE.replace("l.hello", "l.greeting"),
            )
            self.assertIn("[dynamic-receiver]", result.stdout)
            self.assertIn(["gen-l10n"], self._invocations(parent))

    def test_collision_refuses_and_changes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            fr = app / "lib/core/l10n/app_localizations_fr.arb"
            fr.write_text(fr.read_text().replace('"farewell"', '"@greeting": {}, "farewell"'))
            env = self._env(app, parent)
            before = self._snapshot(app)
            for flags in ((), ("--apply",)):
                result = self._run(app, env, *flags)
                self.assertEqual(result.returncode, 1, msg=fmt(result))
                self.assertIn("already exists", result.stderr)
                self.assertIn("app_localizations_fr.arb", result.stderr)
                self.assertEqual(self._snapshot(app), before)

    def test_file_changed_during_planning_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            env = self._env(app, parent, FORGE_FAKE_REFS_TOUCH=str(app / "lib/a.dart"))
            before = self._snapshot(app)
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("changed while the plan was computed", result.stderr)
            after = self._snapshot(app)
            self.assertEqual(
                after.pop("lib/a.dart"), before.pop("lib/a.dart") + b"// edited while planning\n"
            )
            self.assertEqual(after, before)

    def test_file_changed_between_planning_and_writing_writes_nothing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            hook = f"echo '// edited in the window' >> '{app / 'lib/core/l10n/app_localizations_fr.arb'}'"
            env = self._env(app, parent, FSTR_RENAME_HOOK_BEFORE_WRITE=hook)
            before = self._snapshot(app)
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("app_localizations_fr.arb changed since the plan", result.stderr)
            after = self._snapshot(app)
            fr = "lib/core/l10n/app_localizations_fr.arb"
            self.assertEqual(after.pop(fr), before.pop(fr) + b"// edited in the window\n")
            self.assertEqual(after, before)
            self.assertNotIn(["gen-l10n"], self._invocations(parent))

    def test_gen_l10n_failure_restores_every_file(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            env = self._env(app, parent, FORGE_FAKE_FLUTTER_FAIL="1")
            before = self._snapshot(app)
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("gen-l10n", result.stderr)
            self.assertEqual(self._snapshot(app), before)

    def test_gen_l10n_failure_leaves_a_concurrently_edited_file_alone(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            env = self._env(
                app, parent,
                FORGE_FAKE_FLUTTER_FAIL="1", FORGE_FAKE_FLUTTER_TOUCH=str(app / "lib/a.dart"),
            )
            before = self._snapshot(app)
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("Left alone", result.stderr)
            self.assertIn("lib/a.dart", result.stderr)
            after = self._snapshot(app)
            # Someone else's edit on top of the rename is never overwritten.
            self.assertEqual(
                after.pop("lib/a.dart").decode(),
                self.DART_SOURCE.replace("l.hello", "l.greeting") + "// edited concurrently\n",
            )
            before.pop("lib/a.dart")
            self.assertEqual(after, before, "the other files are restored")

    def test_new_analyzer_errors_restore_the_files(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            env = self._env(app, parent, FORGE_FAKE_ANALYZE_AFTER=str(parent / "analyzed_once"))
            before = self._snapshot(app)
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("new error", result.stderr)
            self.assertEqual(self._snapshot(app), before)

    def _gen_l10n_calls(self, parent: Path) -> int:
        return sum(1 for call in self._invocations(parent) if call == ["gen-l10n"])

    def test_gen_l10n_is_rerun_after_a_failure_when_only_a_dart_file_was_left_alone(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            env = self._env(
                app, parent,
                FORGE_FAKE_FLUTTER_FAIL="1", FORGE_FAKE_FLUTTER_TOUCH=str(app / "lib/a.dart"),
            )
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("Left alone", result.stderr)
            # Every ARB file is back, so the generated class is regenerated.
            self.assertEqual(self._gen_l10n_calls(parent), 2)

    def test_gen_l10n_is_not_rerun_when_an_arb_file_was_left_alone(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            fr = app / "lib/core/l10n/app_localizations_fr.arb"
            env = self._env(app, parent, FORGE_FAKE_FLUTTER_FAIL="1", FORGE_FAKE_FLUTTER_TOUCH=str(fr))
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("app_localizations_fr.arb", result.stderr)
            self.assertEqual(self._gen_l10n_calls(parent), 1)

    def test_a_new_error_cannot_hide_behind_a_fixed_one(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            # One error before, one error after: same count, different error.
            env = self._env(app, parent, FORGE_FAKE_ANALYZE_SWAP=str(parent / "swap"))
            before = self._snapshot(app)
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("1 new error", result.stderr)
            self.assertIn("NON_ABSTRACT_CLASS_INHERITS_ABSTRACT_MEMBER", result.stderr)
            self.assertEqual(self._snapshot(app), before)

    def test_errors_that_were_already_there_do_not_fail_the_rename(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            env = self._env(app, parent, FORGE_FAKE_ANALYZE_SAME="1")
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("FSTR ok renamed=hello->greeting", result.stdout)

    def test_snapshot_is_rebuilt_when_the_dart_sdk_changes(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            snapshot = app / ".dart_tool/flutterforge/fdart.dill"

            def compiles() -> int:
                return sum(1 for call in self._invocations(parent) if call[:1] == ["compile"])

            env = self._env(app, parent, FORGE_FAKE_COMPILE_OK="1", FORGE_FAKE_DART_VERSION="3.10.0")
            self.assertEqual(self._run(app, env).returncode, 0)
            self.assertTrue(snapshot.exists())
            self.assertEqual(compiles(), 1)
            self.assertEqual(self._run(app, env).returncode, 0)
            self.assertEqual(compiles(), 1, "same SDK, same sources: the snapshot is reused")
            env["FORGE_FAKE_DART_VERSION"] = "3.11.0"
            self.assertEqual(self._run(app, env).returncode, 0)
            self.assertEqual(compiles(), 2, "another SDK: the snapshot is rebuilt")
            self.assertEqual(list(snapshot.parent.glob("*.tmp-*")), [])

    def test_unusable_snapshot_is_dropped_and_dart_run_is_used(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            env = self._env(app, parent, FORGE_FAKE_COMPILE_OK="1", FORGE_FAKE_SNAPSHOT_BROKEN="1")
            result = self._run(app, env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertFalse((app / ".dart_tool/flutterforge/fdart.dill").exists())
            self.assertIn(["run", "scripts/fdart.dart", "l10n-refs", "hello", "--json"], self._invocations(parent))

    def test_arb_edited_during_planning_is_noticed_when_output_dir_is_the_arb_dir(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            (app / "l10n.yaml").write_text(
                "arb-dir: lib/core/l10n\n"
                "template-arb-file: app_localizations_en.arb\n"
                "output-dir: lib/core/l10n\n"
            )
            # Hand-written Dart in that folder is hashed; generated files are not.
            (app / "lib/core/l10n/helper.dart").write_text("// helper\n")
            (app / "lib/core/l10n/app_localizations.dart").write_text("// generated\n")
            fr = app / "lib/core/l10n/app_localizations_fr.arb"
            env = self._env(app, parent, FORGE_FAKE_REFS_TOUCH=str(fr))
            before = self._snapshot(app)
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("changed while the plan was computed", result.stderr)
            after = self._snapshot(app)
            key = "lib/core/l10n/app_localizations_fr.arb"
            self.assertEqual(after.pop(key), before.pop(key) + b"// edited while planning\n")
            self.assertEqual(after, before)

    def test_integration_test_folder_is_hashed_and_analyzed(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            (app / "integration_test").mkdir()
            probe = app / "integration_test" / "flow_test.dart"
            probe.write_text("void main() {}\n")
            env = self._env(app, parent, FORGE_FAKE_REFS_TOUCH=str(probe))
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("changed while the plan was computed", result.stderr)
            env = self._env(app, parent)
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            analyze = [call for call in self._invocations(parent) if call[:1] == ["analyze"]]
            self.assertTrue(analyze and all("integration_test" in call for call in analyze), analyze)

    def test_failure_keeps_the_backups_with_an_index(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            env = self._env(app, parent, FORGE_FAKE_FLUTTER_FAIL="1")
            before = self._snapshot(app)
            result = self._run(app, env, "--apply")
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertEqual(self._snapshot(app), before)
            match = re.search(r"kept in (\S+)", result.stderr)
            self.assertIsNotNone(match, result.stderr)
            backups = Path(match.group(1))
            try:
                index = json.loads((backups / "index.json").read_text())
                self.assertEqual(
                    {Path(path).relative_to(app).as_posix() for path in index},
                    {key for key in before if key.endswith((".arb", "a.dart")) and "l10n.yaml" not in key
                     and not key.endswith("es.arb")},
                )
                for path, name in index.items():
                    self.assertEqual((backups / name).read_bytes(), before[Path(path).relative_to(app).as_posix()])
            finally:
                shutil.rmtree(backups, ignore_errors=True)

    def test_interrupt_restores_the_files(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            env = self._env(app, parent, FORGE_FAKE_FLUTTER_INTERRUPT="1")
            before = self._snapshot(app)
            result = self._run(app, env, "--apply")
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("interrupted", result.stderr)
            self.assertEqual(self._snapshot(app), before)
            match = re.search(r"kept in (\S+)", result.stderr)
            self.assertIsNotNone(match, result.stderr)
            shutil.rmtree(match.group(1), ignore_errors=True)

    def test_invalid_new_key_is_refused_before_anything_runs(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_rename_") as raw:
            parent = Path(raw).resolve()
            app = self._make_app(parent)
            env = self._env(app, parent)
            for new in ("Greeting", "new", "of", "with-dash"):
                with self.subTest(new=new):
                    result = subprocess.run(
                        ["bash", str(REPO_ROOT / "scripts" / "fstr.sh"), "--rename", "hello", new, str(app)],
                        cwd=str(app), env=env, capture_output=True, text=True, timeout=COMMAND_TIMEOUT,
                    )
                    self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertEqual(self._invocations(parent), [])


class TestFimpPreviewFirst(unittest.TestCase):
    """fimp.sh contract: preview by default, --apply repairs and verifies.

    Uses a stateful fake `flutter`: the first `analyze` reports the broken
    imports (exit 1, as the real analyzer does), the second (verification)
    run's output/status is configurable.
    """

    FAKE_FLUTTER_ANALYZE = """#!/bin/sh
printf '%s\\n' "$@" >> "$FORGE_FAKE_LOG"
echo '---' >> "$FORGE_FAKE_LOG"
if [ "${1:-}" = "analyze" ]; then
  if [ -f "$FORGE_ANALYZE_STATE" ]; then
    printf '%s' "$FORGE_FIMP_SECOND_OUTPUT"
    exit ${FORGE_FIMP_SECOND_STATUS:-0}
  fi
  touch "$FORGE_ANALYZE_STATE"
  printf '%s' "$FORGE_FIMP_FIRST_OUTPUT"
  exit ${FORGE_FIMP_FIRST_STATUS:-1}
fi
if [ -n "${FORGE_FAKE_FLUTTER_FAIL:-}" ]; then
  exit 64
fi
exit 0
"""

    def _make_app(self, parent: Path, name: str = "fimp_app") -> Path:
        app = parent / name
        (app / "lib").mkdir(parents=True)
        (app / "pubspec.yaml").write_text("name: fimp_app\n")
        return app

    def _fake_env(self, app: Path, first_output: str, *, first_status: int = 1,
                  second_output: str = "No issues found!", second_status: int = 0) -> dict:
        bin_dir = app.parent / "fakebin"
        bin_dir.mkdir(exist_ok=True)
        flutter = bin_dir / "flutter"
        flutter.write_text(self.FAKE_FLUTTER_ANALYZE)
        flutter.chmod(0o755)
        log = app.parent / "fake_tools.log"
        log.touch()
        (bin_dir / "analyze_state").unlink(missing_ok=True)
        env = dict(os.environ)
        env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
        env["FORGE_FAKE_LOG"] = str(log)
        env["FORGE_ANALYZE_STATE"] = str(bin_dir / "analyze_state")
        env["FORGE_FIMP_FIRST_OUTPUT"] = first_output
        env["FORGE_FIMP_FIRST_STATUS"] = str(first_status)
        env["FORGE_FIMP_SECOND_OUTPUT"] = second_output
        env["FORGE_FIMP_SECOND_STATUS"] = str(second_status)
        env.pop("FORGE_FAKE_FLUTTER_FAIL", None)
        return env

    def _run_fimp(self, app: Path, *flags: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", str(REPO_ROOT / "scripts" / "fimp.sh"), *flags],
            cwd=str(app), env=env,
            capture_output=True, text=True, timeout=COMMAND_TIMEOUT,
        )

    BROKEN_MAIN = (
        "Analyzing fimp_app...\n"
        "\n"
        "lib/main.dart:3:8: Error: Target of URI doesn't exist: './old/helper.dart'.\n"
        "import './old/helper.dart';\n"
        "       ^^^^^^^^^^^^^^^^^^\n"
        "1 issue found.\n"
    )

    def _app_with_moved_helper(self, parent: Path) -> Path:
        """helper.dart moved from lib/old/ to lib/new/; main.dart not updated.
        The file also contains decoys: a comment and a string with the same
        URI text, which must remain unchanged."""
        app = self._make_app(parent)
        (app / "lib" / "new").mkdir()
        (app / "lib" / "new" / "helper.dart").write_text("void helper() {}\n")
        (app / "lib" / "main.dart").write_text(
            "import './old/helper.dart' as h;\n"
            "\n"
            "// A comment mentioning './old/helper.dart' must stay.\n"
            "const String decoy = \"./old/helper.dart\";\n"
            "void main() { h.helper(); print(decoy); }\n"
        )
        return app

    def test_default_run_is_a_harmless_preview(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge fimp parent ") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            env = self._fake_env(app, self.BROKEN_MAIN)
            before = (app / "lib/main.dart").read_bytes()
            result = self._run_fimp(app, env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("+ ./new/helper.dart", result.stdout)
            self.assertIn("Preview only", result.stdout)
            self.assertEqual((app / "lib/main.dart").read_bytes(), before)

    def test_location_field_is_parsed_not_searched(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fimp_loc_") as raw:
            app = self._make_app(Path(raw).resolve())
            (app / "lib" / "new").mkdir()
            (app / "lib" / "new" / "contest.dart").write_text("void c() {}\n")
            (app / "lib" / "main.dart").write_text("import './old/contest.dart';\nvoid main() {}\n")
            out = (
                "Analyzing fimp_app...\n\n"
                "  error \u2022 Target of URI doesn't exist: './old/contest.dart' \u2022 lib/main.dart:1:8 \u2022 uri_does_not_exist\n"
                "  error \u2022 Target of URI doesn't exist: 'package:fimp_app/features/contest/contest.dart' "
                "\u2022 lib/x.dart:1:8 \u2022 uri_does_not_exist\n"
                "2 issues found.\n"
            )
            (app / "lib" / "x.dart").write_text("import 'package:fimp_app/features/contest/contest.dart';\n")
            env = self._fake_env(app, out)
            result = self._run_fimp(app, env=env)
            self.assertNotIn("Traceback", result.stderr, msg=fmt(result))
            self.assertNotIn("OSError", result.stderr, msg=fmt(result))
            self.assertIn("+ ./new/contest.dart", result.stdout, msg=fmt(result))

    def test_token_repairs_preserve_comments_strings_and_combinators(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fimp_tokens_") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            path = app / "lib/main.dart"
            path.write_text(
                "/*\nimport './old/helper.dart';\n/* nested */\n*/\n"
                "import 'other.dart'; // previous URI './old/helper.dart'\n"
                "import\n  './old/helper.dart'\n  as h show helper;\n"
                "const String sample = '''\nimport './old/helper.dart';\n''';\n"
                "void main() { h.helper(); }\n"
            )
            (app / "lib/other.dart").write_text("class Other {}\n")
            before = path.read_text()
            result = self._run_fimp(app, "--apply", env=self._fake_env(app, self.BROKEN_MAIN))
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(path.read_text(), before.replace(
                "import\n  './old/helper.dart'\n", "import\n  './new/helper.dart'\n"))

    def test_repeated_uri_and_conditional_branch_tokens_are_all_repaired(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fimp_tokens_") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            path = app / "lib/main.dart"
            path.write_text(
                "import './old/helper.dart' as a;\n"
                "import 'fallback.dart' if (dart.library.io) './old/helper.dart' as b;\n"
                "export './old/helper.dart' show helper;\n"
                "void main() {}\n"
            )
            (app / "lib/fallback.dart").write_text("void helper() {}\n")
            result = self._run_fimp(app, "--apply", env=self._fake_env(app, self.BROKEN_MAIN))
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(path.read_text().count("'./new/helper.dart'"), 3)
            self.assertNotIn("'./old/helper.dart'", path.read_text())

    def test_relative_imports_work_in_lib_and_test_including_bare_uris(self) -> None:
        for tree in ("lib", "test"):
            for uri in ("old/helper.dart", "./old/helper.dart", "../old/helper.dart"):
                with self.subTest(tree=tree, uri=uri):
                    with tempfile.TemporaryDirectory(prefix="forge_fimp_relative_") as raw:
                        app = self._make_app(Path(raw).resolve())
                        (app / tree / "new").mkdir(parents=True)
                        (app / tree / "new/helper.dart").write_text("void helper() {}\n")
                        (app / tree / "unit").mkdir()
                        path = app / tree / "unit/consumer.dart"
                        path.write_text(f"import '{uri}';\nvoid main() {{ helper(); }}\n")
                        diagnostic = f"{tree}/unit/consumer.dart:1:8: Error: Target of URI doesn't exist: '{uri}'.\n"
                        result = self._run_fimp(app, "--apply", env=self._fake_env(app, diagnostic))
                        self.assertEqual(result.returncode, 0, msg=fmt(result))
                        self.assertIn("import '../new/helper.dart';", path.read_text())
                        self.assertNotIn("infrastructure failure", result.stdout)

    def test_conditional_comparison_strings_are_not_uri_tokens(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fimp_conditional_") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            path = app / "lib/main.dart"
            source = (
                "import './old/helper.dart'\n"
                "    if (dart.library.io == './old/helper.dart') './old/helper.dart' as h;\n"
                "void main() { h.helper(); }\n"
            )
            path.write_text(source)
            result = self._run_fimp(app, "--apply", env=self._fake_env(app, self.BROKEN_MAIN))
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(path.read_text(), source.replace(
                "import './old/helper.dart'", "import './new/helper.dart'"
            ).replace("') './old/helper.dart' as h;", "') './new/helper.dart' as h;"))

    def test_unterminated_directive_is_not_partially_repaired(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fimp_unterminated_") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            path = app / "lib/main.dart"
            source = "import './old/helper.dart'"
            path.write_text(source)
            result = self._run_fimp(app, "--apply", env=self._fake_env(app, self.BROKEN_MAIN))
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(path.read_text(), source)
            self.assertIn("Unsupported directive form", result.stdout)

    def test_raw_uri_literal_and_crlf_are_preserved(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fimp_tokens_") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            path = app / "lib/main.dart"
            path.write_bytes(b"import r'./old/helper.dart' as h;\r\nvoid main() { h.helper(); }\r\n")
            result = self._run_fimp(app, "--apply", env=self._fake_env(app, self.BROKEN_MAIN))
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(path.read_bytes(), b"import r'./new/helper.dart' as h;\r\nvoid main() { h.helper(); }\r\n")

    def test_unresolved_apply_fails_and_preview_remains_advisory(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fimp_unresolved_") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            (app / "lib/new/helper.dart").unlink()
            before = tree_snapshot(app)
            result = self._run_fimp(app, env=self._fake_env(app, self.BROKEN_MAIN))
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("Unresolved", result.stdout)
            self.assertEqual(tree_snapshot(app), before)
            result = self._run_fimp(app, "--apply", env=self._fake_env(app, self.BROKEN_MAIN))
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("Verification FAILED", result.stdout)
            self.assertEqual(tree_snapshot(app), before)

    def test_real_analysis_errors_are_not_reported_as_startup_failures(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fimp_error_") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            result = self._run_fimp(app, env=self._fake_env(
                app, "lib/main.dart:1:1: Error: unrelated syntax error\n1 issue found.\n"))
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("outside supported import repairs", result.stdout)
            self.assertNotIn("infrastructure failure", result.stdout)

    def test_dry_run_is_identical_to_default(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge fimp parent ") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            env = self._fake_env(app, self.BROKEN_MAIN)
            before = (app / "lib/main.dart").read_bytes()
            result = self._run_fimp(app, "--dry-run", env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("+ ./new/helper.dart", result.stdout)
            self.assertIn("Preview only", result.stdout)
            self.assertEqual((app / "lib/main.dart").read_bytes(), before)

    def test_apply_rewrites_only_the_import_directive(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge fimp parent ") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            env = self._fake_env(app, self.BROKEN_MAIN)
            result = self._run_fimp(app, "--apply", env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("Applied:", result.stdout)
            content = (app / "lib/main.dart").read_text()
            self.assertIn("import './new/helper.dart' as h;\n", content)
            self.assertIn("// A comment mentioning './old/helper.dart' must stay.", content)
            self.assertIn('const String decoy = "./old/helper.dart";', content)

    def test_unknown_and_conflicting_flags_fail_without_editing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge fimp parent ") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            env = self._fake_env(app, self.BROKEN_MAIN)
            before = (app / "lib/main.dart").read_bytes()
            for flags in (("--bogus",), ("--apply", "--dry-run"), ("--dry-run", "--apply")):
                with self.subTest(flags=flags):
                    result = self._run_fimp(app, *flags, env=env)
                    self.assertNotEqual(result.returncode, 0, msg=fmt(result))
                    self.assertEqual((app / "lib/main.dart").read_bytes(), before)

    def test_lib_import_is_never_repaired_into_test(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge fimp parent ") as raw:
            app = self._make_app(Path(raw).resolve())
            (app / "test" / "helper").mkdir(parents=True)
            (app / "test" / "helper" / "helper.dart").write_text("void h() {}\n")
            (app / "lib" / "main.dart").write_text(
                "import './helper/helper.dart';\nvoid main() {}\n"
            )
            broken = (
                "Analyzing fimp_app...\n\n"
                "lib/main.dart:1:8: Error: Target of URI doesn't exist: './helper/helper.dart'.\n"
                "import './helper/helper.dart';\n"
                "       ^^^^^^^^^^^^^^^^^^\n"
                "1 issue found.\n"
            )
            env = self._fake_env(app, broken)
            before = (app / "lib/main.dart").read_bytes()
            result = self._run_fimp(app, "--apply", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("Unresolved", result.stdout)
            self.assertIn("not found in lib/", result.stdout)
            self.assertEqual((app / "lib/main.dart").read_bytes(), before)

    def test_test_to_test_repair_produces_relative_import(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge fimp parent ") as raw:
            app = self._make_app(Path(raw).resolve())
            (app / "test" / "support").mkdir(parents=True)
            (app / "test" / "support" / "fake_repo.dart").write_text("class FakeRepo {}\n")
            (app / "test" / "unit").mkdir()
            (app / "test" / "unit" / "thing_test.dart").write_text(
                "import 'package:fimp_app/support/fake_repo.dart';\nvoid main() {}\n"
            )
            broken = (
                "Analyzing fimp_app...\n\n"
                "test/unit/thing_test.dart:1:8: Error: Target of URI doesn't exist: "
                "'package:fimp_app/support/fake_repo.dart'.\n"
                "import 'package:fimp_app/support/fake_repo.dart';\n"
                "       ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\n"
                "1 issue found.\n"
            )
            env = self._fake_env(app, broken)
            result = self._run_fimp(app, "--apply", env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("+ ../support/fake_repo.dart", result.stdout)
            content = (app / "test/unit/thing_test.dart").read_text()
            self.assertIn("import '../support/fake_repo.dart';", content)
            self.assertNotIn("package:", content)

    def test_test_to_lib_repair_produces_package_import(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge fimp parent ") as raw:
            app = self._make_app(Path(raw).resolve())
            (app / "lib" / "widgets").mkdir(parents=True)
            (app / "lib" / "widgets" / "button.dart").write_text("class Button {}\n")
            (app / "test").mkdir()
            (app / "test" / "button_test.dart").write_text(
                "import 'package:fimp_app/old/button.dart';\nvoid main() {}\n"
            )
            broken = (
                "Analyzing fimp_app...\n\n"
                "test/button_test.dart:1:8: Error: Target of URI doesn't exist: "
                "'package:fimp_app/old/button.dart'.\n"
                "import 'package:fimp_app/old/button.dart';\n"
                "       ^^^^^^^^^^^^^^^^^^\n"
                "1 issue found.\n"
            )
            env = self._fake_env(app, broken)
            result = self._run_fimp(app, "--apply", env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("+ package:fimp_app/widgets/button.dart", result.stdout)
            self.assertIn("import 'package:fimp_app/widgets/button.dart';",
                          (app / "test/button_test.dart").read_text())

    def test_ambiguous_basename_is_skipped_without_editing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge fimp parent ") as raw:
            app = self._make_app(Path(raw).resolve())
            (app / "lib" / "a").mkdir()
            (app / "lib" / "b").mkdir()
            (app / "lib" / "a" / "dup.dart").write_text("A\n")
            (app / "lib" / "b" / "dup.dart").write_text("B\n")
            (app / "lib" / "main.dart").write_text(
                "import './a/dup.dart';\nvoid main() {}\n"
            )
            broken = (
                "Analyzing fimp_app...\n\n"
                "lib/main.dart:1:8: Error: Target of URI doesn't exist: './a/dup.dart'.\n"
                "import './a/dup.dart';\n"
                "       ^^^^^^^^^^^^^^\n"
                "1 issue found.\n"
            )
            env = self._fake_env(app, broken)
            before = (app / "lib/main.dart").read_bytes()
            result = self._run_fimp(app, "--apply", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("Ambiguous", result.stdout)
            self.assertIn("lib/a/dup.dart", result.stdout)
            self.assertIn("lib/b/dup.dart", result.stdout)
            self.assertEqual((app / "lib/main.dart").read_bytes(), before)

    def test_parent_paths_with_spaces_work(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge fimp parent ") as raw:
            parent = Path(raw).resolve() / "parent dir with spaces"
            parent.mkdir()
            app = self._app_with_moved_helper(parent)
            env = self._fake_env(app, self.BROKEN_MAIN)
            result = self._run_fimp(app, "--apply", env=env)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("import './new/helper.dart' as h;",
                          (app / "lib/main.dart").read_text())

    def test_analyzer_startup_failure_is_not_nothing_to_repair(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge fimp parent ") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            env = self._fake_env(
                app, "flutter: command failed to start: crash", first_status=64
            )
            before = (app / "lib/main.dart").read_bytes()
            result = self._run_fimp(app, env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("infrastructure failure", result.stdout + result.stderr)
            self.assertNotIn("Nothing to repair", result.stdout)
            self.assertEqual((app / "lib/main.dart").read_bytes(), before)

    def test_verification_failure_is_reported_and_edits_retained(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge fimp parent ") as raw:
            app = self._app_with_moved_helper(Path(raw).resolve())
            env = self._fake_env(
                app, self.BROKEN_MAIN,
                second_output="lib/main.dart:9:7: Error: getter not found\n1 issue found.",
                second_status=1,
            )
            result = self._run_fimp(app, "--apply", env=env)
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            combined = result.stdout + result.stderr
            self.assertIn("Verification FAILED", combined)
            self.assertIn("RETAINED", combined)
            self.assertNotIn("passes after repair", combined)
            # The applied edit is kept (no rollback).
            self.assertIn("import './new/helper.dart' as h;",
                          (app / "lib/main.dart").read_text())


class TestShippedToolingAllowlist(unittest.TestCase):
    """Generated apps ship EXACTLY the allowlisted scripts — no more.

    The generator copies only `shippedScripts` from create_project.dart;
    template-maintenance and personal tooling never reach an app.
    """

    ALLOWED_SCRIPTS = {
        "fverify.sh",
        "fgen.sh",
        "fstr.sh",
        "fl10n.sh",
        "farb.sh",
        "fanal.sh",
        "fimp.sh",
        "fdead.sh",
        "fcheck.sh",
        "fclean.sh",
        "fmap.sh",
        "fcodegen.sh",
        "fout.sh",
        "flayout.sh",
        "ftest.sh",
        "fqueue.sh",
        "fguard.sh",
        "sync_skills.sh",
        "fimp.py",
        "farb.py",
        "fclean.py",
        "fdeps.py",
        "flayout.py",
        "fdart.dart",
        "render_feature.py",
        "fwire.py",
        "feature_templates",
        "internal",
    }
    FORBIDDEN = {
        "verify_template.sh",  # template maintenance
        "fbuild.sh",  # personal
        "pre_script_claude.sh",  # personal
        "flutter_analyze_interceptor.py",  # retired
    }

    def _generate_fast_app(self, workdir: Path, name: str = "ship_app", generator: Path = GENERATOR) -> Path:
        env, _ = fake_tool_env(workdir)
        result = run_generator(["--no-open", name], cwd=workdir, env=env, generator=generator)
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        return workdir / name

    def test_generated_app_ships_exactly_the_allowlist(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_ship_") as raw:
            workdir = Path(raw).resolve()
            app = self._generate_fast_app(workdir)
            shipped = {path.name for path in (app / "scripts").iterdir()}
            self.assertEqual(shipped, self.ALLOWED_SCRIPTS)
            # The whole scripts/ tree (feature_templates/ included) matches the
            # allowlist plus shippedScriptAssets, so a template that is not
            # distributed fails here instead of in a user's fgen run.
            assets = re.search(
                r"shippedScriptAssets\s*=\s*<String>\[(.*?)\];",
                (REPO_ROOT / "create_project.dart").read_text(),
                re.S,
            )
            self.assertIsNotNone(assets)
            declared = set(re.findall(r"'(scripts/[^']+)'", assets.group(1)))
            expected = {f"scripts/{name}" for name in self.ALLOWED_SCRIPTS if name not in ("feature_templates", "internal")} | declared
            tree = {
                path.relative_to(app).as_posix()
                for path in (app / "scripts").rglob("*")
                if path.is_file() and "__pycache__" not in path.parts and path.name != ".DS_Store"
            }
            self.assertEqual(tree, expected)
            repo_templates = {
                path.relative_to(REPO_ROOT).as_posix()
                for path in (REPO_ROOT / "scripts" / "feature_templates").glob("*.tpl")
            }
            self.assertLessEqual(repo_templates, tree, "every feature template must ship")
            self.assertFalse((app / "tools").exists(), "test_template.py never ships")
            self.assertEqual(
                (app / "build.yaml").read_text(),
                (REPO_ROOT / "build.yaml").read_text(),
                "build.yaml (codegen scope) ships verbatim",
            )
            self.assertFalse(
                (app / "test" / "architecture_checker_test.dart").exists(),
                "checker self-tests stay in the template (tools/checker_tests/)",
            )

    def test_generated_app_records_its_template_commit(self) -> None:
        """The upgrade skill's merge base: .flutterforge.json names HEAD."""
        with tempfile.TemporaryDirectory(prefix="forge_stamp_") as raw:
            app = self._generate_fast_app(Path(raw).resolve(), name="stamp_app")
            stamp = json.loads((app / ".flutterforge.json").read_text())
            head = run_command(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT).stdout.strip()
            self.assertEqual(stamp["templateCommit"], head)
            self.assertIsInstance(stamp["templateDirty"], bool)

    def test_generated_scripts_are_executable(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_ship_") as raw:
            workdir = Path(raw).resolve()
            app = self._generate_fast_app(workdir)
            for name in self.ALLOWED_SCRIPTS:
                if not name.endswith('.sh'):
                    continue
                with self.subTest(script=name):
                    self.assertTrue(os.access(app / "scripts" / name, os.X_OK))

    def test_new_script_in_template_does_not_automatically_ship(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_ship_") as raw:
            workdir = Path(raw).resolve()
            template = workdir / "template"
            shutil.copytree(REPO_ROOT, template, ignore=shutil.ignore_patterns(".git", ".dart_tool", "__pycache__"))
            probe = template / "scripts" / "zzz_probe_do_not_ship.sh"
            probe.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
            app = self._generate_fast_app(workdir, generator=template / "create_project.dart")
            self.assertFalse((app / "scripts" / probe.name).exists())
            self.assertEqual({path.name for path in (app / "scripts").iterdir()}, self.ALLOWED_SCRIPTS)

    def test_missing_required_script_fails_before_flutter_runs(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_ship_") as raw:
            workdir = Path(raw).resolve()
            template = workdir / "template"
            shutil.copytree(REPO_ROOT, template, ignore=shutil.ignore_patterns(".git", ".dart_tool", "__pycache__"))
            (template / "scripts/fverify.sh").unlink()
            env, log = fake_tool_env(workdir, flutter_fail=True)
            result = run_generator(["--no-open", "my_app"], cwd=workdir, env=env, generator=template / "create_project.dart")
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("Required template entry is missing", result.stderr)
            self.assertEqual(read_invocations(log), [], "flutter must not be invoked")

    def test_missing_support_assets_fail_before_flutter_runs(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_ship_") as raw:
            workdir = Path(raw).resolve()
            template = workdir / "template"
            shutil.copytree(REPO_ROOT, template, ignore=shutil.ignore_patterns(".git", ".dart_tool", "__pycache__"))
            for relative in ("scripts/fimp.py", "scripts/feature_templates/cubit.dart.tpl"):
                with self.subTest(asset=relative):
                    path = template / relative
                    saved = path.read_bytes()
                    path.unlink()
                    env, log = fake_tool_env(workdir)
                    result = run_generator(["--no-open", "my_app"], cwd=workdir, env=env, generator=template / "create_project.dart")
                    self.assertNotEqual(result.returncode, 0, msg=fmt(result))
                    self.assertEqual(read_invocations(log), [])
                    path.write_bytes(saved)

    def test_generated_app_has_standalone_ci_workflow(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_ship_") as raw:
            workdir = Path(raw).resolve()
            app = self._generate_fast_app(workdir)
            workflow = app / ".github" / "workflows" / "flutter-ci.yml"
            self.assertTrue(workflow.exists(), "the app CI workflow must ship")
            text = workflow.read_text()
            # Generation precedes verification.
            commands = [line.strip() for line in text.splitlines() if line.strip().startswith('run:')]
            gen_position = commands.index('run: dart run build_runner build --delete-conflicting-outputs')
            l10n_position = commands.index('run: flutter gen-l10n')
            verify_position = commands.index('run: bash scripts/fverify.sh')
            self.assertLess(l10n_position, verify_position)
            # uv is installed before verification: without it the ARB gate
            # cannot run (fverify fails on CI rather than skip it).
            lines = text.splitlines()
            uv_line = next(i for i, line in enumerate(lines) if "astral-sh/setup-uv@" in line)
            verify_line = next(i for i, line in enumerate(lines) if "run: bash scripts/fverify.sh" in line)
            self.assertLess(uv_line, verify_line)
            self.assertLess(gen_position, verify_position)
            # No references to the FlutterForge root harness.
            self.assertNotIn("verify_template", text)
            self.assertNotIn("test_template", text)
            # Read-only, bounded, superseded runs cancelled.
            self.assertIn("contents: read", text)
            self.assertIn("timeout-minutes", text)
            self.assertIn("cancel-in-progress", text)
            # The repository's own template workflow is NOT copied.
            self.assertFalse(
                (app / ".github" / "workflows" / "template-verification.yml").exists()
            )


class TestFverifyGate(unittest.TestCase):
    """fverify.sh: non-mutating by default, opt-in --fix preparation, quiet
    test reporter, and plain (colour-free) output when captured."""

    # Only the Dart source roots that exist (here lib/ and test/): never `.`,
    # which would walk build/ (SPM checkouts, vendored plugin code).
    FORMAT_CHECK = ["format", "--output=none", "--set-exit-if-changed", "lib", "test"]

    def _run(
        self, args: list[str], *, flutter_fail: bool = False, dart_fail: bool = False,
        fix_preview: str | None = None,
    ) -> tuple[subprocess.CompletedProcess, list[list[str]]]:
        with tempfile.TemporaryDirectory(prefix="forge_fverify_") as raw:
            root = Path(raw).resolve()
            app = make_fake_app(root)
            (app / "test").mkdir()
            (app / "build" / "ios" / "SourcePackages").mkdir(parents=True)
            env, log = fake_tool_env(root, flutter_fail=flutter_fail, dart_fail=dart_fail)
            if fix_preview is not None:
                env["FORGE_FAKE_FIX_PREVIEW"] = fix_preview
            result = subprocess.run(
                [SYSTEM_BASH, str(REPO_ROOT / "scripts" / "fverify.sh"), *args],
                cwd=str(app),
                env=env,
                capture_output=True,
                text=True,
                timeout=COMMAND_TIMEOUT,
            )
            return result, read_invocations(log)

    def test_default_run_is_non_mutating_and_quiet(self) -> None:
        result, calls = self._run([])
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertEqual(
            calls,
            [
                self.FORMAT_CHECK,
                ["analyze", "--no-pub"],
                ["test", "--concurrency=4", "--reporter", "failures-only"],
            ],
        )
        self.assertNotIn("\x1b[", result.stdout + result.stderr)

    def test_changed_is_refused(self) -> None:
        for arg in ("--changed", "--changed=main"):
            result, calls = self._run([arg])
            self.assertEqual(result.returncode, 2, msg=fmt(result))
            self.assertIn("fverify always runs the full gate", result.stderr)
            self.assertEqual(calls, [])

    def test_ci_without_uv_fails_the_arb_gate(self) -> None:
        # Locally a missing uv only skips the ARB gate with a notice; on CI
        # that skip would let unchecked translations pass.
        with tempfile.TemporaryDirectory(prefix="forge_fverify_") as raw:
            root = Path(raw).resolve()
            app = make_fake_app(root)
            (app / "test").mkdir()
            (app / "l10n.yaml").write_text("arb-dir: lib/core/l10n\n")
            env, _ = fake_tool_env(root)
            env["PATH"] = os.pathsep.join([str(root / "fakebin"), "/usr/bin", "/bin", "/usr/sbin", "/sbin"])
            run = lambda **extra: subprocess.run(
                [SYSTEM_BASH, str(REPO_ROOT / "scripts" / "fverify.sh")], cwd=str(app),
                env={**env, **extra}, capture_output=True, text=True, timeout=COMMAND_TIMEOUT,
            )
            local = run()
            self.assertEqual(local.returncode, 0, msg=fmt(local))
            self.assertIn("ARB gate skipped", local.stdout)
            ci = run(CI="true")
            self.assertNotEqual(ci.returncode, 0, msg=fmt(ci))
            self.assertIn("uv not found", ci.stdout + ci.stderr)

    def test_fix_prepares_then_runs_the_same_gate(self) -> None:
        result, calls = self._run(["--fix"])
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertEqual(
            calls,
            [
                ["fix", "--dry-run"],
                ["fix", "--apply"],
                ["format", "lib", "test"],
                self.FORMAT_CHECK,
                ["analyze", "--no-pub"],
                ["test", "--concurrency=4", "--reporter", "failures-only"],
            ],
        )

    def test_fix_refuses_a_sweeping_dart_fix_migration(self) -> None:
        result, calls = self._run(["--fix"], fix_preview="1312 proposed fixes in 218 files.")
        self.assertNotEqual(result.returncode, 0, msg=fmt(result))
        self.assertEqual(calls, [["fix", "--dry-run"]])
        self.assertIn("218 files", result.stdout)

    def test_fix_with_nothing_to_fix_skips_apply(self) -> None:
        result, calls = self._run(["--fix"], fix_preview="Nothing to fix!")
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertEqual(calls[:2], [["fix", "--dry-run"], ["format", "lib", "test"]])

    def test_explicit_reporter_and_extra_arguments_are_forwarded(self) -> None:
        result, calls = self._run(["-r", "expanded", "--fix", "--coverage"])
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertEqual(calls[-1], ["test", "--concurrency=4", "-r", "expanded", "--coverage"])

    def test_format_failure_still_reports_analysis_and_tests(self) -> None:
        result, calls = self._run([], dart_fail=True)
        self.assertNotEqual(result.returncode, 0, msg=fmt(result))
        self.assertEqual([call[0] for call in calls], ["format", "analyze", "test"])

    def test_analysis_failure_stops_before_tests(self) -> None:
        result, calls = self._run([], flutter_fail=True)
        self.assertNotEqual(result.returncode, 0, msg=fmt(result))
        self.assertEqual([call[0] for call in calls], ["format", "analyze"])

    def test_analysis_failure_explains_a_missing_generated_part(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fverify_") as raw:
            root = Path(raw).resolve()
            app = make_fake_app(root)
            (app / "lib" / "odd.dart").write_text("part 'odd.freezed.dart';\n")
            env, _ = fake_tool_env(root, flutter_fail=True)
            result = subprocess.run(
            [SYSTEM_BASH, str(REPO_ROOT / "scripts/fverify.sh")], cwd=app, env=env,
            capture_output=True, text=True, timeout=COMMAND_TIMEOUT,
        )
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("missing generated part: lib/odd.dart -> odd.freezed.dart", result.stdout)
            self.assertIn("build.yaml", result.stdout)


class TestCommitGuard(unittest.TestCase):
    """fguard.sh: a pre-commit hook refuses app code without a green fverify."""

    def setUp(self) -> None:
        raw = tempfile.TemporaryDirectory(prefix="forge_guard_")
        self.addCleanup(raw.cleanup)
        self.root = Path(raw.name).resolve()
        self.app = make_fake_app(self.root)
        (self.app / "scripts").mkdir(exist_ok=True)
        for name in ("fverify.sh", "ftest.sh", "fqueue.sh", "fguard.sh"):
            shutil.copy2(REPO_ROOT / "scripts" / name, self.app / "scripts" / name)
        (self.app / "lib" / "a.dart").write_text("// a\n")
        (self.app / "lib" / "b.dart").write_text("// b\n")
        (self.app / ".gitignore").write_text(".dart_tool/\n")
        self.env, _ = fake_tool_env(self.root)
        # Isolated from the developer's git config and from CI=true.
        self.env.pop("CI", None)
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        self._git("init", "-q")
        self._git("config", "user.name", "t")
        self._git("config", "user.email", "t@example.com")

    def _git(self, *args: str, cwd: Path | None = None, ok: bool = True) -> subprocess.CompletedProcess:
        result = subprocess.run(
            ["git", *args], cwd=cwd or self.app, env=self.env,
            capture_output=True, text=True, timeout=COMMAND_TIMEOUT,
        )
        self.assertEqual(result.returncode == 0, ok, msg=fmt(result))
        return result

    def _verify(self, *args: str) -> subprocess.CompletedProcess:
        result = subprocess.run(
            [SYSTEM_BASH, "scripts/fverify.sh", *args], cwd=self.app, env=self.env,
            capture_output=True, text=True, timeout=COMMAND_TIMEOUT,
        )
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        return result

    def test_code_needs_a_green_run_and_verified_work_can_be_split(self) -> None:
        self._verify()
        self._git("add", "lib/a.dart")
        self._git("commit", "-qm", "first half")
        self._git("add", "-A")
        self._git("commit", "-qm", "second half")
        (self.app / "lib" / "a.dart").write_text("// changed\n")
        refused = self._git("commit", "-qam", "unverified", ok=False)
        self.assertIn("fverify.sh --fix", refused.stderr)
        self._verify("-r", "expanded")
        self._git("commit", "-qam", "verified")
        (self.app / "lib" / "a.dart").unlink()
        self._git("commit", "-qam", "unverified deletion", ok=False)

    def test_partially_staged_file_warns_but_commits(self) -> None:
        # The verified state is the working tree: a file staged only in part
        # is committed in a version fverify never checked.
        self._verify()
        self._git("add", "-A")
        self._git("commit", "-qm", "base")
        (self.app / "lib" / "a.dart").write_text("// staged half\n")
        self._git("add", "lib/a.dart")
        (self.app / "lib" / "a.dart").write_text("// staged half\n// unstaged half\n")
        self._verify()
        partial = self._git("commit", "-qm", "partial")
        self.assertIn("staged only in part", partial.stderr)
        self.assertIn("lib/a.dart", partial.stderr)
        self._git("add", "-A")
        whole = self._git("commit", "-qm", "whole")
        self.assertNotIn("staged only in part", whole.stderr)

    def test_narrowed_run_is_not_recorded(self) -> None:
        self._verify("--name", "one")
        self._git("add", "-A")
        self._git("commit", "-qm", "x", ok=False)

    def test_docs_and_version_bumps_pass_without_a_run(self) -> None:
        self._verify()
        self._git("add", "-A")
        self._git("commit", "-qm", "base")
        (self.app / "lib" / "a.dart").write_text("// unrelated work in progress\n")
        (self.app / "pubspec.yaml").write_text("name: x\nversion: 2.0.0\n")
        (self.app / "lib" / "README.md").write_text("doc\n")
        self._git("add", "pubspec.yaml", "lib/README.md")
        self._git("commit", "-qm", "bump")

    def test_verified_code_can_be_committed_from_another_worktree(self) -> None:
        self._verify()
        self._git("add", "-A")
        self._git("commit", "-qm", "base")
        other = self.root / "other"
        self._git("worktree", "add", "-q", str(other))
        (other / "lib" / "a.dart").write_text("// from elsewhere\n")
        self._git("commit", "-qam", "unverified", cwd=other, ok=False)
        (self.app / "lib" / "a.dart").write_text("// from elsewhere\n")
        self._verify()
        self._git("commit", "-qam", "verified", cwd=other)

    def test_existing_hook_is_kept_and_opt_out_works(self) -> None:
        hook = self.app / ".git" / "hooks" / "pre-commit"
        hook.parent.mkdir(exist_ok=True)
        hook.write_text("#!/bin/sh\nexit 0\n")
        self.assertIn("manages its own git hooks", self._verify().stdout)
        self.assertEqual(hook.read_text(), "#!/bin/sh\nexit 0\n")
        hook.unlink()
        self._git("config", "flutterforge.commitguard", "false")
        self._verify()
        self.assertFalse(hook.exists())


class TestTestQueue(unittest.TestCase):
    """ftest.sh / fverify.sh share a machine-wide queue (scripts/fqueue.sh):
    concurrent runs take turns, a dead holder's slot is reclaimed, failures
    propagate, and FORGE_QUEUE=0 bypasses it. Runs under the system Bash."""

    FAKE_FLUTTER = (
        "#!/bin/bash\n"
        "echo \"start $FAKE_ID\" >> \"$FAKE_LOG\"\n"
        "sleep 1\n"
        "echo \"end $FAKE_ID\" >> \"$FAKE_LOG\"\n"
        "exit \"${FAKE_EXIT:-0}\"\n"
    )

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="forge-queue-test-")
        root = Path(self.tmp.name)
        self.app = root / "app"
        (self.app / "scripts").mkdir(parents=True)
        (self.app / "pubspec.yaml").write_text("name: queue_app\n")
        for name in ("ftest.sh", "fqueue.sh"):
            shutil.copy(REPO_ROOT / "scripts" / name, self.app / "scripts" / name)
        bin_dir = root / "bin"
        bin_dir.mkdir()
        flutter = bin_dir / "flutter"
        flutter.write_text(self.FAKE_FLUTTER)
        flutter.chmod(0o755)
        self.queue = root / "queue"
        self.log = root / "log"
        self.log.touch()
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "FORGE_QUEUE_DIR": str(self.queue),
            "FAKE_LOG": str(self.log),
        }
        self.env.pop("FQUEUE_HELD", None)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _start(self, fake_id: str, **extra: str) -> subprocess.Popen:
        return subprocess.Popen(
            [SYSTEM_BASH, "scripts/ftest.sh"],
            cwd=self.app,
            env={**self.env, "FAKE_ID": fake_id, **extra},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    def _events(self) -> list[str]:
        return self.log.read_text().split("\n")[:-1]

    def test_concurrent_runs_take_turns(self) -> None:
        first = self._start("A")
        import time

        time.sleep(0.4)
        second = self._start("B")
        out_b, _ = second.communicate(timeout=60)
        first.communicate(timeout=60)
        self.assertEqual(self._events(), ["start A", "end A", "start B", "end B"])
        self.assertIn("waiting for a free slot", out_b)
        self.assertEqual(list(self.queue.iterdir()), [], "slot released")

    def test_two_slots_allow_two_concurrent_runs(self) -> None:
        runs = [self._start(i, FORGE_QUEUE_SLOTS="2") for i in ("A", "B")]
        for run in runs:
            run.communicate(timeout=60)
        self.assertEqual(sorted(self._events()[:2]), ["start A", "start B"])

    def test_dead_holder_slot_is_reclaimed(self) -> None:
        slot = self.queue / "heavy-slot-0"
        slot.mkdir(parents=True)
        (slot / "owner").write_text("999999\n/elsewhere\nghost\n")
        result = self._start("C")
        out, _ = result.communicate(timeout=60)
        self.assertEqual(result.returncode, 0, msg=out)
        self.assertEqual(self._events(), ["start C", "end C"])

    def test_failure_propagates_and_releases(self) -> None:
        result = self._start("D", FAKE_EXIT="7")
        result.communicate(timeout=60)
        self.assertEqual(result.returncode, 7)
        self.assertEqual(list(self.queue.iterdir()), [])

    def test_slowest_prints_a_timing_summary_and_keeps_the_exit_code(self) -> None:
        if shutil.which("uv") is None:
            self.skipTest("uv not on PATH")
        events = [
            {"type": "suite", "suite": {"id": 0, "path": "test/a_test.dart"}},
            {"type": "testStart", "test": {"id": 1, "suiteID": 0, "name": "loading test/a_test.dart"}, "time": 0},
            {"type": "testDone", "testID": 1, "time": 3000},
            {"type": "testStart", "test": {"id": 2, "suiteID": 0, "name": "slow one"}, "time": 3000},
            {"type": "testDone", "testID": 2, "time": 5500},
            {"type": "testStart", "test": {"id": 3, "suiteID": 0, "name": "fast one"}, "time": 5500},
            {"type": "testDone", "testID": 3, "time": 5600},
        ]
        canned = Path(self.tmp.name) / "events.jsonl"
        canned.write_text("".join(json.dumps(event) + "\n" for event in events))
        fake = Path(self.tmp.name) / "bin" / "flutter"
        fake.write_text(
            "#!/bin/bash\n"
            "for arg in \"$@\"; do case \"$arg\" in json:*) cp \"$CANNED\" \"${arg#json:}\" ;; esac; done\n"
            "exit 3\n"
        )
        result = subprocess.run(
            [SYSTEM_BASH, "scripts/ftest.sh", "--slowest=1"],
            cwd=self.app, env={**self.env, "CANNED": str(canned)},
            capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(result.returncode, 3, msg=fmt(result))
        self.assertIn("5.60s  test/a_test.dart", result.stdout)
        self.assertIn("2.50s  test/a_test.dart: slow one", result.stdout)
        self.assertNotIn("fast one", result.stdout)
        self.assertEqual(list(self.queue.iterdir()), [])

    def test_slowest_rejects_a_bad_count(self) -> None:
        result = self._start("Z")
        result.communicate(timeout=60)
        bad = subprocess.run(
            [SYSTEM_BASH, "scripts/ftest.sh", "--slowest=abc"],
            cwd=self.app, env=self.env, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(bad.returncode, 2)
        self.assertIn("positive number", bad.stderr)

    def test_queue_can_be_disabled(self) -> None:
        slot = self.queue / "heavy-slot-0"
        slot.mkdir(parents=True)
        (slot / "owner").write_text(f"{os.getpid()}\n/busy\nholder\n")
        result = self._start("E", FORGE_QUEUE="0")
        out, _ = result.communicate(timeout=60)
        self.assertEqual(result.returncode, 0, msg=out)
        self.assertEqual(self._events(), ["start E", "end E"])


class TestFtestRuns(unittest.TestCase):
    """ftest.sh run shapes (fake flutter records its arguments): scoped runs
    take the light lane with -j2; full runs compile one aggregated entrypoint,
    keep golden/annotated files standalone, skip an unchanged architecture
    gate; compile errors print once; a holder killed while its command still
    runs keeps the slot."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="forge-ftest-")
        root = Path(self.tmp.name)
        self.app = root / "app"
        for rel in ("scripts", "lib", "test/features/a", "test/core"):
            (self.app / rel).mkdir(parents=True)
        (self.app / "pubspec.yaml").write_text("name: run_app\n")
        (self.app / "lib" / "a.dart").write_text("int a = 1;\n")
        for name in ("ftest.sh", "fqueue.sh"):
            shutil.copy(REPO_ROOT / "scripts" / name, self.app / "scripts" / name)
        (self.app / "test" / "flutter_test_config.dart").write_text("// config\n")
        (self.app / "test" / "architecture_test.dart").write_text("void main() {}\n")
        (self.app / "test" / "features" / "a" / "a_flow_test.dart").write_text("void main() {}\n")
        (self.app / "test" / "core" / "golden_test.dart").write_text(
            "void main() { matchesGoldenFile('x.png'); }\n"
        )
        (self.app / "test" / "core" / "args_test.dart").write_text("void main(List<String> a) {}\n")
        (self.app / "test" / "core" / "boot_test.dart").write_text("// ftest:isolate\nvoid main() {}\n")
        (self.app / "test" / "goldens" / "support").mkdir(parents=True)
        (self.app / "test" / "goldens" / "support" / "golden_harness.dart").write_text(
            "void shot() { matchesGoldenFile('x.png'); }\n"
        )
        (self.app / "test" / "goldens" / "card_golden_test.dart").write_text(
            "import 'support/golden_harness.dart';\nvoid main() { shot(); }\n"
        )
        bin_dir = root / "bin"
        bin_dir.mkdir()
        self.calls = root / "calls"
        flutter = bin_dir / "flutter"
        flutter.write_text(
            "#!/bin/bash\n"
            "echo \"$*\" >> \"$CALLS\"\n"
            "if [ -n \"${FAKE_OUTPUT:-}\" ]; then cat \"$FAKE_OUTPUT\"; fi\n"
            "sleep \"${FAKE_SLEEP:-0}\"\n"
            "exit \"${FAKE_EXIT:-0}\"\n"
        )
        flutter.chmod(0o755)
        self.queue = root / "queue"
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "FORGE_QUEUE_DIR": str(self.queue),
            "CALLS": str(self.calls),
        }
        for key in ("FQUEUE_HELD", "CI", "FORGE_ARCH_ALWAYS", "FORGE_TEST_AGGREGATE", "FORGE_TEST_CONCURRENCY"):
            self.env.pop(key, None)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _ftest(self, *args: str, **extra: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [SYSTEM_BASH, "scripts/ftest.sh", *args], cwd=self.app,
            env={**self.env, **extra}, capture_output=True, text=True, timeout=120,
        )

    def _last_call(self) -> list[str]:
        return self.calls.read_text().splitlines()[-1].split()

    def test_scoped_run_uses_the_light_lane_without_aggregation(self) -> None:
        result = self._ftest("test/features/a")
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertEqual(
            self._last_call(),
            ["test", "--concurrency=2", "--reporter", "failures-only", "test/features/a"],
        )

    def test_full_run_aggregates_and_skips_an_unchanged_architecture_gate(self) -> None:
        first = self._ftest()
        self.assertEqual(first.returncode, 0, msg=fmt(first))
        call = self._last_call()
        self.assertEqual(call[:4], ["test", "--concurrency=4", "--reporter", "failures-only"])
        self.assertEqual(
            sorted(call[4:]),
            sorted([
                ".dart_tool/flutterforge/shard_0_test.dart",
                "test/core/args_test.dart",
                "test/core/golden_test.dart",
                "test/core/boot_test.dart",
                "test/goldens/card_golden_test.dart",
                "test/architecture_test.dart",
            ]),
        )
        entry = (self.app / ".dart_tool" / "flutterforge" / "shard_0_test.dart").read_text()
        self.assertIn("import '../../test/features/a/a_flow_test.dart' as t0;", entry)
        self.assertIn("forge_config.testExecutable(_all)", entry)
        self.assertNotIn("golden_test", entry)

        second = self._ftest()
        self.assertIn("architecture gate", second.stdout)
        self.assertNotIn("test/architecture_test.dart", self._last_call())

        (self.app / "lib" / "a.dart").write_text("int a = 2;\n")
        self._ftest()
        self.assertIn("test/architecture_test.dart", self._last_call())

    def test_failed_run_never_stamps_the_architecture_gate(self) -> None:
        self._ftest(FAKE_EXIT="1")
        self._ftest()
        self.assertIn("test/architecture_test.dart", self._last_call())

    def test_ci_always_runs_the_architecture_gate(self) -> None:
        self._ftest()
        self._ftest(CI="true")
        self.assertIn("test/architecture_test.dart", self._last_call())

    def test_filtered_full_run_never_stamps_the_architecture_gate(self) -> None:
        # --name narrows a full run: the architecture test is a target but may
        # be filtered out, so a green exit proves nothing about it.
        filtered = self._ftest("--name", "renders the loaded data")
        self.assertEqual(filtered.returncode, 0, msg=fmt(filtered))
        self.assertFalse((self.app / ".dart_tool" / "flutterforge" / "architecture.stamp").exists())
        self._ftest()
        self.assertIn("test/architecture_test.dart", self._last_call())

    def test_old_format_stamp_forces_the_architecture_gate(self) -> None:
        # Stamps written before the filtered-run fix may be wrong: the stamp
        # format changed, so the first run after the upgrade runs the gate.
        self._ftest()
        stamp = self.app / ".dart_tool" / "flutterforge" / "architecture.stamp"
        stamp.write_text(stamp.read_text().removeprefix("v2 "))
        self._ftest()
        self.assertIn("test/architecture_test.dart", self._last_call())

    def test_future_returning_main_runs_in_its_own_isolate(self) -> None:
        # The shard calls main() without awaiting it: a main that awaits before
        # declaring tests would declare them after the run started.
        files = {
            "async_test.dart": "Future<void> main() async {}\n",
            "split_test.dart": "Future<void>\nmain() async {\n}\n",
            "arrow_test.dart": "Future<void> main() => Future<void>.value();\n",
        }
        for name, body in files.items():
            (self.app / "test" / "core" / name).write_text(body)
        result = self._ftest()
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        entry = "".join(
            shard.read_text() for shard in (self.app / ".dart_tool" / "flutterforge").glob("shard_*_test.dart")
        )
        call = self._last_call()
        for name in files:
            self.assertNotIn(name, entry)
            self.assertIn(f"test/core/{name}", call)

    def test_aggregation_can_be_disabled(self) -> None:
        self._ftest(FORGE_TEST_AGGREGATE="0")
        self.assertEqual(self._last_call(), ["test", "--concurrency=4", "--reporter", "failures-only"])

    def test_compile_errors_print_once_without_tool_frames(self) -> None:
        output = Path(self.tmp.name) / "out.txt"
        root = str(self.app.resolve())  # flutter prints physical paths
        block = (
            f"{root}/lib/a.dart:1:5: Error: Expected ';' after this.\n"
            "int a = 1\n"
            "    ^\n"
            "#0 main (package:flutter_tools/src/test/runner.dart:12:3)\n"
            "#1 x (dart:async/zone.dart:1:1)\n"
        )
        output.write_text(block * 5)
        result = self._ftest("test/features/a", FAKE_OUTPUT=str(output), FAKE_EXIT="1")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.count("Error: Expected"), 1, msg=result.stdout)
        self.assertIn("lib/a.dart:1:5", result.stdout)
        self.assertNotIn(root, result.stdout)
        self.assertNotIn("flutter_tools", result.stdout)
        self.assertIn("4 repeated compile error(s) omitted", result.stdout)

    def test_light_run_does_not_wait_behind_a_heavy_run(self) -> None:
        slot = self.queue / "heavy-slot-0"
        slot.mkdir(parents=True)
        (slot / "owner").write_text(f"{os.getpid()}\n/busy\nholder\n")
        result = self._ftest("test/features/a")
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertNotIn("waiting", result.stdout)

    def test_slot_survives_its_killed_holder_while_the_command_runs(self) -> None:
        import signal
        import time

        holder = subprocess.Popen(
            [SYSTEM_BASH, "scripts/ftest.sh", "test/features/a"], cwd=self.app,
            env={**self.env, "FAKE_SLEEP": "6"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        slot = self.queue / "light-slot-0"
        deadline = time.time() + 20
        while not (slot / "child").exists() and time.time() < deadline:
            time.sleep(0.1)
        child = int((slot / "child").read_text().split()[0])
        holder.send_signal(signal.SIGKILL)
        holder.wait(timeout=10)
        waiter = self._ftest("test/features/a")  # must wait for the orphaned run
        self.assertIn("waiting", waiter.stdout)
        with self.assertRaises(ProcessLookupError):
            os.kill(child, 0)


class TestFlutterShim(unittest.TestCase):
    """personal_tools/flutter_shim.sh: a `flutter` ahead of the SDK on PATH
    queues `test`/`analyze` (scripts/fqueue.sh) and passes everything else,
    `--watch` and already-queued runs straight to the real flutter."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="forge-shim-")
        root = Path(self.tmp.name)
        real = root / "real"
        shim_bin = root / "shim"
        real.mkdir()
        shim_bin.mkdir()
        fake = real / "flutter"
        fake.write_text(
            "#!/bin/bash\n"
            "echo \"start $FAKE_ID $*\" >> \"$FAKE_LOG\"\n"
            "[ \"$1\" = test ] && sleep 1\n"
            "echo \"end $FAKE_ID\" >> \"$FAKE_LOG\"\n"
        )
        fake.chmod(0o755)
        (shim_bin / "flutter").symlink_to(REPO_ROOT / "personal_tools" / "flutter_shim.sh")
        self.log = root / "log"
        self.log.touch()
        self.queue = root / "queue"
        self.env = {
            **os.environ,
            "PATH": f"{shim_bin}{os.pathsep}{real}{os.pathsep}{os.environ['PATH']}",
            "FORGE_QUEUE_DIR": str(self.queue),
            "FAKE_LOG": str(self.log),
        }
        self.env.pop("FQUEUE_HELD", None)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _start(self, fake_id: str, *args: str, **extra: str) -> subprocess.Popen:
        return subprocess.Popen(
            ["flutter", *args],
            env={**self.env, "FAKE_ID": fake_id, **extra},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )

    def _events(self) -> list[str]:
        return self.log.read_text().split("\n")[:-1]

    def test_bare_flutter_test_runs_take_turns(self) -> None:
        import time

        first = self._start("A", "test")
        time.sleep(0.4)
        second = self._start("B", "test")
        second.communicate(timeout=60)
        first.communicate(timeout=60)
        self.assertEqual(self._events(), ["start A test", "end A", "start B test", "end B"])

    def test_other_commands_and_held_runs_pass_through(self) -> None:
        slot = self.queue / "heavy-slot-0"
        slot.mkdir(parents=True)
        (slot / "owner").write_text(f"{os.getpid()}\n/busy\nholder\n")
        for fake_id, args, extra in (
            ("V", ("--version",), {}),
            ("W", ("analyze", "--watch"), {}),
            ("H", ("test",), {"FQUEUE_HELD": "1"}),
        ):
            with self.subTest(args=args):
                run = self._start(fake_id, *args, **extra)
                run.communicate(timeout=30)
                self.assertEqual(run.returncode, 0)
        self.assertEqual(
            [event for event in self._events() if event.startswith("start")],
            ["start V --version", "start W analyze --watch", "start H test"],
        )


class TestFanalModules(unittest.TestCase):
    """fanal.sh counts feature-module registrations/routes and flags modules
    that are not wired (a commented-out call does not count)."""

    def test_reports_module_wiring(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fanal_") as raw:
            app = make_fake_app(Path(raw).resolve())
            files = {
                "lib/core/di/service_locator.dart": (
                    "void setup() {\n  registerShopFeature(getIt);\n  // registerCartFeature(getIt);\n}\n"
                ),
                "lib/core/router/app_router.dart": "final r = [\n  ...shopRoutes(getIt),\n];\n",
                "lib/features/shop/shop_module.dart": (
                    "void registerShopFeature(GetIt getIt) {\n  getIt.registerFactory<A>(() => A());\n}\n"
                    "List<RouteBase> shopRoutes(GetIt getIt) => [GoRoute(path: '/shop')];\n"
                ),
                "lib/features/cart/cart_module.dart": (
                    "void registerCartFeature(GetIt getIt) {\n  getIt.registerFactory<B>(() => B());\n}\n"
                    "List<RouteBase> cartRoutes(GetIt getIt) => [GoRoute(path: '/cart')];\n"
                ),
            }
            for rel, text in files.items():
                (app / rel).parent.mkdir(parents=True, exist_ok=True)
                (app / rel).write_text(text)
            result = run_command([SYSTEM_BASH, str(REPO_ROOT / "scripts" / "fanal.sh"), str(app)], cwd=app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            report = (app / "flutter_analysis.md").read_text()
            self.assertIn("0 direct registration(s)", report)
            self.assertIn("2 feature module(s) - 2 registration(s)", report)
            self.assertIn("2 route(s) (router: 0, feature modules: 2)", report)
            self.assertIn("Modules not called from `lib/core/di/service_locator.dart`: `lib/features/cart/cart_module.dart`", report)
            self.assertIn("not spread into `lib/core/router/app_router.dart`: `lib/features/cart/cart_module.dart`", report)
            self.assertNotIn("shop_module.dart`", report.split("Modules not called")[1].split("\n")[0])


class TestFanalCrossFeature(unittest.TestCase):
    """fanal.sh resolves relative and package imports before comparing features,
    and counts only *_test.dart files per feature."""

    def test_relative_and_package_cross_feature_imports_and_test_counts(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fanal_x_") as raw:
            app = make_fake_app(Path(raw).resolve())
            name = next(
                line.split(":", 1)[1].strip()
                for line in (app / "pubspec.yaml").read_text().splitlines()
                if line.startswith("name:")
            )
            files = {
                "lib/features/home/presentation/screens/home_screen.dart": (
                    "import '../../../counter/data/repositories/counter_repository_impl.dart';\n"
                    f"import 'package:{name}/features/cart/presentation/cart_view.dart';\n"
                    "import '../../../cart/domain/cart.dart';\n"
                    "import '../widgets/own.dart';\n"
                ),
                "lib/features/counter/data/repositories/counter_repository_impl.dart": "class A {}\n",
                "lib/features/cart/presentation/cart_view.dart": "class B {}\n",
                "lib/features/cart/domain/cart.dart": "class C {}\n",
                "test/features/counter/data/repositories/counter_repository_impl_test.dart": "void main() {}\n",
                "test/features/counter/data/x_test.dart": "void main() {}\n",
            }
            for rel, text in files.items():
                (app / rel).parent.mkdir(parents=True, exist_ok=True)
                (app / rel).write_text(text)
            result = run_command([SYSTEM_BASH, str(REPO_ROOT / "scripts" / "fanal.sh"), str(app)], cwd=app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            report = (app / "flutter_analysis.md").read_text()
            self.assertNotIn("No imports into another feature's data/presentation layers", report)
            self.assertIn("**home** -> **counter/data**", report)
            self.assertIn("**home** -> **cart/presentation**", report)
            self.assertIn("**home** -> **cart/domain**", report)
            self.assertIn("counter (2 file(s))", report)


class TestFdeadEntryPoints(unittest.TestCase):
    """fdead --test never reports auto-loaded test config or flavor entry points."""

    def test_flavor_main_and_test_config_not_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fdead_ep_") as raw:
            app = Path(raw).resolve() / "app"
            files = {
                "pubspec.yaml": "name: app\n",
                "lib/main.dart": "void main() {}\n",
                "lib/main_dev.dart": "void main() {}\n",
                "lib/orphan.dart": "void o() {}\n",
                "test/flutter_test_config.dart": "Future<void> testExecutable(f) async => f();\n",
            }
            for rel, text in files.items():
                (app / rel).parent.mkdir(parents=True, exist_ok=True)
                (app / rel).write_text(text)
            result = run_command(["bash", str(REPO_ROOT / "scripts" / "fdead.sh"), "--test"], cwd=app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("orphan.dart", result.stdout)
            self.assertNotIn("main_dev.dart", result.stdout)
            self.assertNotIn("flutter_test_config.dart", result.stdout.split("advisory")[0])


class TestFcheckImports(unittest.TestCase):
    """fcheck.sh sees double-quoted imports and exports, and matches package names exactly."""

    def _app(self, parent: Path) -> Path:
        app = parent / "app"
        (app / "lib").mkdir(parents=True)
        (app / "pubspec.yaml").write_text(
            "name: app\ndependencies:\n  flutter:\n    sdk: flutter\n  alpha: ^1.0.0\n"
            "  beta: ^1.0.0\n  get: ^1.0.0\n  get_it: ^1.0.0\n  gamma: ^1.0.0\n"
        )
        (app / "lib" / "a.dart").write_text(
            'import "package:alpha/alpha.dart";\nexport \'package:beta/beta.dart\';\n'
            "import 'package:get_it/get_it.dart';\n"
        )
        return app

    def test_all_mode_counts_double_quotes_and_exports(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fcheck_") as raw:
            app = self._app(Path(raw).resolve())
            result = run_command(["bash", str(REPO_ROOT / "scripts" / "fcheck.sh")], cwd=app)
            self.assertNotIn("❌ alpha", result.stdout, msg=fmt(result))
            self.assertNotIn("❌ beta", result.stdout, msg=fmt(result))
            self.assertIn("❌ gamma", result.stdout)
            self.assertIn("❌ get\n", result.stdout + "\n")

    def test_single_package_mode_is_exact(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fcheck1_") as raw:
            app = self._app(Path(raw).resolve())
            script = str(REPO_ROOT / "scripts" / "fcheck.sh")
            self.assertIn("IS used", run_command(["bash", script, "get_it"], cwd=app).stdout)
            self.assertIn("IS used", run_command(["bash", script, "alpha"], cwd=app).stdout)
            self.assertIn("NOT directly imported", run_command(["bash", script, "get"], cwd=app).stdout)


class TestFl10nScan(unittest.TestCase):
    """fl10n.sh: l10n ancestor dirs, generated-dir exclusion, '/*' inside strings."""

    def test_ancestor_l10n_dir_and_glob_string_and_no_venv(self) -> None:
        if shutil.which("uv") is None:
            self.skipTest("uv is not on PATH")
        with tempfile.TemporaryDirectory(prefix="forge_fl10n_") as raw:
            outer = Path(raw).resolve()
            (outer / "pyproject.toml").write_text('[project]\nname = "outer"\nversion = "0"\nrequires-python = ">=3.9"\n')
            app = outer / "l10n" / "app"
            (app / "lib" / "core" / "l10n" / "generated").mkdir(parents=True)
            (app / "pubspec.yaml").write_text("name: fake_app\n")
            (app / "lib" / "core" / "l10n" / "generated" / "app_localizations.dart").write_text(
                "const a = 'Generated Message Here';\n"
            )
            (app / "lib" / "foo.dart").write_text(
                "const String glob = 'docs/*';\n"
                "const Widget w = Text('Visible After Glob');\n"
            )
            result = run_command([SYSTEM_BASH, str(REPO_ROOT / "scripts" / "fl10n.sh")], cwd=app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("Visible After Glob", result.stdout)
            self.assertNotIn("Generated Message Here", result.stdout)
            self.assertFalse((outer / ".venv").exists())
            self.assertFalse((outer / "uv.lock").exists())


@unittest.skipUnless(shutil.which("uv") and shutil.which("git"), "needs uv and git")
class TestFl10nPathsAndChanged(unittest.TestCase):
    """fl10n.sh: positional paths and --changed[=REF]."""

    SCRIPT = str(REPO_ROOT / "scripts" / "fl10n.sh")

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="forge-fl10n-chg-")
        self.app = Path(self.tmp.name).resolve() / "app"
        (self.app / "lib" / "a").mkdir(parents=True)
        (self.app / "lib" / "b").mkdir(parents=True)
        (self.app / "pubspec.yaml").write_text("name: fl_app\n")
        (self.app / "lib" / "a" / "a.dart").write_text("const x = Text('Old Alpha String');\n")
        (self.app / "lib" / "b" / "b.dart").write_text("const y = Text('Old Beta String');\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def git(self, *args: str) -> None:
        r = run_command(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t", "-c", "commit.gpgsign=false", *args],
            cwd=self.app,
        )
        self.assertEqual(r.returncode, 0, msg=fmt(r))

    def init_repo(self) -> None:
        self.git("init", "-q", "-b", "main")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "init")

    def fl10n(self, *args: str, bash: str = "bash"):
        return run_command([bash, self.SCRIPT, *args], cwd=self.app)

    def test_path_restricts_findings(self) -> None:
        r = self.fl10n("lib/a")
        self.assertEqual(r.returncode, 0, msg=fmt(r))
        self.assertIn("Old Alpha String", r.stdout)
        self.assertNotIn("Old Beta String", r.stdout)
        r = self.fl10n("lib/b/b.dart")
        self.assertIn("Old Beta String", r.stdout)
        self.assertNotIn("Old Alpha String", r.stdout)

    def test_changed_reports_new_string_not_old_one(self) -> None:
        self.init_repo()
        with (self.app / "lib" / "a" / "a.dart").open("a") as fh:
            fh.write("const z = Text('Brand New String');\n")
        r = self.fl10n("--changed")
        self.assertEqual(r.returncode, 0, msg=fmt(r))
        self.assertIn("Brand New String", r.stdout)
        self.assertNotIn("Old Alpha String", r.stdout)
        self.assertNotIn("Old Beta String", r.stdout)
        self.assertIn("fl10n: 1 changed files since HEAD", r.stdout)
        self.assertIn("1 findings", r.stdout)

    def test_changed_scans_untracked_file_whole(self) -> None:
        self.init_repo()
        (self.app / "lib" / "c.dart").write_text(
            "const p = Text('Untracked One');\nconst q = Text('Untracked Two');\n"
        )
        r = self.fl10n("--changed")
        self.assertIn("Untracked One", r.stdout)
        self.assertIn("Untracked Two", r.stdout)
        self.assertNotIn("Old Alpha String", r.stdout)
        self.assertIn("2 findings", r.stdout)

    def test_changed_ref_uses_merge_base(self) -> None:
        self.init_repo()
        self.git("checkout", "-q", "-b", "feature")
        (self.app / "lib" / "a" / "a.dart").write_text(
            "const x = Text('Old Alpha String');\nconst n = Text('Feature New String');\n"
        )
        self.git("commit", "-q", "-am", "feature work")
        self.git("checkout", "-q", "main")
        (self.app / "lib" / "b" / "b.dart").write_text(
            "const y = Text('Old Beta String');\nconst m = Text('Main Later String');\n"
        )
        self.git("commit", "-q", "-am", "main moves on")
        self.git("checkout", "-q", "feature")
        r = self.fl10n("--changed=main")
        self.assertEqual(r.returncode, 0, msg=fmt(r))
        self.assertIn("Feature New String", r.stdout)
        self.assertNotIn("Main Later String", r.stdout)
        self.assertNotIn("Old Alpha String", r.stdout)
        self.assertIn("since merge-base(main)", r.stdout)

    def test_changed_combines_with_path_and_test(self) -> None:
        self.init_repo()
        (self.app / "test").mkdir()
        (self.app / "test" / "t.dart").write_text("const t = Text('Test Side String');\n")
        (self.app / "lib" / "b" / "b.dart").write_text("const y = Text('Changed Beta String');\n")
        r = self.fl10n("--changed", "--test", "lib/b")
        self.assertIn("Changed Beta String", r.stdout)
        self.assertNotIn("Test Side String", r.stdout)

    def test_changed_outside_git_exits_2(self) -> None:
        r = self.fl10n("--changed")
        self.assertEqual(r.returncode, 2, msg=fmt(r))
        self.assertIn("Next:", r.stdout)

    def test_changed_unknown_ref_exits_2(self) -> None:
        self.init_repo()
        r = self.fl10n("--changed=nope")
        self.assertEqual(r.returncode, 2, msg=fmt(r))
        self.assertIn("Next:", r.stdout)

    def test_new_flags_run_under_system_bash(self) -> None:
        self.init_repo()
        with (self.app / "lib" / "a" / "a.dart").open("a") as fh:
            fh.write("const z = Text('Brand New String');\n")
        r = self.fl10n("--changed", "lib/a", bash=SYSTEM_BASH)
        self.assertEqual(r.returncode, 0, msg=fmt(r))
        self.assertIn("Brand New String", r.stdout)
        self.assertNotIn("Old Alpha String", r.stdout)


@unittest.skipUnless(shutil.which("uv") and shutil.which("git"), "needs uv and git")
class TestFtestChanged(unittest.TestCase):
    """ftest.sh --changed: the git diff is mapped by fdeps.py and the result
    reaches (fake) flutter as paths, or as a full run."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="forge-ftest-changed-")
        root = Path(self.tmp.name).resolve()
        self.app = root / "app"
        files = {
            "pubspec.yaml": "name: chg_app\n",
            "lib/core/router/app_router.dart": "// r\n",
            "lib/features/a/a.dart": "library;\n",
            "lib/features/a/screen.dart": "// s\n",
            "lib/features/b/b.dart": "library;\n",
            "lib/features/b/uses_a.dart": "import 'package:chg_app/features/a/a.dart';\n",
            "test/features/a/a_test.dart": "void main() {}\n",
            "test/features/b/b_test.dart": "void main() {}\n",
            "test/architecture_test.dart": "void main() {}\n",
            "README.md": "# x\n",
        }
        for rel, text in files.items():
            path = self.app / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
        (self.app / "scripts").mkdir()
        for name in ("ftest.sh", "fqueue.sh", "fdeps.py"):
            shutil.copy(REPO_ROOT / "scripts" / name, self.app / "scripts" / name)
        shutil.copytree(REPO_ROOT / "scripts" / "internal", self.app / "scripts" / "internal",
                        ignore=shutil.ignore_patterns("__pycache__"))
        for args in (["init", "-q", "-b", "main"], ["add", "-A"], ["commit", "-qm", "base"]):
            subprocess.run(
                ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
                cwd=self.app, check=True, capture_output=True,
            )
        bin_dir = root / "bin"
        bin_dir.mkdir()
        self.calls = root / "calls"
        flutter = bin_dir / "flutter"
        flutter.write_text('#!/bin/bash\necho "$*" >> "$CALLS"\n')
        flutter.chmod(0o755)
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "FORGE_QUEUE_DIR": str(root / "queue"),
            "CALLS": str(self.calls),
        }
        for key in ("FQUEUE_HELD", "CI", "FORGE_ARCH_ALWAYS", "FORGE_TEST_AGGREGATE", "FORGE_TEST_CONCURRENCY"):
            self.env.pop(key, None)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _ftest(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [SYSTEM_BASH, "scripts/ftest.sh", *args], cwd=self.app,
            env=self.env, capture_output=True, text=True, timeout=120,
        )

    def _touch(self, rel: str) -> None:
        with (self.app / rel).open("a") as handle:
            handle.write("// edit\n")

    def test_feature_change_runs_its_tests_and_consumers_in_the_light_lane(self) -> None:
        self._touch("lib/features/a/screen.dart")
        result = self._ftest("--changed")
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertIn("[ftest] --changed: a (+ consumers b) → 3 paths", result.stdout)
        self.assertEqual(
            self.calls.read_text().split(),
            ["test", "--concurrency=2", "--reporter", "failures-only",
             "test/features/a/", "test/features/b/", "test/architecture_test.dart"],
        )

    def test_core_change_runs_the_full_suite_and_names_the_file(self) -> None:
        self._touch("lib/core/router/app_router.dart")
        result = self._ftest("--changed")
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertIn("[ftest] --changed: lib/core/router/app_router.dart → full suite", result.stdout)
        call = self.calls.read_text().split()
        self.assertEqual(call[:2], ["test", "--concurrency=4"])
        self.assertIn("test/architecture_test.dart", call)

    def test_docs_only_change_runs_nothing(self) -> None:
        self._touch("README.md")
        result = self._ftest("--changed")
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertIn("nothing to test", result.stdout)
        self.assertFalse(self.calls.exists())

    def test_invalid_explicit_ref_is_a_usage_error(self) -> None:
        result = self._ftest("--changed=no-such-ref")
        self.assertEqual(result.returncode, 2, msg=fmt(result))
        self.assertFalse(self.calls.exists())

    def test_explicit_ref_scopes_to_a_branch(self) -> None:
        self._touch("lib/features/b/uses_a.dart")
        for args in (["add", "-A"], ["commit", "-qm", "b"]):
            subprocess.run(
                ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
                cwd=self.app, check=True, capture_output=True,
            )
        result = self._ftest("--changed=HEAD~1")
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertIn("test/features/b/", self.calls.read_text())


class TestFcodegen(unittest.TestCase):
    """fcodegen.sh: step order, bounded failure output, skips, lock, logs."""

    FAKE_TOOL = (
        "#!/bin/bash\n"
        "echo \"$(basename \"$0\") $*\" >> \"$CALLS\"\n"
        "if [ -n \"${FAKE_FAIL:-}\" ] && echo \"$*\" | grep -q \"$FAKE_FAIL\"; then\n"
        "  echo \"lib/a.dart:1:1: Error: boom in $PWD/lib/a.dart\"\n"
        "  echo \"[SEVERE] model broke\"\n"
        "  exit 1\n"
        "fi\n"
        "if [ -n \"${FAKE_SLEEP:-}\" ] && echo \"$*\" | grep -q build_runner; then sleep \"$FAKE_SLEEP\"; fi\n"
        "echo \"tool output line\"\n"
        "exit 0\n"
    )

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="forge-fcodegen-")
        self.root = Path(self.tmp.name).resolve()
        self.app = self._make_app("app")
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        for tool in ("flutter", "dart"):
            (bin_dir / tool).write_text(self.FAKE_TOOL)
            (bin_dir / tool).chmod(0o755)
        self.calls = self.root / "calls"
        self.env = {
            **os.environ,
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "CALLS": str(self.calls),
        }
        self.env.pop("NO_COLOR", None)
        for key in ("FAKE_FAIL", "FAKE_SLEEP"):
            self.env.pop(key, None)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _make_app(self, name: str, l10n: bool = True, runner: bool = True) -> Path:
        app = self.root / name
        (app / "scripts").mkdir(parents=True)
        (app / "lib").mkdir()
        text = "name: x\ndev_dependencies:\n" + ("  build_runner: ^2.0.0\n" if runner else "")
        (app / "pubspec.yaml").write_text(text)
        if l10n:
            (app / "l10n.yaml").write_text("arb-dir: lib/l10n\n")
        for script in ("fcodegen.sh", "fout.sh"):
            shutil.copy(REPO_ROOT / "scripts" / script, app / "scripts" / script)
        return app

    def _run(self, *args: str, app: Path | None = None, **extra: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [SYSTEM_BASH, "scripts/fcodegen.sh", *args], cwd=app or self.app,
            env={**self.env, **extra}, capture_output=True, text=True, timeout=120,
        )

    def _calls(self) -> list[str]:
        return self.calls.read_text().splitlines() if self.calls.exists() else []

    def test_default_runs_all_steps_in_order_with_one_ok_line(self) -> None:
        result = self._run()
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertEqual(
            self._calls(),
            [
                "flutter pub get",
                "flutter gen-l10n",
                "dart run build_runner build --delete-conflicting-outputs",
            ],
        )
        lines = result.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1, msg=fmt(result))
        self.assertRegex(lines[0], r"^FCODEGEN ok steps=deps,l10n,models duration=\d+\.\ds$")

    def test_flag_combinations_keep_the_fixed_order(self) -> None:
        cases = {
            ("--models",): ["dart run build_runner"],
            ("--l10n",): ["flutter gen-l10n"],
            ("--deps",): ["flutter pub get"],
            ("--models", "--deps"): ["flutter pub get", "dart run build_runner"],
            ("--all",): ["flutter pub get", "flutter gen-l10n", "dart run build_runner"],
        }
        for flags, expected in cases.items():
            with self.subTest(flags=flags):
                if self.calls.exists():
                    self.calls.unlink()
                result = self._run(*flags)
                self.assertEqual(result.returncode, 0, msg=fmt(result))
                got = self._calls()
                self.assertEqual(len(got), len(expected))
                for line, prefix in zip(got, expected):
                    self.assertTrue(line.startswith(prefix), msg=f"{line} vs {prefix}")

    def test_failure_stops_later_steps_and_is_bounded(self) -> None:
        result = self._run(FAKE_FAIL="gen-l10n")
        self.assertEqual(result.returncode, 1, msg=fmt(result))
        self.assertEqual(self._calls(), ["flutter pub get", "flutter gen-l10n"])
        self.assertEqual(result.stdout, "")
        err = result.stderr.splitlines()
        self.assertEqual(err[0], "FCODEGEN failed step=l10n")
        self.assertTrue(any(line.startswith("Next: ") for line in err))
        log_line = next(line for line in err if line.startswith("Log: "))
        self.assertTrue(Path(log_line[5:]).is_file(), msg=fmt(result))
        self.assertLessEqual(len(err), 34)

    def test_models_failure_extracts_errors_with_relative_paths(self) -> None:
        result = self._run(FAKE_FAIL="build_runner")
        self.assertEqual(result.returncode, 1, msg=fmt(result))
        self.assertIn("FCODEGEN failed step=models", result.stderr)
        self.assertIn("[SEVERE] model broke", result.stderr)
        body = [l for l in result.stderr.splitlines() if not l.startswith("Log: ")]
        self.assertNotIn(str(self.app) + "/", "\n".join(body))
        self.assertIn("Next: fix the model, then ./scripts/fcodegen.sh --models", result.stderr)
        self.assertNotIn("tool output line", result.stderr)

    def test_skipped_steps_are_reported(self) -> None:
        app = self._make_app("plain", l10n=False, runner=False)
        result = self._run(app=app)
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertEqual(self._calls(), ["flutter pub get"])
        self.assertIn("steps=deps skipped=l10n,models", result.stdout)

    def test_verbose_streams_tool_output_and_still_logs(self) -> None:
        result = self._run("--models", "--verbose")
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertIn("tool output line", result.stdout)
        logs = list((self.app / ".dart_tool/flutterforge/logs").glob("fcodegen-*.log"))
        self.assertEqual(len(logs), 1)
        self.assertIn("tool output line", logs[0].read_text())
        quiet = self._run("--models")
        self.assertNotIn("tool output line", quiet.stdout)

    def test_usage_and_outside_app_exit_2(self) -> None:
        self.assertEqual(self._run("--bogus").returncode, 2)
        outside = self.root / "nowhere"
        outside.mkdir()
        result = subprocess.run(
            [SYSTEM_BASH, str(self.app / "scripts" / "fcodegen.sh")], cwd=outside,
            env=self.env, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 2, msg=fmt(result))
        self.assertIn("Pubspec.yaml".lower(), result.stderr.lower())

    def test_second_run_in_same_app_waits(self) -> None:
        first = subprocess.Popen(
            [SYSTEM_BASH, "scripts/fcodegen.sh", "--models"], cwd=self.app,
            env={**self.env, "FAKE_SLEEP": "3"}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            lock = self.app / ".dart_tool/flutterforge/locks/fcodegen"
            for _ in range(100):
                if lock.is_dir():
                    break
                time.sleep(0.1)
            self.assertTrue(lock.is_dir())
            second = self._run("--models")
            self.assertEqual(second.returncode, 0, msg=fmt(second))
            self.assertIn("fcodegen: waiting for another run in this app (pid ", second.stdout)
        finally:
            first.communicate(timeout=60)
        self.assertEqual(first.returncode, 0)

    def test_different_apps_do_not_wait(self) -> None:
        other = self._make_app("other")
        first = subprocess.Popen(
            [SYSTEM_BASH, "scripts/fcodegen.sh", "--models"], cwd=self.app,
            env={**self.env, "FAKE_SLEEP": "4"}, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            lock = self.app / ".dart_tool/flutterforge/locks/fcodegen"
            for _ in range(100):
                if lock.is_dir():
                    break
                time.sleep(0.1)
            started = time.time()
            second = self._run("--models", app=other)
            self.assertEqual(second.returncode, 0, msg=fmt(second))
            self.assertNotIn("waiting", second.stdout)
            self.assertLess(time.time() - started, 3)
        finally:
            first.communicate(timeout=60)

    def test_stale_lock_is_reclaimed(self) -> None:
        lock = self.app / ".dart_tool/flutterforge/locks/fcodegen"
        lock.mkdir(parents=True)
        (lock / "owner").write_text("999999\n")
        result = self._run("--deps")
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertNotIn("waiting", result.stdout)

    def test_logs_are_pruned_to_the_ten_newest(self) -> None:
        logs = self.app / ".dart_tool/flutterforge/logs"
        logs.mkdir(parents=True)
        for i in range(14):
            old = logs / f"fcodegen-20200101-0000{i:02d}-1.log"
            old.write_text("old\n")
            os.utime(old, (1_000_000 + i, 1_000_000 + i))
        other = logs / "ftest-20200101-000000-1.log"
        other.write_text("other tool\n")
        result = self._run("--deps")
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        mine = sorted(logs.glob("fcodegen-*.log"))
        self.assertEqual(len(mine), 10)
        self.assertTrue(other.exists())
        self.assertFalse((logs / "fcodegen-20200101-000000-1.log").exists())


class TestFmap(unittest.TestCase):
    """fmap.sh: read-only, one line per feature with its wiring."""

    def test_reports_wiring_routes_and_barrel_dependencies(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fmap_") as raw:
            app = make_fake_app(Path(raw).resolve())
            files = {
                "lib/core/di/service_locator.dart": "void setup() {\n  registerShopFeature(getIt);\n}\n",
                "lib/core/router/app_router.dart": "final r = [\n  ...shopRoutes(getIt),\n];\n",
                "lib/core/router/route_constants.dart": "  static const String shop = '/shop';\n",
                "lib/features/shop/shop.dart": "library;\n",
                "lib/features/shop/shop_module.dart": (
                    "void registerShopFeature(GetIt getIt) {}\n"
                    "List<RouteBase> shopRoutes(GetIt getIt) => [GoRoute(path: Routes.shop)];\n"
                ),
                "lib/features/shop/domain/uses_cart.dart": "import '../../cart/cart.dart';\n",
                "lib/features/cart/cart.dart": "library;\n",
            }
            for rel, text in files.items():
                (app / rel).parent.mkdir(parents=True, exist_ok=True)
                (app / rel).write_text(text)
            before = tree_snapshot(app)
            result = run_command([SYSTEM_BASH, str(REPO_ROOT / "scripts" / "fmap.sh")], cwd=app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            shop = next(line for line in result.stdout.splitlines() if line.strip().startswith("shop "))
            self.assertIn("/shop", shop)
            self.assertIn("DI:yes router:yes", shop)
            self.assertIn("uses: cart", shop)
            cart = next(line for line in result.stdout.splitlines() if line.strip().startswith("cart "))
            self.assertIn("no module", cart)
            self.assertEqual(tree_snapshot(app), before)

    def test_template_root_prints_a_notice(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fmap_root_") as raw:
            root = Path(raw).resolve()
            (root / "create_project.dart").write_text("void main() {}\n")
            result = run_command([SYSTEM_BASH, str(REPO_ROOT / "scripts" / "fmap.sh")], cwd=root)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("FlutterForge template repository: no app here.", result.stdout)
            self.assertIn("./scripts/verify_template.sh", result.stdout)

    @unittest.skipUnless(shutil.which("uv"), "needs uv")
    def test_feature_argument_prints_one_block_and_unknown_exits_2(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fmap_feat_") as raw:
            app = make_fake_app(Path(raw).resolve())
            (app / "lib/features/shop").mkdir(parents=True)
            (app / "lib/features/shop/shop.dart").write_text("library;\n")
            (app / "scripts").mkdir()
            shutil.copy(REPO_ROOT / "scripts" / "fdeps.py", app / "scripts" / "fdeps.py")
            shutil.copytree(REPO_ROOT / "scripts" / "internal", app / "scripts" / "internal",
                            ignore=shutil.ignore_patterns("__pycache__"))
            fmap = str(REPO_ROOT / "scripts" / "fmap.sh")
            shutil.copy(fmap, app / "scripts" / "fmap.sh")
            script = str(app / "scripts" / "fmap.sh")
            ok = run_command([SYSTEM_BASH, script, "shop"], cwd=app)
            self.assertEqual(ok.returncode, 0, msg=fmt(ok))
            self.assertTrue(ok.stdout.startswith("shop — "), msg=ok.stdout)
            bad = run_command([SYSTEM_BASH, script, "nope"], cwd=app)
            self.assertEqual(bad.returncode, 2, msg=fmt(bad))
            self.assertIn("shop", bad.stdout)


    def test_api_flag_needs_a_feature_and_unknown_feature_exits_2(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fmap_api_") as raw:
            app = make_fake_app(Path(raw).resolve())
            (app / "lib/features/shop").mkdir(parents=True)
            (app / "lib/features/cart").mkdir(parents=True)
            script = str(REPO_ROOT / "scripts" / "fmap.sh")
            bare = run_command([SYSTEM_BASH, script, "--api"], cwd=app)
            self.assertEqual(bare.returncode, 2, msg=fmt(bare))
            self.assertIn("Usage", bare.stderr)
            for args in (["a", "b"], ["shop", "--nope"]):
                bad = run_command([SYSTEM_BASH, script, *args], cwd=app)
                self.assertEqual(bad.returncode, 2, msg=fmt(bad))
            for args in (["nope", "--api"], ["--api", "nope"]):
                unknown = run_command([SYSTEM_BASH, script, *args], cwd=app)
                self.assertEqual(unknown.returncode, 2, msg=fmt(unknown))
                self.assertIn("unknown feature 'nope'", unknown.stderr)
                self.assertIn("shop", unknown.stderr)
                self.assertIn("cart", unknown.stderr)


class TestFwire(unittest.TestCase):
    """fwire.py: fgen's automatic wiring at the `// fgen:` markers."""

    FWIRE = REPO_ROOT / "scripts" / "fwire.py"
    ARGS = ["shop_item", "ShopItem", "shopItem", "demo_app"]

    def _app(self, root: Path, with_markers: bool = True) -> Path:
        files = {
            "lib/core/di/service_locator.dart": (
                "import 'package:get_it/get_it.dart';\n\nvoid setup() {\n"
                "  // fgen:register-features\n}\n"
            ),
            "lib/core/router/app_router.dart": (
                "import 'package:go_router/go_router.dart';\n\nfinal List<RouteBase> r = <RouteBase>[\n"
                "  // fgen:routes\n];\n"
            ),
            "lib/core/router/route_constants.dart": (
                "abstract final class Routes {\n  static const String home = '/';\n"
                "  // fgen:route-constants\n}\n"
            ),
            "test/core/di/service_locator_test.dart": (
                "import 'package:flutter_test/flutter_test.dart';\n\nvoid main() {\n"
                "  test('x', () {\n    // fgen:resolve\n  });\n"
                "  test('y', () {\n    // fgen:route-cubits\n  });\n}\n"
            ),
        }
        for rel, text in files.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text if with_markers else re.sub(r".*// fgen:.*\n", "", text))
        return root

    def _run(self, mode: str, app: Path) -> subprocess.CompletedProcess:
        return run_command(
            ["uv", "run", "--no-project", str(self.FWIRE), mode, str(app), *self.ARGS], cwd=app
        )

    def test_apply_inserts_at_every_marker_and_keeps_markers(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fwire_") as raw:
            app = self._app(Path(raw).resolve())
            result = self._run("apply", app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            locator = (app / "lib/core/di/service_locator.dart").read_text()
            self.assertIn("import '../../features/shop_item/shop_item_module.dart';", locator)
            self.assertIn("  registerShopItemFeature(getIt);\n  // fgen:register-features", locator)
            router = (app / "lib/core/router/app_router.dart").read_text()
            self.assertIn("  ...shopItemRoutes(getIt),\n  // fgen:routes", router)
            constants = (app / "lib/core/router/route_constants.dart").read_text()
            self.assertIn("static const String shopItem = '/shop_item';", constants)
            di_test = (app / "test/core/di/service_locator_test.dart").read_text()
            self.assertIn("package:demo_app/features/shop_item/domain/repositories/shop_item_repository.dart", di_test)
            self.assertIn("isA<ShopItemRepository>()", di_test)
            self.assertIn("    expectFreshInstances<ShopItemCubit>();\n    // fgen:route-cubits", di_test)
            self.assertIn("package:demo_app/features/shop_item/presentation/bloc/shop_item_cubit.dart", di_test)
            self.assertEqual(result.stdout.count("wired: "), 5)

    def test_screen_only_wires_router_and_constants_only(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fwire_") as raw:
            app = self._app(Path(raw).resolve())
            before_di = {
                rel: (app / rel).read_text()
                for rel in ("lib/core/di/service_locator.dart", "test/core/di/service_locator_test.dart")
            }
            result = run_command(
                ["uv", "run", "--no-project", str(self.FWIRE), "--screen-only", "apply", str(app), *self.ARGS],
                cwd=app,
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(result.stdout.count("wired: "), 2, msg=result.stdout)
            self.assertIn("...shopItemRoutes(getIt),", (app / "lib/core/router/app_router.dart").read_text())
            self.assertIn("shopItem = '/shop_item'", (app / "lib/core/router/route_constants.dart").read_text())
            for rel, text in before_di.items():
                self.assertEqual((app / rel).read_text(), text, msg=rel)

    def test_screen_only_check_needs_no_di_markers(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fwire_") as raw:
            app = self._app(Path(raw).resolve())
            for rel in ("lib/core/di/service_locator.dart", "test/core/di/service_locator_test.dart"):
                (app / rel).write_text(re.sub(r".*// fgen:.*\n", "", (app / rel).read_text()))
            self.assertEqual(self._run("check", app).returncode, 3)
            args = ["uv", "run", "--no-project", str(self.FWIRE), "--screen-only"]
            self.assertEqual(run_command([*args, "check", str(app), *self.ARGS], cwd=app).returncode, 0)
            result = run_command([*args, "apply", str(app), *self.ARGS], cwd=app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))

    def test_optional_route_cubit_marker_is_never_required(self) -> None:
        # Apps generated before the marker existed keep working with fgen.
        with tempfile.TemporaryDirectory(prefix="forge_fwire_") as raw:
            app = self._app(Path(raw).resolve())
            di = app / "test/core/di/service_locator_test.dart"
            di.write_text(di.read_text().replace("    // fgen:route-cubits\n", ""))
            self.assertEqual(self._run("check", app).returncode, 0)
            result = self._run("apply", app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("expectFreshInstances<ShopItemCubit>();", result.stdout)
            self.assertNotIn("expectFreshInstances", di.read_text())

    def test_missing_markers_print_manual_edits_and_exit_2(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fwire_") as raw:
            app = self._app(Path(raw).resolve(), with_markers=False)
            before = tree_snapshot(app)
            result = self._run("apply", app)
            self.assertEqual(result.returncode, 2, msg=fmt(result))
            self.assertIn("registerShopItemFeature(getIt);", result.stderr)
            self.assertEqual(tree_snapshot(app), before)

    def test_check_refuses_any_missing_marker_before_writing(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fwire_") as raw:
            app = self._app(Path(raw).resolve())
            router = app / "lib/core/router/app_router.dart"
            router.write_text(router.read_text().replace("  // fgen:routes\n", ""))
            before = tree_snapshot(app)
            result = self._run("check", app)
            self.assertEqual(result.returncode, 3, msg=fmt(result))
            self.assertIn("lib/core/router/app_router.dart: // fgen:routes", result.stderr)
            self.assertNotIn("service_locator.dart", result.stderr)
            self.assertEqual(tree_snapshot(app), before)

    def test_check_passes_when_every_marker_is_present(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fwire_") as raw:
            app = self._app(Path(raw).resolve())
            result = self._run("check", app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))

    def test_route_constant_collision_is_refused_by_check(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fwire_") as raw:
            app = self._app(Path(raw).resolve())
            constants = app / "lib/core/router/route_constants.dart"
            constants.write_text(constants.read_text().replace(
                "  // fgen:route-constants", "  static const String shopItem = '/x';\n  // fgen:route-constants"))
            result = self._run("check", app)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("already exists", result.stderr)


class TestFwireMultilineImports(unittest.TestCase):
    def test_imports_go_after_a_multiline_import_statement(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fwire_ml_") as raw:
            app = Path(raw).resolve()
            locator = app / "lib/core/di/service_locator.dart"
            locator.parent.mkdir(parents=True)
            locator.write_text(
                "import 'package:get_it/get_it.dart';\n"
                "import '../../features/a/a.dart'\n    show A,\n        B;\n\n"
                "void setup() {\n  // fgen:register-features\n}\n"
            )
            run_command(["uv", "run", "--no-project", str(REPO_ROOT / "scripts/fwire.py"), "apply",
                         str(app), "shop", "Shop", "shop", "demo_app"], cwd=app)
            text = locator.read_text()
            self.assertIn("        B;\nimport '../../features/shop/shop_module.dart';\n", text)


class TestFwireCrlf(unittest.TestCase):
    def test_crlf_files_keep_crlf(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_fwire_crlf_") as raw:
            app = Path(raw).resolve()
            locator = app / "lib/core/di/service_locator.dart"
            locator.parent.mkdir(parents=True)
            locator.write_bytes(
                b"import 'package:get_it/get_it.dart';\r\n\r\nvoid setup() {\r\n  // fgen:register-features\r\n}\r\n"
            )
            result = run_command(["uv", "run", "--no-project", str(REPO_ROOT / "scripts/fwire.py"), "apply",
                                  str(app), "shop", "Shop", "shop", "demo_app"], cwd=app)
            data = locator.read_bytes()
            self.assertIn(b"registerShopFeature(getIt);", data, msg=fmt(result))
            self.assertEqual(data.count(b"\n"), data.count(b"\r\n"), msg=repr(data))


class TestUpgradePlan(unittest.TestCase):
    """prepare_upgrade.py on a synthetic two-commit template and an app that
    diverged the way real apps do (removed demo feature, no feature templates,
    customized files): every plan category, and the diverged-app gate."""

    HELPER = REPO_ROOT / ".agents" / "skills" / "flutterforge-upgrade" / "prepare_upgrade.py"
    BASE_FILES = {
        "AGENTS.md": "line one\nline two\nline three\n",
        "lib/core/a.dart": "// a v1\n",
        "lib/core/gone.dart": "// gone\n",
        "lib/features/home/home.dart": "// home v1\n",
        "scripts/tool.sh": "echo v1\n",
        "scripts/feature_templates/x.tpl": "x v1\n",
        "test/core/a_test.dart": "import 'package:my_flutter_app/core/a.dart';\n",
        "lib/core/helper.dart": "// helper\n",
        "lib/core/helper_base.dart": "// base\n",
        "lib/core/helper_mid.dart": "import 'helper_base.dart';\n",
        "test/core/helper_test.dart": "import 'package:my_flutter_app/core/helper.dart';\nimport 'package:my_flutter_app/core/helper_mid.dart';\n",
    }
    HEAD_CHANGES = {
        "AGENTS.md": "line ONE\nline two\nline three\n",
        "lib/core/a.dart": "// a v2\n",
        "lib/core/gone.dart": None,
        "lib/core/new.dart": "// new\n",
        "lib/core/needs.dart": "import 'missing.dart';\n",
        "lib/features/home/home_module.dart": "// module\n",
        "scripts/tool.sh": "echo v2\n",
        "scripts/feature_templates/x.tpl": "x v2\n",
        "test/core/new_test.dart": "import 'package:my_flutter_app/core/new.dart';\n",
        "lib/core/helper.dart": None,
        "lib/core/helper_base.dart": None,
        "lib/core/helper_mid.dart": None,
        "test/core/helper_test.dart": None,
    }
    IDENT = ["-c", "user.name=t", "-c", "user.email=t@t"]

    def _template(self, root: Path) -> Path:
        tpl = root / "template"
        tpl.mkdir()
        run_command(["git", "init", "-q"], cwd=tpl)
        for files in (self.BASE_FILES, self.HEAD_CHANGES):
            for rel, text in files.items():
                path = tpl / rel
                if text is None:
                    path.unlink()
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
            run_command(["git", "add", "-A"], cwd=tpl)
            run_command(["git", *self.IDENT, "commit", "-qm", "c"], cwd=tpl)
        return tpl

    def _app(self, root: Path, edits: dict) -> Path:
        app = root / "app"
        for rel, text in self.BASE_FILES.items():
            path = app / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text.replace("my_flutter_app", "demo_app"))
        (app / "pubspec.yaml").write_text("name: demo_app\n")
        for rel, text in edits.items():
            path = app / rel
            if text is None:
                shutil.rmtree(path) if path.is_dir() else path.unlink()
            else:
                path.write_text(text)
        run_command(["git", "init", "-q"], cwd=app)
        run_command(["git", "add", "-A"], cwd=app)
        run_command(["git", *self.IDENT, "commit", "-qm", "app"], cwd=app)
        return app

    def _run(self, tpl: Path, app: Path, *extra: str) -> subprocess.CompletedProcess:
        return run_command(
            ["uv", "run", "--no-project", str(self.HELPER), "--template", str(tpl),
             "--app", str(app), "--base", "HEAD~1", *extra],
            cwd=app,
        )

    def _section(self, stdout: str, action: str) -> str:
        match = re.search(rf"^{action} \(\d+\)[^\n]*:\n((?:  .*\n)*)", stdout, re.M)
        return match.group(1) if match else ""

    def test_plan_classifies_every_change_and_applies_only_safe_ones(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_plan_") as raw:
            root = Path(raw).resolve()
            tpl = self._template(root)
            app = self._app(root, {
                "lib/features/home": None,              # demo feature removed
                "scripts/feature_templates": None,      # app has no feature templates
                "scripts/tool.sh": "echo custom\n",     # same line as the template change
                "AGENTS.md": "line one\nline two\nline three\napp rule\n",
                # Customized test the template deleted: kept, and so must be
                # everything it imports (directly and through helper_mid).
                "test/core/helper_test.dart": (
                    "import 'package:demo_app/core/helper.dart';\n"
                    "import 'package:demo_app/core/helper_mid.dart';\n// ours\n"
                ),
            })
            result = self._run(tpl, app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            out = result.stdout
            self.assertIn("scripts/tool.sh", self._section(out, "CONFLICT"))
            self.assertIn("AGENTS.md", self._section(out, "merge"))
            self.assertIn("lib/core/a.dart", self._section(out, "take"))
            self.assertIn("lib/core/new.dart", self._section(out, "add"))
            self.assertIn("test/core/new_test.dart", self._section(out, "add"))
            self.assertIn("lib/core/gone.dart", self._section(out, "delete"))
            skipped = self._section(out, "skip")
            self.assertIn("lib/features/home/home_module.dart  (feature 'home' not in app)", skipped)
            self.assertIn("lib/core/needs.dart  (needs lib/core/missing.dart)", skipped)
            self.assertIn("scripts/feature_templates/x.tpl", self._section(out, "absent"))
            kept = self._section(out, "keep")
            self.assertIn("test/core/helper_test.dart", kept)
            self.assertIn("lib/core/helper.dart  (template deleted it; still imported by test/core/helper_test.dart)", kept)
            self.assertIn("lib/core/helper_base.dart  (template deleted it; still imported by lib/core/helper_mid.dart)", kept)
            for still in ("helper.dart", "helper_mid.dart", "helper_base.dart"):
                self.assertTrue((app / "lib/core" / still).exists(), still)

            self.assertEqual((app / "AGENTS.md").read_text(), "line ONE\nline two\nline three\napp rule\n")
            self.assertEqual((app / "lib/core/a.dart").read_text(), "// a v2\n")
            self.assertIn("<<<<<<< app", (app / "scripts/tool.sh").read_text())
            self.assertFalse((app / "lib/core/gone.dart").exists())
            self.assertFalse((app / "lib/core/needs.dart").exists())
            self.assertFalse((app / "lib/features/home").exists())
            self.assertFalse((app / "scripts/feature_templates").exists())
            self.assertIn("demo_app", (app / "test/core/new_test.dart").read_text())
            self.assertEqual(run_command(["git", "diff", "--cached", "--name-only"], cwd=app).stdout, "")

    def test_diverged_app_gets_the_plan_but_no_writes(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_plan_") as raw:
            root = Path(raw).resolve()
            tpl = self._template(root)
            app = self._app(root, {
                "lib/features/home": None,
                "scripts/feature_templates": None,
                "scripts/tool.sh": "echo custom\n",
                "AGENTS.md": "ours\n",
                "lib/core/a.dart": "// ours\n",
                "test/core/a_test.dart": "// ours\n",
                "lib/core/gone.dart": "// ours\n",
                "lib/core/helper_mid.dart": "// ours\n",
                "test/core/helper_test.dart": "// ours\n",
            })
            before = tree_snapshot(app)
            result = self._run(tpl, app)
            self.assertEqual(result.returncode, 3, msg=fmt(result))
            self.assertIn("DIVERGED", result.stdout)
            self.assertEqual(tree_snapshot(app), before)
            forced = self._run(tpl, app, "--apply-diverged")
            self.assertEqual(forced.returncode, 0, msg=fmt(forced))
            self.assertTrue((app / "lib/core/new.dart").exists())


    def test_new_script_is_added_executable(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_plan_") as raw:
            root = Path(raw).resolve()
            tpl = self._template(root)
            script = tpl / "scripts" / "new_tool.sh"
            script.write_text("echo new\n")
            script.chmod(0o755)
            run_command(["git", "add", "-A"], cwd=tpl)
            run_command(["git", *self.IDENT, "commit", "-qm", "c3"], cwd=tpl)
            app = self._app(root, {})
            result = run_command(
                ["uv", "run", "--no-project", str(self.HELPER), "--template", str(tpl),
                 "--app", str(app), "--base", "HEAD~2"],
                cwd=app,
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            added = app / "scripts" / "new_tool.sh"
            self.assertTrue(added.exists(), msg=result.stdout)
            self.assertTrue(os.access(added, os.X_OK), "new scripts must stay executable")

    def test_base_newer_than_head_is_refused(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_plan_") as raw:
            root = Path(raw).resolve()
            tpl = self._template(root)
            app = self._app(root, {})
            before = tree_snapshot(app)
            result = run_command(
                ["uv", "run", "--no-project", str(self.HELPER), "--template", str(tpl),
                 "--app", str(app), "--base", "HEAD", "--head", "HEAD~1"],
                cwd=app,
            )
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("not an ancestor", result.stderr)
            self.assertEqual(tree_snapshot(app), before)

    def test_corrupt_stamp_is_a_clear_error(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_plan_") as raw:
            root = Path(raw).resolve()
            tpl = self._template(root)
            app = self._app(root, {})
            (app / ".flutterforge.json").write_text("{not json")
            run_command(["git", "add", "-A"], cwd=app)
            run_command(["git", *self.IDENT, "commit", "-qm", "stamp"], cwd=app)
            result = run_command(
                ["uv", "run", "--no-project", str(self.HELPER), "--template", str(tpl),
                 "--app", str(app), "--dry-run"],
                cwd=app,
            )
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("not valid JSON", result.stderr)
            self.assertNotIn("Traceback", result.stderr)


class TestUpgradeHelper(unittest.TestCase):
    """prepare_upgrade.py (flutterforge-upgrade skill) against this repository's
    own committed history: base detection, 3-way staging, and the stamp."""

    HELPER = REPO_ROOT / ".agents" / "skills" / "flutterforge-upgrade" / "prepare_upgrade.py"
    BASE_OFFSET = "HEAD~3"

    @classmethod
    def setUpClass(cls) -> None:
        probe = run_command(["git", "rev-parse", cls.BASE_OFFSET], cwd=REPO_ROOT)
        if probe.returncode != 0:
            raise unittest.SkipTest("needs template git history (shallow clone?)")
        cls.base = probe.stdout.strip()
        cls.head = run_command(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT).stdout.strip()
        import importlib.util

        spec = importlib.util.spec_from_file_location("prepare_upgrade", cls.HELPER)
        assert spec is not None and spec.loader is not None
        cls.helper = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.helper)

    def _make_app(self, root: Path, rev: str) -> Path:
        app = root / "old_app"
        app.mkdir()
        self.helper.build_tree(REPO_ROOT, rev, "demo_app", app, True)
        (app / "pubspec.yaml").write_text("name: demo_app\n")
        for command in (
            ["git", "init", "-q"],
            ["git", "add", "-A"],
            ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "generated"],
        ):
            self.assertEqual(run_command(command, cwd=app).returncode, 0)
        return app

    def _upgrade(self, app: Path, *extra: str) -> subprocess.CompletedProcess:
        return run_command(
            ["uv", "run", "--no-project", str(self.HELPER), "--template", str(REPO_ROOT),
             "--app", str(app), *extra],
            cwd=app,
            timeout=SLOW_TIMEOUT,
        )

    def _tree(self, rev: str, root: Path) -> dict[str, bytes]:
        out = Path(tempfile.mkdtemp(prefix=f"tree_{rev[:7]}_", dir=root))
        self.helper.build_tree(REPO_ROOT, rev, "demo_app", out, True)
        return {
            str(p.relative_to(out)): p.read_bytes()
            for p in out.rglob("*")
            if p.is_file() and p.name != "README.md"
        }

    def test_detected_base_ships_the_same_files_as_the_real_base(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_upgrade_") as raw:
            root = Path(raw).resolve()
            app = self._make_app(root, self.base)
            result = self._upgrade(app, "--dry-run")
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            detected = re.search(r"^base:\s+([0-9a-f]+)", result.stdout, re.M)
            assert detected is not None, result.stdout
            full = run_command(["git", "rev-parse", detected.group(1)], cwd=REPO_ROOT).stdout.strip()
            # Ties are allowed, but only between commits shipping identical files.
            self.assertEqual(self._tree(full, root), self._tree(self.base, root))

    def test_upgrade_stages_without_committing_and_keeps_customizations(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_upgrade_") as raw:
            app = self._make_app(Path(raw).resolve(), self.base)
            custom = app / "scripts" / "fverify.sh"
            custom.write_text(custom.read_text() + "\n# app customization\n")
            run_command(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit",
                         "-qam", "customize"], cwd=app)
            before = run_command(["git", "rev-parse", "HEAD"], cwd=app).stdout

            result = self._upgrade(app, "--base", self.base)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(run_command(["git", "rev-parse", "HEAD"], cwd=app).stdout, before)
            self.assertIn("# app customization", custom.read_text())
            stamp = json.loads((app / ".flutterforge.json").read_text())
            self.assertEqual(stamp["templateCommit"], self.head)

    def test_untracked_files_do_not_block_the_upgrade(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_upgrade_") as raw:
            app = self._make_app(Path(raw).resolve(), self.base)
            notes = app / "ux-audit" / "report.md"
            notes.parent.mkdir()
            notes.write_text("# audit\n")
            result = self._upgrade(app, "--base", self.base)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(notes.read_text(), "# audit\n")

    def test_reference_tree_without_counter_builds_at_head(self) -> None:
        """Apps that removed the Counter demo: the helper replays
        remove_counter.sh in a reference tree that is not a Flutter app."""
        with tempfile.TemporaryDirectory(prefix="forge_upgrade_") as raw:
            out = Path(raw) / "tree"
            out.mkdir()
            self.helper.build_tree(REPO_ROOT, self.head, "demo_app", out, False)
            self.assertFalse((out / "lib" / "features" / "counter").exists())

    def test_stamp_at_head_reports_up_to_date(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_upgrade_") as raw:
            app = self._make_app(Path(raw).resolve(), self.head)
            (app / ".flutterforge.json").write_text(json.dumps({"templateCommit": self.head}))
            run_command(["git", "add", "-A"], cwd=app)
            run_command(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit",
                         "-qm", "stamp"], cwd=app)
            result = self._upgrade(app)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("Already up to date.", result.stdout)

    def _stamped_app(self, root: Path, commit: str) -> Path:
        app = self._make_app(root, self.base)
        (app / ".flutterforge.json").write_text(json.dumps({"templateCommit": commit}))
        run_command(["git", "add", "-A"], cwd=app)
        run_command(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit",
                     "-qm", "stamp"], cwd=app)
        return app

    def test_unresolvable_stamp_commit_is_an_error_not_up_to_date(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_upgrade_") as raw:
            app = self._stamped_app(Path(raw).resolve(), "0" * 40)
            result = self._upgrade(app, "--dry-run")
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertNotIn("Already up to date.", result.stdout)
            self.assertIn("not in this template checkout", result.stderr)

    def test_shallow_template_clone_is_refused(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_upgrade_") as raw:
            root = Path(raw).resolve()
            app = self._stamped_app(root, self.base)
            shallow = root / "shallow_template"
            clone = run_command(
                ["git", "clone", "-q", "--depth", "1", f"file://{REPO_ROOT}", str(shallow)],
                cwd=root,
            )
            self.assertEqual(clone.returncode, 0, msg=fmt(clone))
            result = run_command(
                ["uv", "run", "--no-project", str(self.HELPER), "--template", str(shallow),
                 "--app", str(app), "--dry-run"],
                cwd=app,
                timeout=SLOW_TIMEOUT,
            )
            self.assertNotEqual(result.returncode, 0, msg=fmt(result))
            self.assertNotIn("Already up to date.", result.stdout)
            self.assertIn("shallow clone", result.stderr)


class TestSyncSkillsTargets(unittest.TestCase):
    """sync_skills.sh --user from an (older) app never writes through a user
    skill symlink into another checkout's canonical .agents/skills, and syncs
    every skill file, not only Markdown."""

    def test_symlinked_canonical_source_is_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_sync_") as raw:
            root = Path(raw).resolve()
            app = root / "app"
            (app / "scripts").mkdir(parents=True)
            shutil.copytree(REPO_ROOT / ".agents", app / ".agents")
            shutil.copy(REPO_ROOT / "scripts" / "sync_skills.sh", app / "scripts")
            old = app / ".agents/skills/flutter-audit/SKILL.md"
            old.write_text(old.read_text() + "\n<!-- older app copy -->\n")

            canonical = root / "other_template/.agents/skills/flutter-audit"
            shutil.copytree(REPO_ROOT / ".agents/skills/flutter-audit", canonical)
            pristine = (canonical / "SKILL.md").read_bytes()
            home = root / "home"
            (home / ".agents/skills").mkdir(parents=True)
            (home / ".claude/skills").mkdir(parents=True)
            (home / ".agents/skills/flutter-audit").symlink_to(canonical)
            user_copy = home / ".agents/skills/flutterforge-upgrade"
            user_copy.mkdir()
            (user_copy / "SKILL.md").write_text("stale\n")

            env = dict(os.environ, HOME=str(home))
            result = subprocess.run(
                ["bash", "scripts/sync_skills.sh", "--user"],
                cwd=app, env=env, capture_output=True, text=True, timeout=COMMAND_TIMEOUT,
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual((canonical / "SKILL.md").read_bytes(), pristine)
            self.assertIn("another checkout's canonical source", result.stdout)
            # A real user copy is synchronized, helper script (and its mode) included.
            helper = user_copy / "prepare_upgrade.py"
            self.assertTrue(helper.exists(), msg=result.stdout)
            self.assertEqual(
                helper.stat().st_mode & 0o777,
                (app / ".agents/skills/flutterforge-upgrade/prepare_upgrade.py").stat().st_mode & 0o777,
            )


class TestVerifyTemplateScript(unittest.TestCase):
    """The root verification entry point obeys its own contract."""

    def test_exists_executable_and_parses(self) -> None:
        script = REPO_ROOT / "scripts" / "verify_template.sh"
        self.assertTrue(script.exists())
        self.assertTrue(os.access(script, os.X_OK))
        result = run_command([SYSTEM_BASH, "-n", str(script)], cwd=REPO_ROOT)
        self.assertEqual(result.returncode, 0, msg=fmt(result))

    def test_does_not_invoke_itself(self) -> None:
        """Template verification must never recursively call itself."""
        script = REPO_ROOT / "scripts" / "verify_template.sh"
        for lineno, line in enumerate(script.read_text().splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("#") or stripped.startswith("echo"):
                continue  # documentation/usage text only
            self.assertNotIn(
                "verify_template",
                stripped,
                msg=f"line {lineno} would make the script recursive",
            )

    def test_name_distinct_from_generated_app_gate(self) -> None:
        """Template verification and app verification must have distinct names."""
        self.assertTrue((REPO_ROOT / "scripts" / "verify_template.sh").exists())
        self.assertTrue((REPO_ROOT / "scripts" / "fverify.sh").exists())

    def test_fast_level_runs_green(self) -> None:
        """The documented one-command fast level works from any directory.

        Skipped when the harness itself is already running inside
        scripts/verify_template.sh (FORGE_VERIFY_WRAPPER=1) so the wrapper
        never re-enters itself.
        """
        if os.environ.get("FORGE_VERIFY_WRAPPER") == "1":
            self.skipTest("already running inside scripts/verify_template.sh")
        with tempfile.TemporaryDirectory(prefix="forge_vt_") as raw:
            result = run_command(
                ["bash", str(REPO_ROOT / "scripts" / "verify_template.sh")],
                cwd=Path(raw).resolve(),
                timeout=600,
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("fast suite ✓", result.stdout)


class TestPackageSpecs(unittest.TestCase):
    """packages_to_add.json carries constrained (major-pinned) dependency specs."""

    SPEC_PATTERN = re.compile(r"^[a-z_][a-z0-9_]*:\^[0-9]+\.[0-9]+(\.[0-9]+)?$")

    def test_every_entry_is_a_major_pinned_spec(self) -> None:
        data = json.loads((REPO_ROOT / "packages_to_add.json").read_text())
        for section in ("dependencies", "dev_dependencies"):
            self.assertIn(section, data)
            for entry in data[section]:
                with self.subTest(entry=entry):
                    self.assertRegex(
                        entry,
                        self.SPEC_PATTERN,
                        msg="entries must look like 'package:^major.minor' "
                        "(ranges are established empirically — see "
                        "docs/compatibility.md)",
                    )

    def test_template_stack_present(self) -> None:
        data = json.loads((REPO_ROOT / "packages_to_add.json").read_text())
        joined = " ".join(data["dependencies"] + data["dev_dependencies"])
        for package in (
            "flutter_bloc",
            "go_router",
            "freezed",
            "freezed_annotation",
            "get_it",
            "fpdart",
            "bloc_test",
            "mocktail",
            "material_ui",
            "cupertino_ui",
        ):
            self.assertIn(f"{package}:", joined)


class TestGeneratedGitignore(unittest.TestCase):
    """template-gitignore never swallows app source: a feature named after a
    generic tool directory (build, out, gen, bin, tags, ...) stays tracked,
    while the real build/generated outputs stay ignored."""

    FEATURE_NAMES = ("bin", "build", "captures", "freeline", "gen", "out", "proguard", "tags")

    def setUp(self) -> None:
        if shutil.which("git") is None:
            self.skipTest("git not on PATH")
        self.tmp = tempfile.TemporaryDirectory(prefix="forge-gitignore-")
        self.root = Path(self.tmp.name)
        subprocess.run(["git", "init", "-q"], cwd=self.root, check=True)
        shutil.copy(REPO_ROOT / "template-gitignore", self.root / ".gitignore")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _ignored(self, paths: list[str]) -> set[str]:
        for rel in paths:
            target = self.root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.touch()
        result = subprocess.run(
            ["git", "check-ignore", *paths], cwd=self.root, capture_output=True, text=True
        )
        return set(result.stdout.split())

    def test_features_named_like_tool_directories_are_tracked(self) -> None:
        paths = [
            f"{tree}/features/{name}/{name}.dart"
            for name in self.FEATURE_NAMES
            for tree in ("lib", "test")
        ]
        self.assertEqual(self._ignored(paths), set())

    def test_pubspec_lock_is_committed(self) -> None:
        self.assertEqual(self._ignored(["pubspec.lock"]), set())

    def test_build_and_generated_outputs_stay_ignored(self) -> None:
        paths = [
            "build/app.dill",
            "android/app/build/out.apk",
            "ios/build/x.o",
            "lib/core/l10n/generated/app_localizations.dart",
        ]
        self.assertEqual(self._ignored(paths), set(paths))


class TestRemoveCounterHarmless(unittest.TestCase):
    """remove_counter.sh on an app without the counter is a harmless no-op."""

    def test_repeated_removal_outside_full_feature_is_harmless(self) -> None:
        if shutil.which("uv") is None:
            self.skipTest("uv is not on PATH")
        with tempfile.TemporaryDirectory(prefix="forge_rmctr_") as raw:
            app = Path(raw).resolve() / "app"
            (app / "lib").mkdir(parents=True)
            (app / "pubspec.yaml").write_text("name: fake_app\ndescription: x\n")
            sentinel = app / "lib" / "user_edit.dart"
            sentinel.write_text("// precious user work\n")
            for attempt in ("first", "second"):
                with self.subTest(attempt=attempt):
                    result = run_command(
                        ["bash", str(REPO_ROOT / "remove_counter.sh")], cwd=app
                    )
                    self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertEqual(sentinel.read_text(), "// precious user work\n")
            self.assertEqual(
                (app / "pubspec.yaml").read_text(),
                "name: fake_app\ndescription: x\n",
            )


    def test_user_feature_with_counter_in_name_stays_wired_and_unused_keys_removed(self) -> None:
        if shutil.which("uv") is None:
            self.skipTest("uv is not on PATH")
        with tempfile.TemporaryDirectory(prefix="forge_rmctr2_") as raw:
            app = Path(raw).resolve() / "app"
            files = {
                "pubspec.yaml": "name: app\n",
                "lib/core/di/service_locator.dart": (
                    "import '../../features/counter/counter_module.dart';\n"
                    "import '../../features/counter/data/datasources/counter_local_datasource.dart';\n"
                    "import '../../features/step_counter/step_counter_module.dart';\n"
                    "Future<void> setupServiceLocator({\n"
                    "  ICounterLocalDataSource? counterLocalDataSourceOverride,\n"
                    "}) async {\n"
                    "  registerCounterFeature(\n    getIt,\n    localDataSource: counterLocalDataSourceOverride,\n  );\n"
                    "  registerStepCounterFeature(getIt);\n"
                    "  // fgen:register-features\n}\n"
                ),
                "lib/core/router/app_router.dart": (
                    "import '../../features/counter/counter_module.dart';\n"
                    "import '../../features/step_counter/step_counter_module.dart';\n"
                    "final r = [\n  ...counterRoutes(getIt),\n  ...stepCounterRoutes(getIt),\n];\n"
                ),
                "test/core/di/service_locator_test.dart": (
                    "import 'package:app/features/counter/data/repositories/counter_repository_impl.dart';\n"
                    "import 'package:app/features/step_counter/data/repositories/step_counter_repository_impl.dart';\n"
                    "void main() {\n  expect(getIt<ICounterRepository>(), isA<CounterRepository>());\n"
                    "  expect(getIt<IStepCounterRepository>(), isA<StepCounterRepository>());\n}\n"
                ),
                "lib/features/step_counter/step_counter_module.dart": "String k = l10n.reset;\n",
                "lib/core/l10n/app_localizations_en.arb": (
                    '{\n  "@@locale": "en",\n  "counterTitle": "Counter Demo",\n  "@counterTitle": {\n    "description": "d"\n  },\n'
                    '  "reset": "Reset",\n  "count": "Count",\n  "keep": "Keep"\n}\n'
                ),
                "lib/core/l10n/app_localizations_fr.arb": (
                    '{\n  "@@locale": "fr",\n  "counterTitle": "Demo",\n  "reset": "R",\n  "count": "C",\n  "keep": "K"\n}\n'
                ),
            }
            for rel, text in files.items():
                (app / rel).parent.mkdir(parents=True, exist_ok=True)
                (app / rel).write_text(text)
            env, log = fake_tool_env(app.parent)
            outputs = []
            for _ in range(2):
                result = subprocess.run(
                    ["bash", str(REPO_ROOT / "remove_counter.sh")], cwd=str(app), env=env,
                    capture_output=True, text=True, timeout=COMMAND_TIMEOUT,
                )
                self.assertEqual(result.returncode, 0, msg=fmt(result))
                outputs.append({rel: (app / rel).read_text() for rel in files})
            self.assertEqual(outputs[0], outputs[1])
            locator = (app / "lib/core/di/service_locator.dart").read_text()
            self.assertIn("step_counter_module.dart", locator)
            self.assertIn("registerStepCounterFeature(getIt);", locator)
            self.assertNotIn("features/counter/", locator)
            self.assertNotIn("registerCounterFeature", locator)
            self.assertNotIn("counterLocalDataSourceOverride", locator)
            router = (app / "lib/core/router/app_router.dart").read_text()
            self.assertIn("stepCounterRoutes(getIt)", router)
            self.assertNotIn("counterRoutes(getIt),\n  ...step", router)
            self.assertNotIn("features/counter/", router)
            smoke = (app / "test/core/di/service_locator_test.dart").read_text()
            self.assertIn("IStepCounterRepository", smoke)
            self.assertNotIn("ICounterRepository", smoke)
            en = json.loads((app / "lib/core/l10n/app_localizations_en.arb").read_text())
            fr = json.loads((app / "lib/core/l10n/app_localizations_fr.arb").read_text())
            self.assertEqual(list(en), ["@@locale", "reset", "keep"])
            self.assertEqual(list(fr), ["@@locale", "reset", "keep"])
            self.assertTrue(any("gen-l10n" in inv for inv in read_invocations(log)))


# ----------------------------------------------------------------------------------
# Slow: real Flutter end-to-end (create, publish, verify from FINAL path, fgen)
# ----------------------------------------------------------------------------------


# ----------------------------------------------------------------------------------
# Skill drift: app-facing skills must name things that exist (docs/maintaining.md)
# ----------------------------------------------------------------------------------

DRIFT_SKILLS = ("flutter-architecture", "flutter-testing")
# Paths the skills name on purpose although the template does not contain them.
ILLUSTRATIVE_PATHS = {
    "lib/app_state/",  # created by an app once it has app-wide state
    "lib/shared/",  # example of a folder the checker treats as core
    "lib/utils/",  # same
}
# Backticked class names that are examples, or API the template does not use.
ILLUSTRATIVE_CLASSES = {"BlocListener", "MultiBlocListener", "MockCubit", "StreamController"}
COMPILE_MARKER = "<!-- compile -->"


def skill_markdown(root: Path) -> list[Path]:
    return sorted(
        path
        for skill in DRIFT_SKILLS
        for path in (root / ".agents" / "skills" / skill).rglob("*.md")
    )


def inline_spans(text: str) -> list[tuple[int, str]]:
    """(line number, content) of each backticked span outside fenced blocks."""
    prose, fenced = [], False
    for line in text.split("\n"):
        is_fence = line.lstrip().startswith("```")
        prose.append("" if fenced or is_fence else line)
        fenced ^= is_fence
    joined = "\n".join(prose)
    # A span may wrap onto the next line, but never across a blank one.
    return [
        (joined.count("\n", 0, match.start()) + 1, match.group(1))
        for match in re.finditer(r"`((?:[^`\n]|\n(?![ \t]*\n))+)`", joined)
    ]


def missing_skill_paths(root: Path) -> list[str]:
    """`file:line: path` for each backticked repo path that does not exist."""
    misses = []
    for source in skill_markdown(root):
        for line, span in inline_spans(source.read_text()):
            for token in span.split():
                token = token.removeprefix("./")
                if not token.startswith(("lib/", "test/", "scripts/")):
                    continue
                if any(mark in token for mark in ("<f>", "<name>", "X", "[feature]", "...")):
                    continue
                token = token.rstrip(".,:;)")
                if token in ILLUSTRATIVE_PATHS:
                    continue
                found = any(root.glob(token)) if "*" in token else (root / token).exists()
                if not found:
                    misses.append(f"{source.relative_to(root)}:{line}: {token}")
    return misses


def missing_skill_classes(root: Path) -> list[str]:
    """`file:line: Name` for each backticked class absent from lib/ and test/."""
    code = "\n".join(
        path.read_text() for top in ("lib", "test") for path in (root / top).rglob("*.dart")
    )
    known = set(re.findall(r"\w+", code))
    misses = []
    for source in skill_markdown(root):
        for line, span in inline_spans(source.read_text()):
            # `Name`, `Name<T>`, `Name.member()`: PascalCase head only.
            match = re.fullmatch(r"([A-Z]\w*[a-z]\w*)(?:[<.(].*)?", span, re.DOTALL)
            if match and match.group(1) not in known | ILLUSTRATIVE_CLASSES:
                misses.append(f"{source.relative_to(root)}:{line}: {match.group(1)}")
    return misses


def compile_blocks(root: Path) -> list[tuple[str, str]]:
    """(`file:line`, source) of each Dart block preceded by COMPILE_MARKER."""
    blocks = []
    for source in skill_markdown(root):
        lines = source.read_text().split("\n")
        for index, line in enumerate(lines):
            if line.strip() != COMPILE_MARKER:
                continue
            where = f"{source.relative_to(root)}:{index + 1}"
            fence = lines[index + 1] if index + 1 < len(lines) else ""
            if fence.strip() != "```dart":
                raise ValueError(f"{where}: {COMPILE_MARKER} must be right before a ```dart fence")
            indent = len(fence) - len(fence.lstrip())
            body = []
            for inner in lines[index + 2 :]:
                if inner.strip() == "```":
                    break
                body.append(inner[indent:])
            else:
                raise ValueError(f"{where}: unterminated ```dart fence")
            blocks.append((where, "\n".join(body) + "\n"))
    return blocks


def analyze_compile_blocks(blocks: list[tuple[str, str]], app: Path, package: str) -> subprocess.CompletedProcess:
    """`dart analyze` on the blocks, one library each, inside a generated app."""
    destination = app / "test" / "skill_snippets"
    destination.mkdir()
    try:
        for where, body in blocks:
            name = re.sub(r"\W+", "_", where).strip("_").lower() + ".dart"
            body = body.replace("package:my_flutter_app/", f"package:{package}/")
            (destination / name).write_text(f"// {where}\n{body}")
        return run_command([REAL_DART, "analyze", "test/skill_snippets"], cwd=app, timeout=SLOW_TIMEOUT)
    finally:
        shutil.rmtree(destination)


class TestSkillDrift(unittest.TestCase):
    """The app-facing skills only name paths and classes that exist."""

    def test_backticked_paths_exist(self) -> None:
        misses = missing_skill_paths(REPO_ROOT)
        self.assertEqual(misses, [], "skills name missing paths:\n" + "\n".join(misses))

    def test_backticked_classes_exist(self) -> None:
        misses = missing_skill_classes(REPO_ROOT)
        self.assertEqual(
            misses,
            [],
            "skills name unknown classes (fix the skill, or add an example name to "
            "ILLUSTRATIVE_CLASSES):\n" + "\n".join(misses),
        )

    def test_compile_markers_are_well_formed(self) -> None:
        compile_blocks(REPO_ROOT)

    def test_checker_reports_drift_with_file_and_line(self) -> None:
        with tempfile.TemporaryDirectory(prefix="forge_drift_") as raw:
            root = Path(raw)
            skill = root / ".agents/skills/flutter-testing"
            skill.mkdir(parents=True)
            (root / "lib").mkdir()
            (root / "lib/real.dart").write_text("class RealCubit {}\n")
            (root / "scripts").mkdir()
            (root / "scripts/ok.sh").write_text("")
            (skill / "SKILL.md").write_text(
                "`lib/real.dart`, `RealCubit`, `./scripts/ok.sh --fix`, `scripts/*.sh`\n"
                "`lib/<f>/a.dart` `test/...` `lib/shared/`\n"
                "```dart\n// `lib/in_fence.dart` `FenceCubit`\n```\n"
                "Run `./scripts/gone.sh name`, see `lib/gone.dart`,\n"
                "then `GoneCubit<T>`.\n"
                "<!-- compile -->\n"
                "  ```dart\n  int a = 1;\n  ```\n"
            )
            name = ".agents/skills/flutter-testing/SKILL.md"
            self.assertEqual(
                missing_skill_paths(root),
                [f"{name}:6: scripts/gone.sh", f"{name}:6: lib/gone.dart"],
            )
            self.assertEqual(missing_skill_classes(root), [f"{name}:7: GoneCubit"])
            self.assertEqual(compile_blocks(root), [(f"{name}:8", "int a = 1;\n")])

            (skill / "SKILL.md").write_text("<!-- compile -->\n\n```dart\n```\n")
            with self.assertRaisesRegex(ValueError, "SKILL.md:1: .*right before"):
                compile_blocks(root)


class TestFlayoutSummary(unittest.TestCase):
    """flayout.py on canned `flutter test --file-reporter json:` reports."""

    SCRIPT = str(REPO_ROOT / "scripts" / "flayout.py")

    @staticmethod
    def events(tests: list[dict]) -> str:
        """Builds a report: tests are dicts name/result/print/error/load."""
        lines = [{"type": "suite", "suite": {"id": 0, "path": "/app/test/features/home/home_layout_test.dart"}}]
        for index, spec in enumerate(tests, start=1):
            lines.append(
                {"type": "testStart", "test": {"id": index, "name": spec["name"], "suiteID": 0}}
            )
            if "print" in spec:
                lines.append({"type": "print", "testID": index, "messageType": "print", "message": spec["print"]})
            if "error" in spec:
                lines.append({"type": "error", "testID": index, "error": spec["error"], "stackTrace": "", "isFailure": False})
            lines.append(
                {"type": "testDone", "testID": index, "result": spec.get("result", "success"), "hidden": False, "skipped": False}
            )
        lines.append({"type": "done", "success": True})
        return "\n".join(json.dumps(line) for line in lines) + "\n"

    def summarize(self, tests: list[dict]):
        with tempfile.TemporaryDirectory(prefix="forge-flayout-") as raw:
            report = Path(raw) / "report.json"
            report.write_text(self.events(tests))
            return run_command(
                ["uv", "run", "--no-project", self.SCRIPT, str(report), "--log", "LOGPATH"], cwd=Path(raw)
            )

    def test_pass(self) -> None:
        result = self.summarize(
            [
                {"name": "loading /app/test/features/home/home_layout_test.dart"},
                {"name": "HomeScreen [320x568 en x1.0]"},
                {"name": "HomeScreen [390x844 fr x1.0]"},
            ]
        )
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertIn("Layout checks: 2 passed", result.stdout)
        self.assertNotIn("FAIL", result.stdout)

    def test_overflow_failure(self) -> None:
        printed = (
            "══╡ EXCEPTION CAUGHT BY RENDERING LIBRARY ╞═══\n"
            "The following assertion was thrown during layout:\n"
            "A RenderFlex overflowed by 20 pixels on the right.\n\nThe relevant error-causing widget was:\n  Row\n"
        )
        result = self.summarize(
            [
                {"name": "HomeScreen [390x844 fr x1.0]"},
                {
                    "name": "HomeScreen [320x568 en x1.0]",
                    "result": "error",
                    "print": printed,
                    "error": "Test failed. See exception logs above.\nThe test description was: x",
                },
                {
                    "name": "HomeScreen [390x844 en x1.0 rtl*]",
                    "result": "error",
                    "print": printed.replace("20", "6"),
                    "error": "Test failed. See exception logs above.",
                },
            ]
        )
        self.assertEqual(result.returncode, 1, msg=fmt(result))
        self.assertIn("Layout checks: 1 passed, 2 failed", result.stdout)
        self.assertIn("FAIL HomeScreen", result.stdout)
        self.assertIn("320x568 / en / x1.0", result.stdout)
        self.assertIn("390x844 / en / x1.0 / rtl*", result.stdout)
        self.assertIn("RenderFlex overflowed by 20 pixels on the right", result.stdout)
        self.assertIn("Log: LOGPATH", result.stdout)

    def test_compile_error_is_reported_once_with_next(self) -> None:
        text = (
            "Failed to load \"/app/test/features/home/home_layout_test.dart\": Compilation failed for "
            "testPath=/app/test/features/home/home_layout_test.dart: "
            "test/features/home/home_layout_test.dart:20:3: Error: Method not found: 'testLayoutX'."
        )
        result = self.summarize(
            [
                {"name": "loading /app/test/features/home/home_layout_test.dart", "result": "error", "error": text},
                {"name": "loading /app/test/features/home/other_layout_test.dart", "result": "error", "error": text},
            ]
        )
        self.assertEqual(result.returncode, 1, msg=fmt(result))
        self.assertIn("did not compile", result.stdout)
        self.assertEqual(result.stdout.count("Method not found"), 1)
        self.assertIn("Next:", result.stdout)

    def test_non_overflow_failure_shows_its_message(self) -> None:
        printed = (
            "══╡ EXCEPTION CAUGHT BY FLUTTER TEST FRAMEWORK ╞═══\n"
            "The following TestFailure was thrown running a test:\n"
            "layout tests would measure with the test font: the theme's font 'X' is not bundled. Set\n"
            "ThemeData.fontFamily to a bundled family.\n\nWhen the exception was thrown, this was the stack:\n"
        )
        result = self.summarize(
            [
                {
                    "name": "HomeScreen [320x568 en x1.0]",
                    "result": "error",
                    "print": printed,
                    "error": "Test failed. See exception logs above.",
                }
            ]
        )
        self.assertEqual(result.returncode, 1, msg=fmt(result))
        self.assertIn("font 'X' is not bundled. Set ThemeData.fontFamily to a bundled family.", result.stdout)
        self.assertNotIn("Test failed", result.stdout)


class TestGeneratedAppEndToEnd(unittest.TestCase):
    """Real subprocess smoke test: the whole generator workflow with Flutter."""

    @classmethod
    def setUpClass(cls) -> None:
        if os.environ.get("FORGE_SKIP_SLOW") == "1":
            raise unittest.SkipTest("FORGE_SKIP_SLOW=1 — skipping real Flutter end-to-end tests")
        if shutil.which("flutter") is None:
            raise unittest.SkipTest("flutter is not on PATH — skipping real Flutter end-to-end tests")
        cls._tmp = tempfile.TemporaryDirectory(prefix="forge e2e parent ")
        cls.addClassCleanup(cls._tmp.cleanup)
        cls.parent = Path(cls._tmp.name).resolve()  # parent path contains a space
        cls.app = cls.parent / "smoke_app"
        print(f"\n[e2e] creating app in '{cls.parent}' (several minutes)...")
        cls.create_result = run_generator(
            [
                "--no-open",
                "--org=com.example.forge",
                "--platforms=linux,android",
                "--description=Forge smoke test app",
                "smoke_app",
            ],
            cwd=cls.parent,
            timeout=SLOW_TIMEOUT,
        )
        artifacts = os.environ.get("FORGE_ARTIFACTS_DIR")
        if artifacts:
            directory = Path(artifacts)
            directory.mkdir(parents=True, exist_ok=True)
            (directory / "creation.log").write_text(
                cls.create_result.stdout + "\n--- stderr ---\n" + cls.create_result.stderr
            )
        if cls.create_result.returncode != 0:
            raise AssertionError("Baseline generation failed; dependent smoke steps cannot run." + fmt(cls.create_result))

    def test_00_creation_succeeds_with_correct_metadata(self) -> None:
        result = self.create_result
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertIn("Project setup complete", result.stdout)

        pubspec = (self.app / "pubspec.yaml").read_text()
        self.assertIn("name: smoke_app", pubspec)
        # A supplied --description is preserved verbatim (flutter quotes it).
        self.assertIn('description: "Forge smoke test app"', pubspec)

        # Organization applied (android kotlin sources).
        self.assertTrue(
            (
                self.app
                / "android"
                / "app"
                / "src"
                / "main"
                / "kotlin"
                / "com"
                / "example"
                / "forge"
                / "smoke_app"
                / "MainActivity.kt"
            ).exists(),
            "expected com.example.forge kotlin sources",
        )

        # The placeholder is gone from every template-owned text path.
        for relative in ["lib", "test", "README.md"]:
            for path in (self.app / relative).rglob("*"):
                if path.is_file() and path.suffix in {".dart", ".md", ".yaml", ".arb"}:
                    self.assertNotIn(
                        "my_flutter_app",
                        path.read_text(errors="replace"),
                        msg=f"placeholder found in {path}",
                    )

        # The staging directory is gone after publication.
        retained = [p for p in self.parent.iterdir() if p.name.startswith(".flutterforge-stage-")]
        self.assertEqual(retained, [])
        self.assertTrue((self.app / "lib" / "features" / "counter").exists())

    def test_10_final_path_verification_passes(self) -> None:
        """The published app is verified from its FINAL path, after staging moved."""
        self.assertEqual(self.create_result.returncode, 0, msg=fmt(self.create_result))
        dart = shutil.which("dart")
        assert dart is not None
        for command in (
            ["flutter", "pub", "get"],
            [dart, "fix", "--apply"],
            [dart, "format", "."],
            ["bash", "scripts/fverify.sh"],
        ):
            print(f"[e2e] final-path verification: {' '.join(command)}")
            result = run_command(command, cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(
                result.returncode,
                0,
                msg=f"command failed: {' '.join(command)}\n{fmt(result)}",
            )

    def test_11_checker_selftests_pass_in_generated_app(self) -> None:
        """The checker's regression fixtures are not shipped, but they must pass
        against the checker a generated app actually contains."""
        self.assertFalse((self.app / "test" / "architecture_checker_test.dart").exists())
        self.assertTrue((self.app / "test" / "architecture_test.dart").exists())
        destination = self.app / "test" / "checker_selftest"
        shutil.copytree(REPO_ROOT / "tools" / "checker_tests", destination)
        try:
            result = run_command(
                ["flutter", "test", "--reporter", "failures-only", "test/checker_selftest"],
                cwd=self.app,
                timeout=SLOW_TIMEOUT,
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
        finally:
            shutil.rmtree(destination)

    def test_12_skill_snippets_compile_in_generated_app(self) -> None:
        """Marked skill blocks analyze clean; a broken one is caught.

        The two probes keep the mechanism proven while no skill block is marked.
        """
        good = (
            "SKILL.md:probe",
            "import 'package:my_flutter_app/core/models/failure.dart';\n"
            "const Failure probe = Failure.unauthorized();\n",
        )
        result = analyze_compile_blocks([good, *compile_blocks(REPO_ROOT)], self.app, "smoke_app")
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        broken = ("SKILL.md:broken", "const int probe = missingName;\n")
        result = analyze_compile_blocks([broken], self.app, "smoke_app")
        self.assertNotEqual(result.returncode, 0, msg=fmt(result))
        self.assertIn("missingName", result.stdout)

    def test_13_fstr_rename_resolves_references_with_the_analyzer(self) -> None:
        """tools/fdart_tests/: getter, method with a placeholder, tear-off,
        l10n as local variable / of(context) / field / generated subclass; a
        second AppLocalizations class stays untouched and a dynamic receiver
        is listed, never edited. After --apply the analyzer is clean and the
        app's tests pass."""
        fixture = REPO_ROOT / "tools" / "fdart_tests" / "fixture"
        l10n_dir = self.app / "lib" / "core" / "l10n"
        arb_before = {path: path.read_bytes() for path in l10n_dir.glob("*.arb")}
        added = [self.app / "lib" / "fdart_fixture", self.app / "test" / "fdart_fixture_test.dart"]
        try:
            for source in sorted(fixture.rglob("*.dart")):
                target = self.app / source.relative_to(fixture)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(source.read_text().replace("__APP__", "smoke_app"))
            result = run_command(
                ["bash", "scripts/fstr.sh", "fixtureTitle", "Titre fixture", "Fixture title",
                 "fixtureCount", "{count} objets fixture", "{count} fixture items",
                 "fixtureUnused", "Inutilise", "Unused"],
                cwd=self.app, timeout=SLOW_TIMEOUT,
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))

            usage = self.app / "lib" / "fdart_fixture" / "fixture_usage.dart"
            before = usage.read_text()
            preview = run_command(
                ["bash", "scripts/fstr.sh", "--rename", "fixtureTitle", "fixtureHeading"],
                cwd=self.app, timeout=SLOW_TIMEOUT,
            )
            self.assertEqual(preview.returncode, 0, msg=fmt(preview))
            self.assertEqual(usage.read_text(), before, "the preview writes nothing")
            self.assertIn("Dart edits (7 in 2 file(s))", preview.stdout)
            self.assertIn("[dynamic-receiver]", preview.stdout)
            self.assertIn("[string-literal]", preview.stdout)

            # The unused key has no Dart reference at all: it must still rename.
            for old, new, edits in (
                ("fixtureUnused", "fixtureSpare", 0),
                ("fixtureTitle", "fixtureHeading", 7),
                ("fixtureCount", "fixtureTotal", 6),
            ):
                applied = run_command(
                    ["bash", "scripts/fstr.sh", "--rename", old, new, "--apply"],
                    cwd=self.app, timeout=SLOW_TIMEOUT,
                )
                self.assertEqual(applied.returncode, 0, msg=fmt(applied))
                self.assertIn(f"FSTR ok renamed={old}->{new} arb_files=2 dart_edits={edits}", applied.stdout)

            # A key edited into the ARB files by hand, with no gen-l10n run: the
            # generated class lacks it, so the rename refuses and writes nothing.
            for path in l10n_dir.glob("*.arb"):
                data = json.loads(path.read_text())
                data["fixtureStale"] = "x"
                path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            stale_before = {path: path.read_bytes() for path in l10n_dir.glob("*.arb")}
            stale = run_command(
                ["bash", "scripts/fstr.sh", "--rename", "fixtureStale", "fixtureFresh", "--apply"],
                cwd=self.app, timeout=SLOW_TIMEOUT,
            )
            self.assertEqual(stale.returncode, 1, msg=fmt(stale))
            self.assertIn("fcodegen.sh --l10n", stale.stderr)
            self.assertEqual({path: path.read_bytes() for path in l10n_dir.glob("*.arb")}, stale_before)
            for path in l10n_dir.glob("*.arb"):
                data = json.loads(path.read_text())
                del data["fixtureStale"]
                path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")

            after = usage.read_text()
            self.assertIn("l10n.fixtureHeading", after)
            self.assertIn("AppLocalizations.of(context).fixtureTotal(2)", after)
            self.assertIn("get countTearOff => l10n.fixtureTotal;", after)
            self.assertIn("AppLocalizationsEn().fixtureHeading", after)
            # The second AppLocalizations class and the by-hand references stay.
            self.assertIn("o.fixtureTitle + o.fixtureCount(1)", after)
            self.assertIn("d.fixtureTitle as String", after)
            self.assertIn("'fixtureTitle'", after)
            # The test double outside the generated folder follows the key.
            double = (self.app / "test" / "fdart_fixture_test.dart").read_text()
            self.assertIn("String get fixtureHeading => 'stub title';", double)
            self.assertIn("String fixtureTotal(Object count) =>", double)
            other = (self.app / "lib" / "fdart_fixture" / "other_localizations.dart").read_text()
            self.assertEqual(
                other, (fixture / "lib" / "fdart_fixture" / "other_localizations.dart").read_text()
            )
            analyzed = run_command(["dart", "analyze", "lib", "test"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(analyzed.returncode, 0, msg=fmt(analyzed))
            tested = run_command(
                ["flutter", "test", "--reporter", "failures-only", "test/fdart_fixture_test.dart"],
                cwd=self.app, timeout=SLOW_TIMEOUT,
            )
            self.assertEqual(tested.returncode, 0, msg=fmt(tested))
        finally:
            for path in added:
                if path.is_dir():
                    shutil.rmtree(path)
                elif path.exists():
                    path.unlink()
            for path, content in arb_before.items():
                path.write_bytes(content)
            run_command(["flutter", "gen-l10n"], cwd=self.app, timeout=SLOW_TIMEOUT)

    def test_14_fmap_api_prints_public_contracts_from_the_barrel(self) -> None:
        """tools/fdart_tests/api_fixture: Freezed model, generic Future<Either>,
        multi-line signature, transitive exports with a cycle, show/hide, hidden
        private and @visibleForTesting members, no bodies, an unparsable file
        (named, others still printed), module functions absent. Plus a snapshot
        of the template's Home feature."""
        fixture = REPO_ROOT / "tools" / "fdart_tests" / "api_fixture"
        added = self.app / "lib" / "features" / "api_fixture"
        try:
            for source in sorted(fixture.rglob("*.dart")):
                target = self.app / source.relative_to(fixture)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(source.read_text().replace("__APP__", "smoke_app"))
            result = run_command(["bash", "scripts/fmap.sh", "api_fixture", "--api"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            out = result.stdout
            self.assertTrue(out.startswith("api_fixture \u2014 public API (6 files via api_fixture.dart)"), msg=out)
            # Freezed: the unnamed factory's parameters become fields.
            self.assertIn("abstract class Item {  // freezed\n  final int count;\n  final String label;\n  final bool flagged;", out)
            self.assertIn("factory Item.fromJson(Map<String, dynamic> json);", out)
            # Generic return type; multi-line signature folded onto one line.
            self.assertIn("Future<Either<Failure, List<Item>>> loadAll();", out)
            self.assertIn(
                "Future<Either<Failure, Map<String, List<T>>>> group<T extends Item>"
                "(String key, {required int limit, bool descending = false});", out)
            # Transitive exports with a cycle (cycle_a <-> cycle_b), each once.
            self.assertEqual(out.count("class CycleA "), 1, msg=out)
            self.assertIn("final class CycleB<T> {", out)
            self.assertIn("CycleA(this.name, {this.size = 3});", out)
            self.assertIn("enum ItemKind { small, large }", out)
            self.assertIn("String describeKind(ItemKind kind);", out)
            # show and hide.
            self.assertIn("class IItemRepository", out.replace("abstract ", ""))
            self.assertNotIn("IHiddenByShow", out)
            self.assertNotIn("HiddenThing", out)
            # Private and @visibleForTesting members, overrides, module functions.
            for hidden in ("_secret", "resetForTests", "testOnly", "_private", "_internal", "_hidden",
                           "_PrivateKind", "toString", "operator", "hashCode", "_privateHelper",
                           "registerApiFixtureFeature", "apiFixtureRoutes", "Item._"):
                self.assertNotIn(hidden, out)
            # No body or initializer text.
            for leaked in ("=>", "constructor body must not leak", "print(", "return ", "await "):
                self.assertNotIn(leaked, out)
            self.assertNotRegex(out, r"\)\s*(async\s*)?\{")
            # The unparsable file is named; the other files are still printed.
            self.assertIn("domain/broken.dart\n// could not be parsed: skipped", out)

            unknown = run_command(["bash", "scripts/fmap.sh", "nope", "--api"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(unknown.returncode, 2, msg=fmt(unknown))
            self.assertIn("api_fixture", unknown.stderr)
            self.assertIn("home", unknown.stderr)

            home = run_command(["bash", "scripts/fmap.sh", "home", "--api"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(home.returncode, 0, msg=fmt(home))
            self.assertEqual(
                home.stdout,
                "home \u2014 public API (2 files via home.dart)\n"
                "\n"
                "// lib/features/home/domain/models/home_data.dart\n"
                "sealed class HomeData {  // freezed\n"
                "  final String welcomeMessage;\n"
                "  final DateTime lastUpdated;\n"
                "}\n"
                "\n"
                "// lib/features/home/domain/repositories/home_repository.dart\n"
                "abstract class IHomeRepository {\n"
                "  Future<Either<Failure, HomeData>> getHomeData();\n"
                "}\n",
            )
        finally:
            if added.exists():
                shutil.rmtree(added)

    def test_20_project_rerun_preserves_edits_and_exits_nonzero(self) -> None:
        self.assertEqual(self.create_result.returncode, 0, msg=fmt(self.create_result))
        sentinel = self.app / "lib" / "user_edit.dart"
        sentinel.write_text("// precious user work\n")
        pubspec_before = (self.app / "pubspec.yaml").read_bytes()

        result = run_generator(
            [
                "--no-open",
                "--org=com.example.forge",
                "--platforms=linux,android",
                "smoke_app",
            ],
            cwd=self.parent,
            timeout=SLOW_TIMEOUT,
        )
        self.assertNotEqual(result.returncode, 0, msg=fmt(result))
        self.assertIn("already exists", result.stderr)
        self.assertEqual(sentinel.read_text(), "// precious user work\n")
        self.assertEqual((self.app / "pubspec.yaml").read_bytes(), pubspec_before)
        retained = [p for p in self.parent.iterdir() if p.name.startswith(".flutterforge-stage-")]
        self.assertEqual(retained, [], "a refusal must not create staging directories")

    def test_21_fimp_repairs_real_relative_imports_and_retains_failed_repairs(self) -> None:
        """Real analyzer diagnostics, comments, lib/test relocations and exit status."""
        files = {
            "lib/core/tooling/repair_lib_helper.dart": "const int repairValue = 7;\n",
            "lib/core/repair_consumer.dart": (
                "/* import 'missing/repair_lib_helper.dart'; */\n"
                "import 'missing/repair_lib_helper.dart'; // missing/repair_lib_helper.dart\n"
                "int readRepairValue() => repairValue;\n"
            ),
            "test/support/repair_test_helper.dart": "const int repairTestValue = 9;\n",
            "test/tooling/repair_probe_test.dart": (
                "import 'package:flutter_test/flutter_test.dart';\n"
                "import 'package:smoke_app/core/repair_consumer.dart';\n"
                "import '../old/repair_test_helper.dart';\n"
                "void main() {\n"
                "  test('repaired imports execute', () {\n"
                "    expect(readRepairValue(), 7);\n"
                "    expect(repairTestValue, 9);\n"
                "  });\n"
                "}\n"
            ),
        }
        paths = [self.app / relative for relative in files]
        try:
            for relative, source in files.items():
                path = self.app / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source)
            snapshot = {path: path.read_bytes() for path in paths}
            preview = run_command(["bash", "scripts/fimp.sh"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(preview.returncode, 0, msg=fmt(preview))
            self.assertEqual({path: path.read_bytes() for path in paths}, snapshot)
            applied = run_command(["bash", "scripts/fimp.sh", "--apply"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(applied.returncode, 0, msg=fmt(applied))
            consumer = self.app / "lib/core/repair_consumer.dart"
            self.assertIn("import 'tooling/repair_lib_helper.dart'; // missing/repair_lib_helper.dart", consumer.read_text())
            self.assertIn("/* import 'missing/repair_lib_helper.dart'; */", consumer.read_text())
            self.assertIn("import '../support/repair_test_helper.dart';", paths[-1].read_text())
            execution = run_command(["flutter", "test", "test/tooling/repair_probe_test.dart"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(execution.returncode, 0, msg=fmt(execution))
            consumer.write_text(files["lib/core/repair_consumer.dart"] + "const String unrelatedError = 123;\n")
            failed = run_command(["bash", "scripts/fimp.sh", "--apply"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertNotEqual(failed.returncode, 0, msg=fmt(failed))
            self.assertIn("RETAINED", failed.stdout)
            self.assertIn("import 'tooling/repair_lib_helper.dart';", consumer.read_text())
        finally:
            for path in paths:
                path.unlink(missing_ok=True)
            for relative in ("lib/core/tooling", "test/tooling"):
                directory = self.app / relative
                if directory.exists() and not any(directory.iterdir()):
                    directory.rmdir()

    def test_22_fstr_generates_real_unicode_placeholder_localizations(self) -> None:
        paths = [self.app / f"lib/core/l10n/app_localizations_{locale}.arb" for locale in ("fr", "en")]
        original = {path: path.read_bytes() for path in paths}
        try:
            result = run_command([
                "bash", "scripts/fstr.sh", "toolingProbeGreeting",
                "Bonjour {name}, café !", "Hello {name}, café!",
            ], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            for path, expected in zip(paths, ("Bonjour {name}, café !", "Hello {name}, café!")):
                self.assertEqual(json.loads(path.read_text())["toolingProbeGreeting"], expected)
            generated = self.app / "lib/core/l10n/generated/app_localizations.dart"
            self.assertIn("toolingProbeGreeting", generated.read_text())
        finally:
            for path, content in original.items():
                path.write_bytes(content)
            result = run_command(["flutter", "gen-l10n"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(result.returncode, 0, msg=fmt(result))

    def test_30_fgen_generates_lean_feature_with_normalized_name(self) -> None:
        """Lean default: no service, no DTO; one flow test is the feature's test."""
        result = run_app_fgen(self.app, "mySecondFeature", timeout=SLOW_TIMEOUT)
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        feature = "lib/features/my_second_feature"
        tests = "test/features/my_second_feature"
        for relative in [
            f"{feature}/my_second_feature.dart",
            f"{feature}/domain/models/my_second_feature.dart",
            f"{feature}/domain/repositories/my_second_feature_repository.dart",
            f"{feature}/data/datasources/my_second_feature_remote_datasource.dart",
            f"{feature}/data/repositories/my_second_feature_repository_impl.dart",
            f"{feature}/presentation/bloc/my_second_feature_cubit.dart",
            f"{feature}/presentation/bloc/my_second_feature_state.dart",
            f"{feature}/presentation/screens/my_second_feature_screen.dart",
            f"{tests}/my_second_feature_flow_test.dart",
        ]:
            self.assertTrue((self.app / relative).exists(), msg=relative)
        # One generated test file: the flow test (success, timeout → localized
        # network failure, retry). No per-layer re-tests of the same paths.
        self.assertEqual(
            sorted(p.relative_to(self.app).as_posix() for p in (self.app / tests).rglob("*_test.dart")),
            [f"{tests}/my_second_feature_flow_test.dart"],
        )
        # Lean layout: the optional layers are absent.
        for relative in [
            f"{feature}/domain/services/my_second_feature_service.dart",
            f"{feature}/data/models/my_second_feature_dto.dart",
            f"{tests}/domain/services/my_second_feature_service_test.dart",
            f"{tests}/data/models/my_second_feature_dto_test.dart",
        ]:
            self.assertFalse((self.app / relative).exists(), msg=relative)
        # The cubit depends on the repository interface, not a service.
        cubit = (self.app / f"{feature}/presentation/bloc/my_second_feature_cubit.dart").read_text()
        self.assertIn("IMySecondFeatureRepository", cubit)
        self.assertNotIn("Service", cubit)
        # The lean domain model carries no JSON serialization.
        model = (self.app / f"{feature}/domain/models/my_second_feature.dart").read_text()
        self.assertNotIn("fromJson", model)
        # The screen is a single widget (no Screen→View forwarding pair).
        screen = (self.app / f"{feature}/presentation/screens/my_second_feature_screen.dart").read_text()
        self.assertIn("class MySecondFeatureScreen", screen)
        self.assertNotIn("View(", screen)
        # Localization keys were added through fstr (collision-checked).
        arb = (self.app / "lib/core/l10n/app_localizations_en.arb").read_text()
        self.assertIn("mySecondFeatureTitle", arb)
        self.assertIn("mySecondFeatureData", arb)
        # The printed wiring instructions include the unregistered-scaffold caveat.
        # fgen wires the module itself: DI, router, route constant, DI test.
        self.assertIn("Wired:", result.stdout)
        for wired, needle in (
            ("lib/core/di/service_locator.dart", "registerMySecondFeatureFeature(getIt);"),
            ("lib/core/router/app_router.dart", "...mySecondFeatureRoutes(getIt),"),
            ("lib/core/router/route_constants.dart", "mySecondFeature = '/my_second_feature';"),
            ("test/core/di/service_locator_test.dart", "isA<MySecondFeatureRepository>()"),
            ("test/core/di/service_locator_test.dart", "expectFreshInstances<MySecondFeatureCubit>();"),
        ):
            self.assertIn(needle, (self.app / wired).read_text(), msg=wired)
        self.assertTrue((self.app / f"{feature}/my_second_feature_module.dart").exists())
        self.assertTrue((self.app / f"{tests}/my_second_feature_flow_test.dart").exists())
        flow_test = (self.app / f"{tests}/my_second_feature_flow_test.dart").read_text()
        self.assertIn("package:smoke_app/", flow_test)
        self.assertIn("TimeoutException", flow_test)
        self.assertIn("failureNetwork", flow_test)

    def test_31_fgen_full_variant_generates_service_and_dto(self) -> None:
        """--with-service --with-dto: optional layers plus their tests."""
        result = run_fgen(
            "myThirdFeature",
            cwd=self.app,
            timeout=SLOW_TIMEOUT,
            flags=["--with-service", "--with-dto"],
        )
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        feature = "lib/features/my_third_feature"
        tests = "test/features/my_third_feature"
        for relative in [
            f"{feature}/domain/services/my_third_feature_service.dart",
            f"{feature}/data/models/my_third_feature_dto.dart",
        ]:
            self.assertTrue((self.app / relative).exists(), msg=relative)
        # Flow test plus the DTO mapping test (real logic); no forwarding
        # service test, no per-layer re-tests.
        self.assertEqual(
            sorted(p.relative_to(self.app).as_posix() for p in (self.app / tests).rglob("*_test.dart")),
            [f"{tests}/data/models/my_third_feature_dto_test.dart",
             f"{tests}/my_third_feature_flow_test.dart"],
        )
        service = (self.app / f"{feature}/domain/services/my_third_feature_service.dart").read_text()
        self.assertIn("PLACEHOLDER", service)
        # The full cubit depends on the service seam.
        cubit = (self.app / f"{feature}/presentation/bloc/my_third_feature_cubit.dart").read_text()
        self.assertIn("MyThirdFeatureService", cubit)
        # The generated module registers the service for this combination.
        module = (self.app / "lib/features/my_third_feature/my_third_feature_module.dart").read_text()
        self.assertIn("registerLazySingleton<MyThirdFeatureService>", module)

    def test_31b_fgen_dto_only_variant(self) -> None:
        """--with-dto alone: transport layer without the service seam."""
        result = run_fgen(
            "fourthFeature",
            cwd=self.app,
            timeout=SLOW_TIMEOUT,
            flags=["--with-dto"],
        )
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        feature = "lib/features/fourth_feature"
        tests = "test/features/fourth_feature"
        for relative in [
            f"{feature}/data/models/fourth_feature_dto.dart",
            f"{tests}/data/models/fourth_feature_dto_test.dart",
            f"{tests}/fourth_feature_flow_test.dart",
        ]:
            self.assertTrue((self.app / relative).exists(), msg=relative)
        for relative in [
            f"{feature}/domain/services/fourth_feature_service.dart",
            f"{tests}/data/repositories/fourth_feature_repository_impl_test.dart",
        ]:
            self.assertFalse((self.app / relative).exists(), msg=relative)
        # No service seam: the cubit still depends on the repository interface.
        cubit = (self.app / f"{feature}/presentation/bloc/fourth_feature_cubit.dart").read_text()
        self.assertIn("IFourthFeatureRepository", cubit)
        self.assertNotIn("FourthFeatureService", cubit)
        # The data source returns the transport DTO, not the domain model.
        datasource = (
            self.app / f"{feature}/data/datasources/fourth_feature_remote_datasource.dart"
        ).read_text()
        self.assertIn("FourthFeatureDto", datasource)
        # The printed DI instructions match this combination (no service).
        module = (self.app / "lib/features/fourth_feature/fourth_feature_module.dart").read_text()
        self.assertIn("registerFactory<FourthFeatureCubit>", module)
        self.assertIn("getIt<IFourthFeatureRepository>()", module)
        self.assertNotIn("FourthFeatureService>", module)

    def test_31c_fgen_service_only_variant(self) -> None:
        """--with-service alone: coordination seam without a transport layer."""
        result = run_fgen(
            "fifthFeature",
            cwd=self.app,
            timeout=SLOW_TIMEOUT,
            flags=["--with-service"],
        )
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        feature = "lib/features/fifth_feature"
        tests = "test/features/fifth_feature"
        for relative in [
            f"{feature}/domain/services/fifth_feature_service.dart",
            f"{tests}/fifth_feature_flow_test.dart",
        ]:
            self.assertTrue((self.app / relative).exists(), msg=relative)
        for relative in [
            f"{feature}/data/models/fifth_feature_dto.dart",
            f"{tests}/data/models/fifth_feature_dto_test.dart",
            # A placeholder service only forwards: no forwarding test.
            f"{tests}/domain/services/fifth_feature_service_test.dart",
        ]:
            self.assertFalse((self.app / relative).exists(), msg=relative)
        # The cubit depends on the service seam for this combination.
        cubit = (self.app / f"{feature}/presentation/bloc/fifth_feature_cubit.dart").read_text()
        self.assertIn("FifthFeatureService", cubit)
        # The lean domain model carries no JSON serialization.
        model = (self.app / f"{feature}/domain/models/fifth_feature.dart").read_text()
        self.assertNotIn("fromJson", model)
        # The printed DI instructions register the service and use it for the cubit.
        module = (self.app / "lib/features/fifth_feature/fifth_feature_module.dart").read_text()
        self.assertIn("registerLazySingleton<FifthFeatureService>", module)
        self.assertIn("FifthFeatureCubit(getIt<FifthFeatureService>())", module)
        self.assertNotIn(
            "FifthFeatureCubit(getIt<IFifthFeatureRepository>())", module
        )

    def test_31d_shipped_fgen_screen_only_generates_a_static_page(self) -> None:
        """--screen-only through the SHIPPED fgen.sh: module routes + screen +
        flow test, router and route constant wired, no DI, no data layers."""
        locator = self.app / "lib/core/di/service_locator.dart"
        di_test = self.app / "test/core/di/service_locator_test.dart"
        locator_before = locator.read_text()
        di_test_before = di_test.read_text()
        result = run_app_fgen(self.app, "help", flags=["--screen-only"], timeout=SLOW_TIMEOUT)
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        generated = sorted(
            p.relative_to(self.app).as_posix()
            for root in ("lib/features/help", "test/features/help")
            for p in (self.app / root).rglob("*")
            if p.is_file()
        )
        self.assertEqual(
            generated,
            [
                "lib/features/help/help_module.dart",
                "lib/features/help/presentation/screens/help_screen.dart",
                "test/features/help/help_flow_test.dart",
            ],
        )
        module = (self.app / "lib/features/help/help_module.dart").read_text()
        self.assertIn("List<RouteBase> helpRoutes(GetIt getIt)", module)
        self.assertNotIn("registerHelpFeature", module)
        self.assertIn("...helpRoutes(getIt),", (self.app / "lib/core/router/app_router.dart").read_text())
        self.assertIn("help = '/help'", (self.app / "lib/core/router/route_constants.dart").read_text())
        self.assertEqual(locator.read_text(), locator_before)
        self.assertEqual(di_test.read_text(), di_test_before)
        arb_en = (self.app / "lib/core/l10n/app_localizations_en.arb").read_text()
        arb_fr = (self.app / "lib/core/l10n/app_localizations_fr.arb").read_text()
        for arb in (arb_en, arb_fr):
            self.assertIn('"helpTitle"', arb)
            self.assertIn('"helpBody"', arb)
        self.assertNotIn('"helpData"', arb_en)
        tested = run_command(["bash", "scripts/ftest.sh", "test/features/help/"], cwd=self.app, timeout=SLOW_TIMEOUT)
        self.assertEqual(tested.returncode, 0, msg=fmt(tested))
        analyzed = run_command(["flutter", "analyze", "--no-pub", "lib", "test"], cwd=self.app, timeout=SLOW_TIMEOUT)
        self.assertEqual(analyzed.returncode, 0, msg=fmt(analyzed))

    def test_32_app_with_generated_features_passes_fverify(self) -> None:
        self._prepare_app(self.app)
        result = run_command(["bash", "scripts/fverify.sh"], cwd=self.app, timeout=SLOW_TIMEOUT)
        self.assertEqual(result.returncode, 0, msg=fmt(result))

    def _expect_regression_caught(self, relative: str, mutate, test_path: str, needle: str) -> None:
        """Applies [mutate] to [relative], asserts [test_path] fails mentioning
        [needle], then restores the file."""
        path = self.app / relative
        original = path.read_text()
        path.write_text(mutate(original))
        try:
            result = run_command(["bash", "scripts/ftest.sh", test_path], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertNotEqual(result.returncode, 0, msg=f"planted regression in {relative} went unnoticed" + fmt(result))
            self.assertIn(needle, result.stdout + result.stderr)
        finally:
            path.write_text(original)

    def test_33_planted_cubit_lifetime_regressions_are_caught(self) -> None:
        """A singleton route cubit fails the architecture test; a factory that
        hands out one shared instance fails the DI smoke test."""
        module = "lib/features/my_second_feature/my_second_feature_module.dart"
        self._expect_regression_caught(
            module,
            lambda text: text.replace("registerFactory<MySecondFeatureCubit>", "registerLazySingleton<MySecondFeatureCubit>"),
            "test/architecture_test.dart",
            "cubit-lifetime",
        )
        self._expect_regression_caught(
            module,
            lambda text: text.replace("() => MySecondFeatureCubit(", "() => _shared ??= MySecondFeatureCubit(")
            + "\nMySecondFeatureCubit? _shared;\n",
            "test/core/di/service_locator_test.dart",
            "MySecondFeatureCubit",
        )

    def test_34_planted_missing_loading_state_is_caught_by_the_flow_test(self) -> None:
        """A cubit that no longer emits loading on retry would leave the old
        error visible during the request: the generated flow test must fail."""
        self._expect_regression_caught(
            "lib/features/my_second_feature/presentation/bloc/my_second_feature_cubit.dart",
            lambda text: re.sub(r"\n\s*onStart: .*\n", "\n", text, count=1),
            "test/features/my_second_feature/my_second_feature_flow_test.dart",
            "retry reloads",
        )

    # -- fgen --check: integration invariants, from resolved elements ------------

    def test_35_fgen_check_reports_integration_invariants(self) -> None:
        """tools/fdart_tests/feature_check/: the acceptance set (Home, Counter,
        a fresh feature in each mode, a refactored fixture) passes with no
        error and no warning; every error and warning row is provoked."""
        import contextlib

        def check(*arguments: str) -> subprocess.CompletedProcess:
            return run_command(
                ["bash", "scripts/fgen.sh", *arguments, "--check"], cwd=self.app, timeout=SLOW_TIMEOUT
            )

        def assert_clean(result: subprocess.CompletedProcess) -> None:
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            for line in result.stdout.splitlines():
                self.assertFalse(line.startswith(("✗", "!")), msg=fmt(result))

        def rows(result: subprocess.CompletedProcess, label: str) -> list[str]:
            return [line for line in result.stdout.splitlines() if line.split(" ", 1)[-1].startswith(label)]

        @contextlib.contextmanager
        def edited(relative: str, change):
            path = self.app / relative
            before = path.read_bytes()
            changed = change(before.decode("utf-8"))
            self.assertNotEqual(changed, before.decode("utf-8"), msg=f"{relative} was not changed")
            path.write_text(changed, encoding="utf-8")
            try:
                yield
            finally:
                path.write_bytes(before)

        @contextlib.contextmanager
        def deleted(relative: str):
            path = self.app / relative
            before = path.read_bytes()
            path.unlink()
            try:
                yield
            finally:
                path.write_bytes(before)

        # Home (register call with arguments, route `/`) and Counter.
        for name, route in (("home", "route /"), ("counter", "route /counter")):
            result = check(name)
            assert_clean(result)
            self.assertIn(route, result.stdout)
        self.assertIn("registerHomeFeature, homeRoutes", check("home").stdout)

        # A fresh feature in each mode.
        modes = (
            ("checkdefault", [], "(default)"),
            ("checkfull", ["--with-service", "--with-dto"], "(default + service + dto)"),
            ("checkpage", ["--screen-only"], "(screen-only)"),
        )
        for name, flags, label in modes:
            generated = run_app_fgen(self.app, name, flags, timeout=SLOW_TIMEOUT)
            self.assertEqual(generated.returncode, 0, msg=fmt(generated))
            result = check(name)
            assert_clean(result)
            self.assertTrue(result.stdout.startswith(f"{name} {label}\n"), msg=fmt(result))
        self.assertIn("– DI: screen-only", check("checkpage").stdout)

        # The refactored fixture: several named arguments over several lines, a
        # custom route path, l10n through a field and a local, no data source,
        # renamed files.
        fixture = REPO_ROOT / "tools" / "fdart_tests" / "feature_check" / "refactored"
        l10n_dir = self.app / "lib" / "core" / "l10n"
        wired = [
            self.app / "lib/core/di/service_locator.dart",
            self.app / "lib/core/router/app_router.dart",
            self.app / "test/core/di/service_locator_test.dart",
        ]
        originals = {path: path.read_bytes() for path in [*wired, *l10n_dir.glob("*.arb")]}
        shelf = self.app / "lib" / "features" / "shelf"
        atrium = self.app / "lib" / "features" / "atrium"
        regional = l10n_dir / "app_localizations_fr_CA.arb"
        package = re.search(r"^name:\s*(\w+)", (self.app / "pubspec.yaml").read_text(), re.M).group(1)
        try:
            shutil.copytree(fixture / "lib" / "features" / "shelf", shelf)
            shutil.copytree(fixture / "lib" / "features" / "atrium", atrium)
            added = run_command(
                ["bash", "scripts/fstr.sh", "shelfTitle", "Etagere", "Shelf",
                 "shelfCount", "{count} etageres", "{count} shelves"],
                cwd=self.app, timeout=SLOW_TIMEOUT,
            )
            self.assertEqual(added.returncode, 0, msg=fmt(added))
            # A regional file that only overrides one key: gen-l10n falls back to fr.
            regional.write_text('{\n  "@@locale": "fr_CA",\n  "shelfTitle": "Etagere CA"\n}\n')
            locator, router, smoke = wired
            locator.write_text(
                locator.read_text()
                .replace("import 'package:get_it/get_it.dart';",
                         "import 'package:get_it/get_it.dart';\n\nimport '../../features/atrium/atrium_module.dart';\n"
                         "import '../../features/shelf/shelf_module.dart';", 1)
                .replace("  // fgen:register-features",
                         "  registerShelfFeature(\n    getIt,\n    verbose: true,\n"
                         "    timeout: const Duration(seconds: 1),\n  );\n"
                         "  // A second register function, reached through an extension method.\n"
                         "  getIt.registerShelfExtras();\n"
                         "  // A register function that is only referenced, in a list that is iterated.\n"
                         "  for (final void Function(GetIt) register in <void Function(GetIt)>[\n"
                         "    registerAtriumFeature,\n  ]) {\n    register(getIt);\n  }\n"
                         "  // fgen:register-features", 1)
            )
            router.write_text(
                router.read_text()
                .replace("import 'package:go_router/go_router.dart';",
                         "import 'package:get_it/get_it.dart';\nimport 'package:go_router/go_router.dart';\n\nimport '../../features/atrium/atrium_module.dart';\n"
                         "import '../../features/shelf/shelf_module.dart';", 1)
                .replace("          // fgen:routes",
                         "          ...shelfRoutes(getIt),\n"
                         "          // atriumRoutes returns one StatefulShellRoute and is only referenced.\n"
                         "          for (final RouteBase Function(GetIt) build in <RouteBase Function(GetIt)>[\n"
                         "            atriumRoutes,\n          ])\n            build(getIt),\n"
                         "          // fgen:routes", 1)
            )
            smoke.write_text(
                smoke.read_text()
                .replace("import 'package:flutter_test/flutter_test.dart';",
                         "import 'package:flutter_test/flutter_test.dart';\n"
                         f"import 'package:{package}/features/shelf/data/shelf_store.dart';\n"
                         f"import 'package:{package}/features/shelf/shelf_module.dart';\n"
                         f"import 'package:{package}/features/atrium/atrium_module.dart';", 1)
                .replace("    // fgen:resolve",
                         "    expect(getIt<IShelfStore>(), isA<ShelfStore>());\n"
                         "    expect(getIt<ShelfCache>(), isA<ShelfCache>());\n"
                         "    expect(getIt<AtriumPlaza>(), isA<AtriumPlaza>());\n    // fgen:resolve", 1)
            )
            analyzed = run_command(["dart", "analyze", "lib", "test/core"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(analyzed.returncode, 0, msg="the fixture must compile" + fmt(analyzed))
            result = check("shelf")
            assert_clean(result)
            # Every register function is found and checked, whatever its name; the
            # override-only fr_CA file and the `[Routes.nope]` doc comments are fine.
            self.assertIn("registerShelfFeature, setupShelfFeature, shelfRoutes", result.stdout)
            self.assertEqual(len(rows(result, "DI: ")), 2, msg=fmt(result))
            self.assertIn("route /library/shelves", result.stdout)
            self.assertIn("2 keys used, all in the template ARB", result.stdout)
            self.assertIn("(default)", result.stdout.splitlines()[0])
            # A routes function returning a StatefulShellRoute, registered and
            # routed through tear-offs.
            tear_offs = check("atrium")
            assert_clean(tear_offs)
            self.assertIn("registerAtriumFeature, atriumRoutes", tear_offs.stdout)
            self.assertIn("route /atrium", tear_offs.stdout)
            self.assertIn("✓ DI: registerAtriumFeature called from", tear_offs.stdout)
            # The extension method that reaches the second register function is
            # never called: only a warning (it is invoked, from nowhere that runs).
            with edited("lib/core/di/service_locator.dart",
                        lambda text: text.replace("  getIt.registerShelfExtras();\n", "")):
                orphaned = check("shelf")
                self.assertEqual(orphaned.returncode, 0, msg=fmt(orphaned))
                self.assertIn("! DI: setupShelfFeature called from", orphaned.stdout)
                self.assertIn("not from setupServiceLocator", orphaned.stdout)
            # The second register function is called by nothing: an error that names it.
            with edited("lib/features/shelf/shelf_module.dart",
                        lambda text: text.replace("setupShelfFeature(this);", "null;")):
                broken = check("shelf")
                self.assertEqual(broken.returncode, 1, msg=fmt(broken))
                self.assertIn("✗ DI: setupShelfFeature is never called", broken.stdout)
                self.assertIn("✓ DI: registerShelfFeature called from", broken.stdout)
            # Used, but not put in a route list: a warning, not an error.
            with edited("lib/core/router/app_router.dart",
                        lambda text: text.replace("          ...shelfRoutes(getIt),\n", "")
                        + "\nvoid peekShelf() {\n  final List<RouteBase> peeked = shelfRoutes(getIt);\n"
                          "  peeked.isEmpty;\n}\n"):
                warned = check("shelf")
                self.assertEqual(warned.returncode, 0, msg=fmt(warned))
                self.assertIn("! Router: shelfRoutes is used but never spread into a route list",
                              warned.stdout)
            # `Routes` used where the class is not imported.
            with edited("lib/features/shelf/shelf_module.dart",
                        lambda text: text + "\nString shelfHome() => Routes.home;\n"):
                unimported = check("shelf")
                self.assertEqual(unimported.returncode, 1, msg=fmt(unimported))
                self.assertIn("✗ Router: Routes is not imported in lib/features/shelf/shelf_module.dart",
                              unimported.stdout)
                self.assertNotIn("does not exist", unimported.stdout)
            # A regional file with no override of a key is still complete; without
            # the base language file behind it the template covers it.
            self.assertNotIn("missing in fr_CA", check("shelf").stdout)
            # Without a smoke-test mention the same feature is only a warning.
            with edited("test/core/di/service_locator_test.dart",
                        lambda text: "\n".join(
                            line for line in text.split("\n") if "shelf" not in line.lower())):
                warned = check("shelf")
                self.assertEqual(warned.returncode, 0, msg=fmt(warned))
                self.assertTrue(rows(warned, "DI smoke test")[0].startswith("!"), msg=fmt(warned))
        finally:
            for path, content in originals.items():
                path.write_bytes(content)
            shutil.rmtree(shelf, ignore_errors=True)
            shutil.rmtree(atrium, ignore_errors=True)
            regional.unlink(missing_ok=True)
            run_command(["flutter", "gen-l10n"], cwd=self.app, timeout=SLOW_TIMEOUT)

        # Errors: each one fails the check (exit 1), names the problem and
        # points at the fix.
        feature = "checkdefault"
        base = f"lib/features/{feature}"
        with edited("lib/core/di/service_locator.dart",
                    lambda text: text.replace("registerCheckdefaultFeature(getIt);", "")):
            result = check(feature)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("✗ DI: registerCheckdefaultFeature is never called", result.stdout)
            self.assertIn("Next: call registerCheckdefaultFeature(getIt);", result.stdout)
        with edited("lib/core/router/app_router.dart",
                    lambda text: text.replace("...checkdefaultRoutes(getIt),", "")):
            result = check(feature)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("✗ Router: checkdefaultRoutes is never spread", result.stdout)
            self.assertIn("Next: add ...checkdefaultRoutes(getIt),", result.stdout)
        with edited(f"{base}/{feature}_module.dart",
                    lambda text: text.replace("Routes.checkdefault", "Routes.checkdefaultTypo")):
            result = check(feature)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("✗ Router: Routes.checkdefaultTypo is used by the feature and does not exist", result.stdout)
        with deleted(f"{base}/domain/models/{feature}.freezed.dart"):
            result = check(feature)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn(f"✗ Generated: domain/models/{feature}.freezed.dart missing", result.stdout)
            self.assertIn("Next: ./scripts/fcodegen.sh --models", result.stdout)
        with edited(f"{base}/presentation/screens/{feature}_screen.dart",
                    lambda text: text.replace("l10n.checkdefaultTitle", "l10n.checkdefaultNoSuchKey")):
            result = check(feature)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn("✗ Localization: checkdefaultNoSuchKey used but not in the template ARB", result.stdout)
            self.assertIn('Next: ./scripts/fstr.sh checkdefaultNoSuchKey', result.stdout)
        with deleted(f"{base}/{feature}_module.dart"):
            result = check(feature)
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn(f"✗ Module: {base}/{feature}_module.dart missing", result.stdout)
        # Aggregation: one broken feature fails the run and is the only one named.
        with deleted(f"{base}/domain/models/{feature}.freezed.dart"):
            result = check()
            self.assertEqual(result.returncode, 1, msg=fmt(result))
            self.assertIn(f"FGEN failed features={feature}", result.stdout)

        # Warnings: exit 0, the row says what to do.
        with edited("lib/core/di/service_locator.dart",
                    lambda text: text.replace("  registerCheckdefaultFeature(getIt);\n", "")
                    + "\nvoid lateRegistration(GetIt g) {\n  registerCheckdefaultFeature(g);\n}\n"):
            result = check(feature)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("! DI: registerCheckdefaultFeature called from", result.stdout)
            self.assertIn("in lateRegistration, not from setupServiceLocator", result.stdout)
        with edited("test/core/di/service_locator_test.dart",
                    lambda text: "\n".join(
                        line for line in text.split("\n") if "checkdefault" not in line.lower())):
            result = check(feature)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn(f"! DI smoke test: no check mentions {feature}", result.stdout)
        # A field added to a Freezed model, build_runner not run.
        with edited(f"{base}/domain/models/{feature}.dart",
                    lambda text: re.sub(r"(@Default\(''\) String name)", r"\1, required int amount", text, count=1)):
            result = check(feature)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("! Generated: generated code looks out of date", result.stdout)
        # A key in the template ARB that the generated class does not have yet.
        arb_before = {path: path.read_bytes() for path in l10n_dir.glob("*.arb")}
        try:
            for path in arb_before:
                data = json.loads(arb_before[path])
                data["checkdefaultExtra"] = "x"
                path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            with edited(f"{base}/presentation/screens/{feature}_screen.dart",
                        lambda text: text.replace("l10n.checkdefaultTitle", "l10n.checkdefaultExtra")):
                result = check(feature)
                self.assertEqual(result.returncode, 0, msg=fmt(result))
                self.assertIn("! Localization: checkdefaultExtra in the template ARB", result.stdout)
                self.assertIn("./scripts/fcodegen.sh --l10n", result.stdout)
            # A translation missing in one locale.
            french = l10n_dir / "app_localizations_fr.arb"
            data = json.loads(arb_before[french])
            del data["checkdefaultTitle"]
            french.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            result = check(feature)
            self.assertEqual(result.returncode, 0, msg=fmt(result))
            self.assertIn("! Localization: 1 missing in fr (./scripts/farb.sh diff)", result.stdout)
        finally:
            for path, content in arb_before.items():
                path.write_bytes(content)

        # Usage, unknown feature, all features.
        for arguments in (["--check", "--screen-only"], ["--check", "checkdefault", "--with-dto"],
                          ["checkdefault", "checkfull", "--check"]):
            result = run_command(["bash", "scripts/fgen.sh", *arguments], cwd=self.app)
            self.assertEqual(result.returncode, 64, msg=fmt(result))
        result = check("nosuchfeature")
        self.assertEqual(result.returncode, 2, msg=fmt(result))
        self.assertIn("counter", result.stderr)
        self.assertIn("home", result.stderr)
        result = check()
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        self.assertRegex(result.stdout, r"FGEN ok features=\d+ warnings=0")
        for name in ("home", "counter", "checkdefault", "checkfull", "checkpage"):
            self.assertRegex(result.stdout, rf"(?m)^{name} \(")

    def test_36_fgen_batch_scaffolds_three_features_with_one_wiring(self) -> None:
        """A batch of three (default, screen-only, service + dto) through the
        SHIPPED fgen.sh: one report, a clean analyzer, passing flow tests,
        and `fgen --check` finds nothing to fix."""
        features = self.app / "batch_features.yaml"
        features.write_text(
            "features:\n"
            "  - name: batchPage\n    screen_only: true\n"
            "  - name: batchAuth\n    service: true\n    dto: true\n"
            "  - name: batchPlain\n"
        )
        result = run_command(["bash", "scripts/fgen.sh", "--batch", str(features)], cwd=self.app,
                             timeout=SLOW_TIMEOUT)
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        lines = result.stdout.splitlines()
        self.assertEqual(
            [line for line in lines if line[:1] == "✓"],
            ["✓ batch_page   published, wired",
             "✓ batch_auth   published, wired",
             "✓ batch_plain  published, wired"],
            msg=fmt(result),
        )
        self.assertRegex(lines[-1], r"^FGEN ok features=3 files=\d+ duration=[\d.]+s$")
        # The screen-only page is wired into the router only.
        locator = (self.app / "lib/core/di/service_locator.dart").read_text()
        self.assertNotIn("registerBatchPageFeature", locator)
        self.assertIn("registerBatchAuthFeature(getIt);", locator)
        self.assertIn("registerBatchPlainFeature(getIt);", locator)
        router = (self.app / "lib/core/router/app_router.dart").read_text()
        for name in ("batchPage", "batchAuth", "batchPlain"):
            self.assertIn(f"...{name}Routes(getIt),", router)
        analyzed = run_command(["flutter", "analyze", "--no-pub", "lib", "test"], cwd=self.app,
                               timeout=SLOW_TIMEOUT)
        self.assertEqual(analyzed.returncode, 0, msg=fmt(analyzed))
        tested = run_command(
            ["bash", "scripts/ftest.sh", "test/features/batch_page/", "test/features/batch_auth/",
             "test/features/batch_plain/"],
            cwd=self.app, timeout=SLOW_TIMEOUT,
        )
        self.assertEqual(tested.returncode, 0, msg=fmt(tested))
        checked = run_command(["bash", "scripts/fgen.sh", "--check"], cwd=self.app, timeout=SLOW_TIMEOUT)
        self.assertEqual(checked.returncode, 0, msg=fmt(checked))
        for line in checked.stdout.splitlines():
            self.assertFalse(line.startswith("✗"), msg=fmt(checked))
        for name in ("batch_page", "batch_auth", "batch_plain"):
            self.assertRegex(checked.stdout, rf"(?m)^{name} \(")

    def test_23_third_language_and_regional_variant_resolve(self) -> None:
        """es and fr_CA: the delegates test holds for any added locale."""
        l10n = self.app / "lib" / "core" / "l10n"
        added = [l10n / "app_localizations_es.arb", l10n / "app_localizations_fr_CA.arb"]
        generated = l10n / "generated"
        generated_before = {p.name for p in generated.iterdir()}
        english = (l10n / "app_localizations_en.arb").read_text()
        added[0].write_text(english.replace('"@@locale": "en"', '"@@locale": "es"', 1))
        added[1].write_text('{\n  "@@locale": "fr_CA"\n}\n')
        try:
            self.assertIn('"@@locale": "es"', added[0].read_text())
            gen = run_command(["flutter", "gen-l10n"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(gen.returncode, 0, msg=fmt(gen))
            result = run_command(
                ["bash", "scripts/ftest.sh", "test/core/l10n/app_localization_delegates_test.dart"],
                cwd=self.app, timeout=SLOW_TIMEOUT,
            )
            self.assertEqual(result.returncode, 0, msg=fmt(result))
        finally:
            # gen-l10n never deletes the outputs of a removed locale: drop the
            # new generated files too, or later analysis sees a stale class.
            for path in added:
                path.unlink(missing_ok=True)
            for path in generated.iterdir():
                if path.name not in generated_before:
                    path.unlink()
            restored = run_command(["flutter", "gen-l10n"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(restored.returncode, 0, msg=fmt(restored))
            self.assertEqual({p.name for p in generated.iterdir()}, generated_before)

    def test_40_fgen_rerun_preserves_edits_and_exits_nonzero(self) -> None:
        cubit = self.app / "lib/features/my_second_feature/presentation/bloc/my_second_feature_cubit.dart"
        flow_test = self.app / "test/features/my_second_feature/my_second_feature_flow_test.dart"
        state_file = self.app / "lib/features/my_second_feature/presentation/bloc/my_second_feature_state.dart"
        cubit_before = cubit.read_bytes()
        state_before = state_file.read_bytes()
        cubit.write_text(cubit.read_text() + "\n// user customization\n")
        flow_test.write_text(flow_test.read_text() + "\n// test customization\n")

        result = run_fgen("mySecondFeature", cwd=self.app, timeout=SLOW_TIMEOUT)
        self.assertNotEqual(result.returncode, 0, msg=fmt(result))
        self.assertIn("already exists", result.stderr)
        self.assertIn("// user customization", cubit.read_text())
        self.assertIn("// test customization", flow_test.read_text())
        self.assertEqual(state_file.read_bytes(), state_before)
        # The pre-edit generated content is still recognizable (not regenerated).
        self.assertIn("class MySecondFeatureCubit", cubit_before.decode())

    def test_41_fgen_refuses_names_clashing_with_imported_types(self) -> None:
        """`image` (material_ui), `failure` (core) and `string` (dart:core) would
        generate classes that do not compile: refused before anything is written."""
        wiring = [
            self.app / "lib/core/di/service_locator.dart",
            self.app / "lib/core/router/app_router.dart",
            self.app / "lib/core/router/route_constants.dart",
        ]
        before = [path.read_bytes() for path in wiring]
        for name, clash in (("image", "Image"), ("failure", "Failure"), ("string", "String")):
            with self.subTest(name=name):
                result = run_fgen(name, cwd=self.app, timeout=SLOW_TIMEOUT)
                self.assertNotEqual(result.returncode, 0, msg=fmt(result))
                self.assertIn(clash, result.stderr)
                self.assertFalse((self.app / "lib" / "features" / name).exists())
                self.assertFalse((self.app / "test" / "features" / name).exists())
        self.assertEqual([path.read_bytes() for path in wiring], before)
        self.assertEqual(list((self.app / "lib").glob("fgen_name_probe_*.dart")), [])

    # -- Full-workflow step 3: apply the printed DI/route wiring, prove it -------

    def test_50_wired_feature_resolves_and_renders_through_real_router(self) -> None:
        """fgen's automatic wiring produces a WORKING feature: it resolves
        through the real service locator and renders through the real router
        (not just the feature-local flow test)."""
        app = self.app
        # Harness-owned navigation fixture: real DI + real router + real screen.
        (app / "test/features/my_second_feature/presentation").mkdir(
            parents=True, exist_ok=True
        )
        (app / "test/features/my_second_feature/presentation/wiring_test.dart").write_text(
            "import 'package:flutter_test/flutter_test.dart';\n"
            "import 'package:go_router/go_router.dart';\n"
            "import 'package:smoke_app/app.dart';\n"
            "import 'package:smoke_app/core/di/service_locator.dart';\n"
            "import 'package:smoke_app/core/router/app_router.dart';\n"
            "\n"
            "/// Harness fixture: the wired feature must resolve through the real\n"
            "/// service locator and render through the real router. A scaffold that\n"
            "/// only passes its own unit tests is not a routed feature.\n"
            "void main() {\n"
            "  testWidgets('wired route resolves real DI and renders', (\n"
            "    WidgetTester tester,\n"
            "  ) async {\n"
            "    await setupServiceLocator();\n"
            "    addTearDown(getIt.reset);\n"
            "\n"
            "    final GoRouter router = AppRouter.createRouter();\n"
            "    addTearDown(router.dispose);\n"
            "    router.go('/my_second_feature');\n"
            "\n"
            "    await tester.pumpWidget(MyApp(router: router));\n"
            "    await tester.pump();\n"
            "    await tester.pump(const Duration(milliseconds: 100));\n"
            "\n"
            "    expect(find.text('Data: Placeholder'), findsOneWidget);\n"
            "  });\n"
            "}\n"
        )
        # The harness-written files must themselves be format-compliant —
        # checked here for a crisp message before the full gate runs.
        fmt_check = run_command(
            [
                "dart",
                "format",
                "--output=none",
                "--set-exit-if-changed",
                "lib/core/di/service_locator.dart",
                "lib/core/router/route_constants.dart",
                "lib/core/router/app_router.dart",
                "test/core/di/service_locator_test.dart",
                "test/features/my_second_feature/presentation/wiring_test.dart",
                "test/features/my_second_feature/my_second_feature_flow_test.dart",
            ],
            cwd=app,
        )
        self.assertEqual(fmt_check.returncode, 0, msg=fmt(fmt_check))
        result = run_command(
            ["flutter", "test", "test/features/my_second_feature/presentation/wiring_test.dart"],
            cwd=app,
            timeout=SLOW_TIMEOUT,
        )
        self.assertEqual(result.returncode, 0, msg=fmt(result))
        # The DI smoke test and the generated flow test prove the rest.
        result = run_command(
            ["flutter", "test", "test/core/di/service_locator_test.dart",
             "test/features/my_second_feature/my_second_feature_flow_test.dart"],
            cwd=app,
            timeout=SLOW_TIMEOUT,
        )
        self.assertEqual(result.returncode, 0, msg=fmt(result))

    def test_51_wired_app_passes_fverify(self) -> None:
        self._prepare_app(self.app)
        result = run_command(["bash", "scripts/fverify.sh"], cwd=self.app, timeout=SLOW_TIMEOUT)
        self.assertEqual(result.returncode, 0, msg=fmt(result))

    # -- Layout tests (step 5): Home layout test, planted overflow, font check ---

    def test_52_flayout_home_green_overflow_and_font_check(self) -> None:
        home = self.app / "lib/features/home/presentation/screens/home_screen.dart"
        theme = self.app / "lib/core/theme/app_theme.dart"
        original_home = home.read_text()
        original_theme = theme.read_text()
        try:
            green = run_command(["bash", "scripts/flayout.sh"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(green.returncode, 0, msg=fmt(green))
            self.assertIn("Layout checks:", green.stdout)
            self.assertIn("passed", green.stdout)
            self.assertNotIn("failed", green.stdout)
            scoped = run_command(
                ["bash", "scripts/ftest.sh", "test/features/home/home_layout_test.dart"],
                cwd=self.app,
                timeout=SLOW_TIMEOUT,
            )
            self.assertEqual(scoped.returncode, 0, msg=fmt(scoped))

            # A Row that overflows at 320 px (the compact profile only).
            self.assertIn("const SizedBox(height: 16),", original_home)
            home.write_text(
                original_home.replace(
                    "const SizedBox(height: 16),",
                    "const Row(children: <Widget>[SizedBox(width: 340, height: 10)]),",
                    1,
                )
            )
            planted = run_command(["bash", "scripts/flayout.sh"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(planted.returncode, 1, msg=fmt(planted))
            self.assertIn("FAIL", planted.stdout)
            self.assertIn("320x568", planted.stdout)
            self.assertIn("overflowed by", planted.stdout)
            home.write_text(original_home)

            # A theme font that is not bundled.
            self.assertIn("_fontFamily = 'Inter'", original_theme)
            theme.write_text(original_theme.replace("_fontFamily = 'Inter'", "_fontFamily = 'NotBundled'"))
            font = run_command(["bash", "scripts/flayout.sh"], cwd=self.app, timeout=SLOW_TIMEOUT)
            self.assertEqual(font.returncode, 1, msg=fmt(font))
            self.assertIn("is not bundled", font.stdout)
            self.assertIn("fontCheck: false", font.stdout)
        finally:
            home.write_text(original_home)
            theme.write_text(original_theme)

    # -- Full-workflow step 5: counter removal on an otherwise-fresh app --------

    def test_60_counter_removed_from_fresh_app_and_repeated_removal_is_harmless(self) -> None:
        """A SECOND, otherwise-fresh generated app; remove_counter twice."""
        print("\n[e2e] generating second (fresh) app for counter removal...")
        fresh = self.parent / "smoke_app_fresh"
        create = run_generator(
            ["--no-open", "--org=com.example.forge", "--platforms=linux", "smoke_app_fresh"],
            cwd=self.parent,
            timeout=SLOW_TIMEOUT,
        )
        self.assertEqual(create.returncode, 0, msg=fmt(create))
        self.assertTrue((fresh / "lib/features/counter").is_dir())

        # First removal: succeeds and leaves a fully verified app.
        first = run_command(["bash", "remove_counter.sh"], cwd=fresh, timeout=SLOW_TIMEOUT)
        self.assertEqual(first.returncode, 0, msg=fmt(first))
        self.assertFalse((fresh / "lib/features/counter").exists())
        self.assertFalse((fresh / "test/features/counter").exists())
        self._prepare_app(fresh)
        verify1 = run_command(["bash", "scripts/fverify.sh"], cwd=fresh, timeout=SLOW_TIMEOUT)
        self.assertEqual(verify1.returncode, 0, msg=fmt(verify1))
        locator = (fresh / "lib/core/di/service_locator.dart").read_text()
        self.assertNotIn("ounter", locator)
        # `fgen --check` is clean on what is left (Home only).
        checked = run_command(["bash", "scripts/fgen.sh", "--check"], cwd=fresh, timeout=SLOW_TIMEOUT)
        self.assertEqual(checked.returncode, 0, msg=fmt(checked))
        self.assertIn("FGEN ok features=1 warnings=0", checked.stdout)

        # Repeated removal: harmless no-op that does not damage the app.
        snapshot = tree_snapshot(fresh / "lib")
        second = run_command(["bash", "remove_counter.sh"], cwd=fresh, timeout=SLOW_TIMEOUT)
        self.assertEqual(second.returncode, 0, msg=fmt(second))
        self.assertEqual(tree_snapshot(fresh / "lib"), snapshot)
        self._prepare_app(fresh)
        verify2 = run_command(["bash", "scripts/fverify.sh"], cwd=fresh, timeout=SLOW_TIMEOUT)
        self.assertEqual(verify2.returncode, 0, msg=fmt(verify2))

    # -- Full-workflow step 7: skill synchronization, check-only ----------------

    def _prepare_app(self, app: Path) -> None:
        for command in (["dart", "fix", "--apply"], ["dart", "format", "."]):
            result = run_command(command, cwd=app, timeout=SLOW_TIMEOUT)
            self.assertEqual(result.returncode, 0, msg=fmt(result))

    def test_70_skill_synchronization_check_only(self) -> None:
        result = run_command(
            ["bash", str(REPO_ROOT / "scripts" / "sync_skills.sh"), "--check"],
            cwd=REPO_ROOT,
        )
        self.assertEqual(result.returncode, 0, msg=fmt(result))

    # -- Full-workflow step 8: record versions, revision, resolved lockfile ------

    def test_80_records_smoke_metadata(self) -> None:
        flutter = run_command(["flutter", "--version"], cwd=self.app)
        dart_path = shutil.which("dart") or "dart"
        dart = run_command([dart_path, "--version"], cwd=self.app)
        revision = run_command(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT)
        dirty = run_command(["git", "status", "--porcelain"], cwd=REPO_ROOT)
        lines = [
            "FlutterForge full smoke — recorded metadata",
            f"flutter --version:\n{flutter.stdout.strip()}",
            f"dart --version: {(dart.stderr or dart.stdout).strip()}",
            f"template git revision: {revision.stdout.strip()}",
            f"template working tree dirty: {bool(dirty.stdout.strip())}",
        ]
        report = "\n".join(lines) + "\n"
        print("\n[e2e] smoke metadata:\n" + report)
        artifacts = os.environ.get("FORGE_ARTIFACTS_DIR")
        if artifacts:
            artifacts_dir = Path(artifacts)
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            (artifacts_dir / "smoke-metadata.txt").write_text(report)
            shutil.copy2(self.app / "pubspec.lock", artifacts_dir / "smoke_app.pubspec.lock")
            fresh = self.parent / "smoke_app_fresh"
            if (fresh / "pubspec.lock").exists():
                shutil.copy2(
                    fresh / "pubspec.lock", artifacts_dir / "smoke_app_fresh.pubspec.lock"
                )


if __name__ == "__main__":
    unittest.main(verbosity=1)
