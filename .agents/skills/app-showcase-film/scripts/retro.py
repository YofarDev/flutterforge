"""Commit only explicitly reviewed skill paths. Skip work in progress from before the retro."""
import argparse
import json
import subprocess
from pathlib import Path


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), "--literal-pathspecs", *args], text=True)


def changed(repo):
    raw = git(repo, "status", "--porcelain=v1", "--no-renames", "-z", "--untracked-files=all")
    return {entry[3:] for entry in raw.split("\0") if entry}


def snapshot(repo, state):
    state.write_text(json.dumps({"head": git(repo, "rev-parse", "HEAD"), "dirty": sorted(changed(repo))}))


def commit(repo, state, app, paths):
    baseline = json.loads(state.read_text())
    if git(repo, "rev-parse", "HEAD") != baseline["head"]:
        raise ValueError("HEAD changed since snapshot, review manually")
    dirty = changed(repo)
    staged = set(git(repo, "diff", "--cached", "--name-only", "-z").split("\0"))
    for name in paths:
        path = repo / name
        if (name not in dirty or name in baseline["dirty"] or name in staged or not path.is_file()
                or path.is_symlink() or repo not in path.resolve().parents):
            raise ValueError(f"cannot isolate changes to {name}, leave for review")
    git(repo, "add", "--", *paths)
    return git(repo, "commit", "--only", "-m", f"memory: {app} film", "--", *paths)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path)
    parser.add_argument("--commit", metavar="APP")
    parser.add_argument("files", nargs="*")
    ns = parser.parse_intermixed_args()
    root = Path(__file__).resolve().parents[1]
    if ns.commit and ns.files:
        print(commit(root, ns.state, ns.commit, ns.files))
    elif not ns.commit and not ns.files:
        ns.state.parent.mkdir(parents=True, exist_ok=True)
        snapshot(root, ns.state)
    else:
        parser.error("pass --commit APP and exact reviewed file paths together")
