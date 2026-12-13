#!/usr/bin/env python3
"""Agent benchmark runner: what does a coding agent spend on 5 tasks in an app
generated from the template at a given revision? See README.md.

Run: uv run --no-project tools/agent_bench/run.py --help
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Protocol

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
TASKS_DIR = HERE / "tasks"
RESULTS_DIR = HERE / "results"
PROMPT_SUFFIX = (
    "\n\nWork in the current repository (a Flutter app built from the "
    "FlutterForge template; read AGENTS.md first). Finish with the project's "
    "verification passing."
)
USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read_tokens",
              "cache_creation_tokens", "cost_usd", "num_turns", "duration_s")
GIT_ENV = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null"}
GIT_ID = ["-c", "user.name=bench", "-c", "user.email=bench@localhost"]


class Engine(Protocol):
    name: str

    def run(self, prompt: str, cwd: Path, timeout_s: int) -> dict: ...


def empty_usage(error: str | None = None) -> dict:
    return {**{k: 0 for k in USAGE_KEYS}, "cost_usd": None, "engine_error": error}


def parse_claude_result(stdout: str) -> dict:
    """Pure: `claude -p --output-format json` stdout -> usage fields."""
    try:
        data = json.loads(stdout)
        if not isinstance(data, dict):
            raise ValueError("not an object")
    except ValueError:
        return empty_usage(f"unparseable output: {stdout[:300]}")
    usage = data.get("usage") or {}
    out = {
        "input_tokens": usage.get("input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "cache_read_tokens": usage.get("cache_read_input_tokens", 0),
        "cache_creation_tokens": usage.get("cache_creation_input_tokens", 0),
        "cost_usd": data.get("total_cost_usd"),
        "num_turns": data.get("num_turns", 0),
        "duration_s": round((data.get("duration_ms") or 0) / 1000, 1),
        "engine_error": None,
    }
    if data.get("is_error"):
        out["engine_error"] = str(data.get("result", "is_error"))[:300]
    return out


class ClaudeEngine:
    name = "claude"

    def __init__(self, model="sonnet", permission_mode="acceptEdits",
                 allowed_tools="Bash,Read,Edit,Write,Glob,Grep"):
        self.model, self.permission_mode, self.allowed_tools = model, permission_mode, allowed_tools

    def run(self, prompt: str, cwd: Path, timeout_s: int) -> dict:
        cmd = ["claude", "-p", prompt, "--output-format", "json", "--model", self.model,
               "--permission-mode", self.permission_mode, "--allowedTools", self.allowed_tools]
        started = time.monotonic()
        try:
            proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout_s)
        except subprocess.TimeoutExpired:
            return {**empty_usage(f"timeout after {timeout_s}s"), "duration_s": float(timeout_s)}
        except OSError as e:
            return empty_usage(f"cannot run claude: {e}")
        res = parse_claude_result(proc.stdout)
        if not res["duration_s"]:
            res["duration_s"] = round(time.monotonic() - started, 1)
        return res


ENGINES = {"claude": ClaudeEngine}


def results_filename(day: str, rev: str, model: str) -> str:
    return f"{day}-{rev[:7]}-{model.replace('/', '_')}.json"


def render_table(rows: list[dict]) -> str:
    lines = ["| task | accept | fverify | in | out | cache r/w | turns | min | files |",
             "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(
            f"| {r['id']} | {'PASS' if r['accept'] else 'FAIL'} | {'PASS' if r['fverify'] else 'FAIL'} "
            f"| {r['input_tokens']} | {r['output_tokens']} "
            f"| {r['cache_read_tokens']}/{r['cache_creation_tokens']} | {r['num_turns']} "
            f"| {r['duration_s'] / 60:.1f} | {r['files_changed']} |")
    return "\n".join(lines)


def sh(cmd, cwd, check=True, log=None, timeout=None):
    proc = subprocess.run(cmd, cwd=cwd, env=GIT_ENV, capture_output=True, text=True, timeout=timeout)
    if log is not None:
        Path(log).write_text(proc.stdout + proc.stderr)
    if check and proc.returncode != 0:
        raise SystemExit(f"command failed: {' '.join(map(str, cmd))}\n{proc.stdout[-500:]}{proc.stderr[-500:]}")
    return proc


def commit(app: Path, msg: str):
    sh(["git", "add", "-A"], app)
    sh(["git", *GIT_ID, "commit", "-q", "--allow-empty", "-m", msg], app)


def run_task(task: Path, base: Path, work: Path, engine: Engine | None, timeout_s: int, keep: bool) -> dict:
    app = work / task.name
    shutil.copytree(base, app, symlinks=True)
    sh(["git", "init", "-q"], app)
    commit(app, "bench base")
    if (task / "setup.sh").exists():
        sh(["bash", str(task / "setup.sh")], app)
        commit(app, "bench setup")
    usage = empty_usage()
    if engine is not None:
        prompt = (task / "spec.md").read_text() + PROMPT_SUFFIX
        usage = engine.run(prompt, app, timeout_s)
    acc = sh(["bash", str(task / "accept.sh")], app, check=False, timeout=1800)
    lines = (acc.stdout.strip().splitlines() or [""])
    fv = sh(["bash", "scripts/fverify.sh"], app, check=False, log=work / f"{task.name}.fverify.log", timeout=3600)
    sh(["git", "add", "-A"], app)
    names = sh(["git", "diff", "--cached", "--name-only", "HEAD"], app).stdout.split()
    stat = sh(["git", "diff", "--cached", "--shortstat", "HEAD"], app).stdout.strip()
    if not keep:
        shutil.rmtree(app, ignore_errors=True)
    return {"id": task.name, "accept": acc.returncode == 0, "accept_line": lines[-1],
            "fverify": fv.returncode == 0, **usage, "files_changed": len(names), "shortstat": stat}


def generate_base(rev: str, work: Path) -> tuple[str, Path]:
    full = sh(["git", "rev-parse", rev], REPO).stdout.strip()
    tpl = work / f"template-{full[:7]}"
    sh(["git", "worktree", "add", "-q", "--detach", str(tpl), full], REPO)
    try:
        base = work / "base_app"
        sh(["dart", str(tpl / "create_project.dart"), "--no-open", "--platforms=android", str(base)],
           work, log=work / "create.log", timeout=1800)
    finally:
        sh(["git", "worktree", "remove", "--force", str(tpl)], REPO, check=False)
    return full, base


def main(argv=None) -> int:
    sys.stdout.reconfigure(line_buffering=True)  # progress visible in a redirected log
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--rev", default="HEAD")
    p.add_argument("--tasks", help="comma-separated task ids (default: all)")
    p.add_argument("--engine", default="claude", choices=sorted(ENGINES))
    p.add_argument("--model", default="sonnet")
    p.add_argument("--permission-mode", default="acceptEdits")
    p.add_argument("--allowed-tools", default="Bash,Read,Edit,Write,Glob,Grep")
    p.add_argument("--timeout-min", type=int, default=45)
    p.add_argument("--work-dir", default=os.environ.get("AGENT_BENCH_DIR"))
    p.add_argument("--keep", action="store_true", help="keep per-task apps")
    p.add_argument("--dry-run", action="store_true", help="no agent; acceptance should FAIL")
    p.add_argument("--yes", action="store_true")
    a = p.parse_args(argv)

    ids = a.tasks.split(",") if a.tasks else sorted(d.name for d in TASKS_DIR.iterdir() if d.is_dir())
    tasks = [TASKS_DIR / i for i in ids]
    missing = [t.name for t in tasks if not t.is_dir()]
    if missing:
        p.error(f"unknown tasks: {missing}")
    engine = None if a.dry_run else ENGINES[a.engine](a.model, a.permission_mode, a.allowed_tools)
    if engine and not a.yes:
        if input(f"This runs {len(tasks)} real agent sessions (model {a.model}). Continue? [y/N] ").strip().lower() != "y":
            print("aborted")
            return 1
    work = Path(a.work_dir) if a.work_dir else Path(tempfile.mkdtemp(prefix="agent_bench_"))
    work.mkdir(parents=True, exist_ok=True)
    print(f"work dir: {work}")
    started = dt.datetime.now(dt.timezone.utc)
    rev, base = generate_base(a.rev, work)
    rows = []
    for t in tasks:
        print(f"== {t.name}", flush=True)
        rows.append(run_task(t, base, work, engine, a.timeout_min * 60, a.keep))
    print(render_table(rows))
    if engine:
        RESULTS_DIR.mkdir(exist_ok=True)
        out = RESULTS_DIR / results_filename(started.strftime("%Y-%m-%d"), rev, a.model)
        out.write_text(json.dumps({
            "rev": rev, "model": a.model, "permission_mode": a.permission_mode,
            "allowed_tools": a.allowed_tools, "engine": engine.name,
            "started_at": started.isoformat(), "tasks": rows}, indent=2) + "\n")
        print(f"results: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
