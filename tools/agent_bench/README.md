# Agent benchmark

Measures what a coding agent spends (tokens, cost, turns, minutes, files
touched) on five representative tasks in an app generated from the template at
a given git revision, and whether the result is accepted and passes
`scripts/fverify.sh`.

Tasks (`tasks/<id>/`, each with `spec.md`, `accept.sh`, optional `setup.sh`):
`01_static_help`, `02_invoice_list`, `03_counter_rule`, `04_spanish`,
`05_async_regression`. `accept.sh` is an independent check run from the app
root (exit 0 = pass).

## Usage

```
# Prove acceptance fails on an untouched app (no agent, no cost)
uv run --no-project tools/agent_bench/run.py --dry-run --tasks 01_static_help,05_async_regression --yes

# Baseline at a commit (real agent sessions)
uv run --no-project tools/agent_bench/run.py --rev <sha> --model sonnet
```

Options: `--tasks`, `--model`, `--permission-mode`, `--allowed-tools`,
`--timeout-min`, `--work-dir` (or `AGENT_BENCH_DIR`), `--keep`, `--yes`.
Results go to `results/<date>-<shortrev>-<model>.json` (dry runs print only).

## Cost warning

Each task is a real agent session. A full run is five sessions of up to 45
minutes each; the runner asks for confirmation unless `--yes`.

## Noise rule

Use the same model and permissions for every run. A difference that would
change a decision gets 2 more runs per task on both sides.

Not shipped to generated apps and never run by `verify_template.sh` (only its
unit test, `tools/test_agent_bench.py`, is).
