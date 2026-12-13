#!/usr/bin/env bash
# Google Play store listing through the Play Developer API (see fplay.py).
# Requires uv. Runs under macOS stock Bash 3.2.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  cat <<'USAGE'
Usage: fplay.sh [--root DIR] [--config FILE] <command> [options]

Commands (each prints problem lines, the changes, and one final "FPLAY <cmd> ok|fail ..." line):
  check     offline: text limits, metadata-policy lint, images, screenshot eligibility
  diff      read-only: local listing vs live, per language and image set
  push      check + diff, upload what differs, validate, commit as a draft (one edit, all languages)
  pull      write the live listing to <work_dir>/live/<locale>.txt and images.json
  notes F   release notes from <xx-YY>...</xx-YY> blocks onto a track's release

Common options: --locales a,b  --key FILE  --jobs N (default 4)  -v
  push/notes: --pending-checked required after checking Publishing overview (except --validate-only)
  diff/push: --text-only --images-only --force-images
  push:      --validate-only --submit (default: save a draft, not sent for review)
  pull:      --out DIR
  notes:     --track production|beta|alpha|internal  --version-code N
             --validate-only --submit (default: draft)

Config: play_listing.yaml at the app root. Key: --key, $FPLAY_KEY, config `key:`,
or ~/.config/flutterforge/play-service-account.json (never inside the repo).
Exit: 0 ok, 1 problems, 2 usage/config, 3 credentials/access.
USAGE
}

case "${1:-}" in
  -h|--help|"") usage; exit 0 ;;
esac

command -v uv >/dev/null 2>&1 || { echo 'fplay: error: uv is required.' >&2; exit 2; }

ROOT=""
ARGS=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    --root)
      [ "$#" -ge 2 ] || { echo 'fplay: error: --root needs a directory.' >&2; exit 2; }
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
  echo 'fplay: error: no pubspec.yaml found above the current directory (use --root DIR).' >&2
  exit 2
fi

exec uv run --no-project --with pillow --with 'pyyaml>=6' \
  --with 'google-api-python-client>=2.204.1' --with 'google-auth>=2.20' \
  python "$SCRIPT_DIR/fplay.py" ${ARGS[@]+"${ARGS[@]}"} --root "$ROOT"
