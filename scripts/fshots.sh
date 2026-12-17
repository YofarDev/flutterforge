#!/usr/bin/env bash
# Scripted App Store / Play screenshot pipeline (see fshots.py).
# Requires uv. Runs under macOS stock Bash 3.2.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  cat <<'USAGE'
Usage: fshots.sh [--root DIR] [--config FILE] <command> [options]

Commands (each prints only ERR/WARN lines plus one final "FSHOTS <cmd> ok|fail ..." line):
  capture       drive the harness on the simulators (one at a time), per device/locale
  render        stage captures, run the promo generator, install into <out_dir>/<version>
  copy-parents  copy parent locale renders into tier-P locales
  qa            check captures and renders (size, alpha, blank, count, status bar)
  accept        write the baseline accepted.json of the current renders
  diff          compare renders with the baseline (same/noise/changed/new/gone)
  sheet         contact sheet of changed shots (or --all)
  copy-check    caption gate: slides, fields, markers, widths, glossary, font glyphs
  kit [--check] install (or check drift of) the shared Dart harness kit
  refresh       capture, render, copy-parents, qa, diff + sheet (first run: sheet --all)
  status        one line per device: captures, renders, baseline

Common options: --devices a,b  --locales x,y (store locales)  --shots s,t  -v
  capture: --fresh --shutdown-others --idle-timeout MIN --retries N
  render:  --captures DIR --engine s4m|uv|auto  --workers N (default: up to 4)
           --assets screenshots,creative (install only that group)
           --slides a,b (preview: nothing is installed)
  qa:      --no-captures        diff: --noise-dh N --noise-mad X
  sheet:   --all                kit: --check

Config: store_shots.yaml at the app root. Exit: 0 ok, 1 problems, 2 usage/config,
3 simulator or emulator busy.
USAGE
}

case "${1:-}" in
  -h|--help|"") usage; exit 0 ;;
esac

command -v uv >/dev/null 2>&1 || { echo 'fshots: error: uv is required.' >&2; exit 2; }

# Extract --root DIR (explicit app root); pass everything else through.
ROOT=""
ARGS=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    --root)
      [ "$#" -ge 2 ] || { echo 'fshots: error: --root needs a directory.' >&2; exit 2; }
      ROOT="$2"; shift 2 ;;
    --root=*) ROOT="${1#--root=}"; shift ;;
    *) ARGS+=("$1"); shift ;;
  esac
done

if [ -z "$ROOT" ]; then
  dir="$PWD"
  while :; do
    if [ -f "$dir/pubspec.yaml" ]; then ROOT="$dir"; break; fi
    [ "$dir" = "/" ] && break
    dir="$(dirname "$dir")"
  done
fi
if [ -z "$ROOT" ]; then
  echo 'fshots: error: no pubspec.yaml found above the current directory (use --root DIR).' >&2
  exit 2
fi

exec uv run --no-project --with pillow --with 'pyyaml>=6' --with fonttools python "$SCRIPT_DIR/fshots.py" --root "$ROOT" ${ARGS[@]+"${ARGS[@]}"}
