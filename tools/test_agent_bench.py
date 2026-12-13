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
