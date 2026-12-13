"""Tests for tools/agent_bench/run.py (no network, no claude, no flutter).

Run: uv run --no-project --with pytest pytest -q tools/test_agent_bench.py
"""

import importlib.util
import json
import sys
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "agent_bench_run", Path(__file__).resolve().parent / "agent_bench" / "run.py")
run = importlib.util.module_from_spec(_spec)
sys.modules["agent_bench_run"] = run
_spec.loader.exec_module(run)

SAMPLE = {
    "usage": {"input_tokens": 10, "output_tokens": 20,
              "cache_read_input_tokens": 300, "cache_creation_input_tokens": 40},
    "num_turns": 7, "duration_ms": 90500, "total_cost_usd": 0.42,
    "is_error": False, "result": "done",
}


def test_parse_full():
    r = run.parse_claude_result(json.dumps(SAMPLE))
    assert (r["input_tokens"], r["output_tokens"]) == (10, 20)
    assert (r["cache_read_tokens"], r["cache_creation_tokens"]) == (300, 40)
    assert (r["num_turns"], r["duration_s"], r["cost_usd"]) == (7, 90.5, 0.42)
    assert r["engine_error"] is None


def test_parse_missing_usage():
    r = run.parse_claude_result("{}")
    assert r["input_tokens"] == 0 and r["num_turns"] == 0
    assert r["cost_usd"] is None and r["engine_error"] is None


def test_parse_garbage():
    r = run.parse_claude_result("x" * 500)
    assert r["engine_error"] and len(r["engine_error"]) < 400


def test_parse_is_error():
    r = run.parse_claude_result(json.dumps({**SAMPLE, "is_error": True, "result": "boom"}))
    assert r["engine_error"] == "boom"


def test_table_one_row_per_task():
    row = {**run.empty_usage(), "id": "01_x", "accept": True, "fverify": False, "files_changed": 3}
    lines = run.render_table([row, {**row, "id": "02_y"}]).splitlines()
    assert len(lines) == 4 and "01_x" in lines[2] and "FAIL" in lines[3]


def test_results_filename():
    assert run.results_filename("2026-12-13", "abcdef1234", "sonnet") == "2026-12-13-abcdef1-sonnet.json"


def test_results_filename_second_run():
    assert run.results_filename("2026-12-13", "abcdef1234", "zcode-fast", 2) == "2026-12-13-abcdef1-zcode-fast-run2.json"


def test_free_results_path_skips_existing(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "RESULTS_DIR", tmp_path)
    (tmp_path / run.results_filename("2026-12-13", "abcdef1", "m")).write_text("{}")
    assert run.free_results_path("2026-12-13", "abcdef1", "m").name.endswith("-m-run2.json")


def test_zcode_parse_ok():
    r = run.parse_zcode_run(0, '{"outcome":"done"}', json.dumps({"totalTokens": 142472, "phase": "exited"}))
    assert r["total_tokens"] == 142472 and r["engine_error"] is None
    assert run.total_tokens(r) == 142472


def test_zcode_parse_pending_and_timeout():
    r = run.parse_zcode_run(5, "approval: Bash rm -rf /x", json.dumps({"totalTokens": 900}), denied=2)
    assert r["total_tokens"] == 900 and r["engine_error"].startswith("still pending")
    assert r["denied_requests"] == 2
    ok = run.parse_zcode_run(0, "", json.dumps({"totalTokens": 5}), denied=1)
    assert ok["engine_error"] is None and ok["denied_requests"] == 1
    assert run.parse_zcode_run(3, "", "{}")["engine_error"].startswith("timeout")


def test_zcode_parse_bad_status():
    r = run.parse_zcode_run(0, "", "not json")
    assert r["total_tokens"] == 0 and "unparseable status" in r["engine_error"]


def test_total_tokens_sums_claude_parts():
    row = {**run.empty_usage(), "input_tokens": 1, "output_tokens": 2, "cache_read_tokens": 3,
           "cache_creation_tokens": 4}
    assert run.total_tokens(row) == 10


def test_zcode_engine_refuses_dir_outside_its_root(tmp_path, monkeypatch):
    monkeypatch.setattr(run, "zcode_bin", lambda: "/bin/false")
    r = run.ZcodeEngine("fast").run("x", tmp_path, 10)
    assert "zcode needs the app under" in r["engine_error"]
    assert not (tmp_path / run.ZCODE_TASK_FILE).exists()


def test_default_model_per_engine():
    assert run.DEFAULT_MODEL == {"claude": "sonnet", "zcode": "fast"}
