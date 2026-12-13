#!/usr/bin/env bash
# =============================================================================
# flayout.sh — run the layout tests (testLayout, test/support/layout_matrix.dart)
# and print a short summary: which screen overflows, at which size, language
# and text scale.
#
# Usage: ./scripts/flayout.sh            # every test file calling testLayout(
#        ./scripts/flayout.sh PATH...    # only these test files
#
# Goes through ftest.sh (machine-wide queue) with its JSON file reporter, then
# flayout.py summarises the report. Exit 1 when anything fails. Needs `uv`.
# Bash 3.2 compatible.
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT=""
dir="$PWD"
while [ "$dir" != "/" ]; do
  [ -f "$dir/pubspec.yaml" ] && PROJECT_ROOT="$dir" && break
  dir="$(dirname "$dir")"
done
if [ -z "$PROJECT_ROOT" ]; then
  if [ -f create_project.dart ]; then
    echo "FlutterForge template repository: no app here (layout tests run in a generated app)."
    exit 0
  fi
  echo "Could not find pubspec.yaml."
  exit 1
fi
cd "$PROJECT_ROOT"

if ! command -v uv >/dev/null 2>&1; then
  echo "flayout needs uv (flayout.py)." >&2
  exit 1
fi

# -- Test files: arguments, else every test calling testLayout( -----------------
FILES=""
if [ "$#" -gt 0 ]; then
  for arg in "$@"; do
    if [ ! -f "$arg" ]; then
      echo "No such test file: $arg" >&2
      echo "Next: pass existing layout test files, or none to run them all." >&2
      exit 2
    fi
    FILES="$FILES $arg"
  done
else
  FILES="$(grep -rl --include='*_test.dart' 'testLayout(' test 2>/dev/null | LC_ALL=C sort | tr '\n' ' ' || true)"
fi
if [ -z "${FILES// /}" ]; then
  echo "No layout tests: no test file under test/ calls testLayout(."
  echo "Next: see test/features/home/home_layout_test.dart for an example."
  exit 0
fi

# -- Run through ftest.sh with a JSON report in the logs directory --------------
LOG_DIR=".dart_tool/flutterforge/logs"
mkdir -p "$LOG_DIR"
REPORT="$LOG_DIR/flayout-$(date +%Y%m%d-%H%M%S)-$$.json"
OUTPUT="$(mktemp "${TMPDIR:-/tmp}/flayout-out.XXXXXX")"
trap 'rm -f "$OUTPUT"' EXIT

# Keep the 10 newest reports.
# shellcheck disable=SC2012
ls -t "$LOG_DIR"/flayout-*.json 2>/dev/null | sed -n '11,$p' | while IFS= read -r old; do rm -f "$old"; done || true

# shellcheck disable=SC2086
"$SCRIPT_DIR/ftest.sh" --file-reporter "json:$REPORT" $FILES >"$OUTPUT" 2>&1 || true

if [ ! -s "$REPORT" ]; then
  echo "Layout checks: flutter test produced no report"
  tail -n 20 "$OUTPUT"
  echo "Next: run ./scripts/ftest.sh ${FILES# } and read its output."
  exit 1
fi

uv run --no-project "$SCRIPT_DIR/flayout.py" "$REPORT" --log "$REPORT"
