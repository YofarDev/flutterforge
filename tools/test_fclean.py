"""Tests for scripts/fclean.py and scripts/fclean.sh.

Run: uv run --no-project --with pytest pytest -q tools/test_fclean.py
"""

import importlib.util
import os
import plistlib
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
_spec = importlib.util.spec_from_file_location("fclean", SCRIPTS / "fclean.py")
fclean = importlib.util.module_from_spec(_spec)
sys.modules["fclean"] = fclean  # dataclasses resolve annotations through it
_spec.loader.exec_module(fclean)

GITIGNORE = "/build/\n.dart_tool/\nnode_modules/\n.venv/\n/assets/appstore/*/\n!/assets/appstore/promo/\n/assets/appstore/promo/screens/\n.claude/worktrees/\n__pycache__/\n"


def sh(cwd, *args):
    result = subprocess.run(list(args), cwd=cwd, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result.stdout


def make_app(tmp_path, version="2.1.0"):
    app = (tmp_path / "app").resolve()
    app.mkdir()
    (app / "pubspec.yaml").write_text(f"name: demo\nversion: {version}+7\n")
    (app / ".gitignore").write_text(GITIGNORE)
    (app / "lib").mkdir()
    (app / "lib" / "main.dart").write_text("void main() {}\n")
    sh(app, "git", "init", "-q", "-b", "main")
    sh(app, "git", "-c", "user.email=t@t", "-c", "user.name=t", "add", ".")
    sh(app, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init")
    return app


def fill(path, size=2048):
    path.mkdir(parents=True, exist_ok=True)
    (path / "blob.bin").write_bytes(b"x" * size)
    return path


def run(app, *args, monkeypatch, dd=None):
    monkeypatch.chdir(app)
    monkeypatch.setenv("FCLEAN_DERIVED_DATA", str(dd or app.parent / "no-derived-data"))
    return fclean.main([*args, "--no-pub-get"])


def planned(app, cats=None, idle=3.0):
    plan = fclean.plan_project(app, set(cats or fclean.CATEGORIES), idle)
    return {(i.category, i.path) for i in plan.items}, plan


def test_dry_run_deletes_nothing(tmp_path, monkeypatch, capsys):
    app = make_app(tmp_path)
    fill(app / "build")
    fill(app / ".dart_tool")
    assert run(app, monkeypatch=monkeypatch) == 0
    out = capsys.readouterr().out
    assert "build/" in out and ".dart_tool/" in out and "Dry run" in out
    assert (app / "build").exists() and (app / ".dart_tool").exists()


def test_apply_removes_ignored_build_dirs_only(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    fill(app / "build")
    fill(app / ".dart_tool")
    fill(app / "lib" / "build")  # not matched by /build/: never removed
    assert run(app, "--apply", monkeypatch=monkeypatch) == 0
    assert not (app / "build").exists()
    assert not (app / ".dart_tool").exists()
    assert (app / "lib" / "build").exists()
    assert (app / "lib" / "main.dart").exists()


def test_tracked_or_unignored_paths_are_kept(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    vendored = fill(app / "tools" / "node_modules")
    sh(app, "git", "add", "-f", "tools/node_modules")
    sh(app, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "vendor")
    (app / ".gitignore").write_text(GITIGNORE.replace(".venv/\n", ""))
    loose_venv = fill(app / "scripts" / ".venv")
    items, plan = planned(app, ["deps"])
    assert items == set()
    assert any(".venv: not ignored" in k for k in plan.kept)
    assert run(app, "--apply", "--only", "deps", monkeypatch=monkeypatch) == 0
    assert vendored.exists() and loose_venv.exists()


def test_deps_found_below_the_root(tmp_path):
    app = make_app(tmp_path)
    nm = fill(app / "film" / "video" / "node_modules")
    venv = fill(app / ".venv")
    items, _ = planned(app, ["deps"])
    assert items == {("deps", nm), ("deps", venv)}


def test_renders_keep_the_pubspec_version(tmp_path):
    app = make_app(tmp_path, version="2.1.0")
    old = fill(app / "assets" / "appstore" / "1.0.0")
    current = fill(app / "assets" / "appstore" / "2.1.0")
    test_run = fill(app / "assets" / "appstore" / "9.9.9")
    staging = fill(app / "assets" / "appstore" / "promo" / "screens")
    items, _ = planned(app, ["renders"])
    assert items == {("renders", old), ("renders", test_run), ("renders", staging)}
    assert ("renders", current) not in items


def test_renders_keep_the_newest_without_a_pubspec_match(tmp_path):
    app = make_app(tmp_path, version="3.0.0")
    old = fill(app / "assets" / "appstore" / "1.2.0")
    fill(app / "assets" / "appstore" / "1.10.0")
    items, _ = planned(app, ["renders"])
    assert items == {("renders", old)}


def test_only_and_except_select_categories(tmp_path):
    app = make_app(tmp_path)
    fill(app / "build")
    fill(app / "node_modules")
    assert {c for c, _ in planned(app, ["deps"])[0]} == {"deps"}
    assert {c for c, _ in planned(app, ["build"])[0]} == {"build"}


def test_unknown_category_is_a_usage_error(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    monkeypatch.chdir(app)
    with pytest.raises(SystemExit) as exc:
        fclean.main(["--only", "bogus"])
    assert exc.value.code == 2


def test_no_pubspec_is_an_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert fclean.main([]) == 2


def test_symlinked_build_is_never_removed(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    target = fill(tmp_path / "external")
    (app / "build").symlink_to(target)
    assert run(app, "--apply", monkeypatch=monkeypatch) == 0
    assert (target / "blob.bin").exists()


def add_worktree(app, name):
    path = app / ".claude" / "worktrees" / name
    sh(app, "git", "worktree", "add", "-q", "-b", f"worktree-{name}", str(path))
    return path


def age(app, name, hours):
    gitdir = app / ".git" / "worktrees" / name
    stamp = time.time() - hours * 3600
    for p in (gitdir / "HEAD", gitdir / "logs" / "HEAD"):
        os.utime(p, (stamp, stamp))


def commit_in(path, name="change.txt"):
    (path / name).write_text("x\n")
    sh(path, "git", "add", name)
    sh(path, "git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "work")


def branches(app):
    return sh(app, "git", "for-each-ref", "--format=%(refname:short)", "refs/heads").split()


def test_clean_idle_worktree_is_removed_and_merged_branch_deleted(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    wt = add_worktree(app, "agent-a")
    sh(app, "git", "worktree", "lock", "--reason", "claude agent", str(wt))
    fill(wt / "build")  # ignored output does not make it dirty
    age(app, "agent-a", 10)
    assert run(app, "--apply", "--only", "worktrees", monkeypatch=monkeypatch) == 0
    assert not wt.exists()
    assert "worktree-agent-a" not in branches(app)
    assert str(wt) not in sh(app, "git", "worktree", "list")


def test_unmerged_branch_survives_its_worktree(tmp_path, monkeypatch, capsys):
    app = make_app(tmp_path)
    wt = add_worktree(app, "agent-u")
    commit_in(wt)
    age(app, "agent-u", 10)
    assert run(app, "--apply", "--only", "worktrees", monkeypatch=monkeypatch) == 0
    assert not wt.exists()
    assert "worktree-agent-u" in branches(app)
    assert "1 commit(s) not in HEAD" in capsys.readouterr().out


def test_leftover_agent_branches(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    sh(app, "git", "branch", "worktree-agent-old")       # merged, no worktree: deleted
    sh(app, "git", "branch", "task/T-001")                # merged zcode branch: deleted
    sh(app, "git", "branch", "feature/keep")              # not an agent branch: kept
    wt = add_worktree(app, "agent-w")                     # unmerged, no worktree after: kept
    commit_in(wt)
    sh(app, "git", "worktree", "remove", str(wt))
    items, plan = planned(app, ["worktrees"])
    assert {p.as_posix() for c, p in items} == {"worktree-agent-old", "task/T-001"}
    assert any("1 unmerged agent branch" in n for n in plan.notes)
    assert run(app, "--apply", "--only", "worktrees", monkeypatch=monkeypatch) == 0
    assert set(branches(app)) == {"main", "feature/keep", "worktree-agent-w"}


def test_branch_of_a_live_worktree_is_kept(tmp_path):
    app = make_app(tmp_path)
    add_worktree(app, "agent-live")  # recent: worktree kept, so its branch too
    items, _ = planned(app, ["worktrees"])
    assert items == set()


def test_worktrees_in_agent_folders_outside_the_app(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    sibling = tmp_path / "_worktrees" / "app-fshots"
    sh(app, "git", "worktree", "add", "-q", "-b", "worktree-fshots", str(sibling))
    gitdir_name = sibling.name
    age(app, gitdir_name, 10)
    elsewhere = tmp_path / "elsewhere" / "wt"
    sh(app, "git", "worktree", "add", "-q", "-b", "worktree-mine", str(elsewhere))
    age(app, "wt", 10)
    items, _ = planned(app, ["worktrees"])
    paths = {p for c, p in items}
    assert sibling.resolve() in {p.resolve() for p in paths}
    assert elsewhere.resolve() not in {p.resolve() for p in paths}
    monkeypatch.setenv("FCLEAN_AGENT_ROOTS", str(tmp_path / "elsewhere"))
    items, _ = planned(app, ["worktrees"])
    assert elsewhere.resolve() in {p.resolve() for _, p in items}


def test_dirty_or_recent_worktrees_are_kept(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    dirty = add_worktree(app, "agent-dirty")
    (dirty / "lib" / "main.dart").write_text("void main() { print(1); }\n")
    age(app, "agent-dirty", 10)
    untracked = add_worktree(app, "agent-untracked")
    (untracked / "notes.md").write_text("wip\n")
    age(app, "agent-untracked", 10)
    recent = add_worktree(app, "agent-recent")
    items, plan = planned(app, ["worktrees"])
    assert items == set()
    kept = "\n".join(plan.kept)
    assert "agent-dirty: 1 uncommitted" in kept
    assert "agent-untracked: 1 uncommitted" in kept
    assert "agent-recent: active" in kept
    assert run(app, "--apply", "--only", "worktrees", monkeypatch=monkeypatch) == 0
    assert dirty.exists() and untracked.exists() and recent.exists()


def test_untracked_files_hidden_by_config_keep_the_worktree(tmp_path):
    app = make_app(tmp_path)
    sh(app, "git", "config", "status.showUntrackedFiles", "no")
    wt = add_worktree(app, "agent-hidden")
    (wt / "lib" / "draft.dart").write_text("// wip\n")
    age(app, "agent-hidden", 10)
    items, plan = planned(app, ["worktrees"])
    assert items == set()
    assert "agent-hidden: 1 uncommitted change(s)" in "\n".join(plan.kept)


def test_change_between_plan_and_apply_keeps_worktree_branch_and_derived_data(tmp_path, monkeypatch, capsys):
    app = make_app(tmp_path)
    wt = add_worktree(app, "agent-late")
    (wt / "ios" / "Runner.xcworkspace").mkdir(parents=True)
    age(app, "agent-late", 10)
    dd = tmp_path / "DerivedData"
    entry = derived(dd, "Runner-late", wt / "ios" / "Runner.xcworkspace")
    monkeypatch.setenv("FCLEAN_DERIVED_DATA", str(dd))
    items, plan = planned(app, ["worktrees"])
    assert ("worktrees", wt) in items and ("worktrees", entry) in items
    (wt / "lib" / "draft.dart").write_text("// written after the plan\n")
    fclean.apply(plan, pub_get=False)
    assert (wt / "lib" / "draft.dart").exists()
    assert "worktree-agent-late" in branches(app)
    assert entry.exists()
    assert "changed since the plan" in capsys.readouterr().out


def test_commit_between_plan_and_apply_keeps_the_worktree(tmp_path, capsys):
    app = make_app(tmp_path)
    wt = add_worktree(app, "agent-moved")
    age(app, "agent-moved", 10)
    _, plan = planned(app, ["worktrees"])
    assert any(i.kind == "worktree" for i in plan.items)
    commit_in(wt)
    fclean.apply(plan, pub_get=False)
    assert wt.exists()
    assert "worktree-agent-moved" in branches(app)
    assert "HEAD moved since the plan" in capsys.readouterr().out


def test_status_check_does_not_touch_the_index(tmp_path):
    app = make_app(tmp_path)
    wt = add_worktree(app, "agent-b")
    (wt / "lib" / "main.dart").touch()
    index = app / ".git" / "worktrees" / "agent-b" / "index"
    os.utime(index, (1_000_000, 1_000_000))
    planned(app, ["worktrees"])
    assert index.stat().st_mtime == 1_000_000


def derived(dd, name, workspace):
    entry = fill(dd / name)
    with (entry / "info.plist").open("wb") as fh:
        plistlib.dump({"WorkspacePath": str(workspace)}, fh)
    return entry


def test_derived_data_of_the_app_and_orphans(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    (app / "ios" / "Runner.xcworkspace").mkdir(parents=True)
    dd = tmp_path / "DerivedData"
    own = derived(dd, "Runner-own", app / "ios" / "Runner.xcworkspace")
    orphan = derived(dd, "Runner-orphan", app / ".claude" / "worktrees" / "gone" / "ios" / "Runner.xcworkspace")
    other = derived(dd, "Runner-other", tmp_path / "other_app" / "ios" / "Runner.xcworkspace")
    fill(dd / "Runner-noplist")
    monkeypatch.setenv("FCLEAN_DERIVED_DATA", str(dd))
    items, _ = planned(app)
    assert ("build", own) in items
    assert ("worktrees", orphan) in items
    assert not any(p in (other, dd / "Runner-noplist") for _, p in items)
    assert planned(app, ["worktrees"])[0] == {("worktrees", orphan)}
    assert planned(app, ["build"])[0] >= {("build", own), ("build", orphan)}


def test_derived_data_of_a_removed_worktree_goes_with_it(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    wt = add_worktree(app, "agent-c")
    (wt / "ios" / "Runner.xcworkspace").mkdir(parents=True)
    age(app, "agent-c", 10)
    dd = tmp_path / "DerivedData"
    entry = derived(dd, "Runner-c", wt / "ios" / "Runner.xcworkspace")
    assert run(app, "--apply", "--only", "worktrees", monkeypatch=monkeypatch, dd=dd) == 0
    assert not wt.exists() and not entry.exists()


def test_derived_data_of_a_removed_outside_worktree_goes_with_it(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    sibling = tmp_path / "_worktrees" / "app-x"
    sh(app, "git", "worktree", "add", "-q", "-b", "worktree-x", str(sibling))
    (sibling / "ios" / "Runner.xcworkspace").mkdir(parents=True)
    age(app, "app-x", 10)
    dd = tmp_path / "DerivedData"
    entry = derived(dd, "Runner-x", sibling.resolve() / "ios" / "Runner.xcworkspace")
    assert run(app, "--apply", "--only", "worktrees", monkeypatch=monkeypatch, dd=dd) == 0
    assert not sibling.exists() and not entry.exists()


def test_xcode_orphans_machine_wide(tmp_path, monkeypatch, capsys):
    dd = tmp_path / "DerivedData"
    live_ws = tmp_path / "live" / "ios" / "Runner.xcworkspace"
    live_ws.mkdir(parents=True)
    live = derived(dd, "Runner-live", live_ws)
    gone = derived(dd, "Runner-gone", tmp_path / "deleted_repo" / "ios" / "Runner.xcworkspace")
    monkeypatch.chdir(tmp_path)  # no pubspec: the machine section still runs
    monkeypatch.setenv("FCLEAN_DERIVED_DATA", str(dd))
    assert fclean.main(["--xcode-orphans"]) == 0
    out = capsys.readouterr().out
    assert "Runner-gone/" in out and "Runner-live" not in out and gone.exists()
    assert fclean.main(["--xcode-orphans", "--apply"]) == 0
    assert not gone.exists() and live.exists()


def test_xcode_orphans_not_listed_twice(tmp_path, monkeypatch, capsys):
    app = make_app(tmp_path)
    dd = tmp_path / "DerivedData"
    derived(dd, "Runner-orphan", app / ".claude" / "worktrees" / "gone" / "ios" / "Runner.xcworkspace")
    assert run(app, "--xcode-orphans", monkeypatch=monkeypatch, dd=dd) == 0
    assert capsys.readouterr().out.count("Runner-orphan/") == 1


def test_wrapper_runs_under_system_bash(tmp_path):
    app = make_app(tmp_path)
    fill(app / "build")
    bash = "/bin/bash" if Path("/bin/bash").exists() else "bash"
    env = {**os.environ, "FCLEAN_DERIVED_DATA": str(tmp_path / "none")}
    result = subprocess.run([bash, str(SCRIPTS / "fclean.sh"), str(app)], capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr
    assert "build/" in result.stdout and (app / "build").exists()
