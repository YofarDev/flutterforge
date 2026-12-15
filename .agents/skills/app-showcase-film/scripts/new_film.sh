#!/bin/bash
set -euo pipefail
exec uv run python -I "$(dirname "$0")/new_film.py" "$@"
