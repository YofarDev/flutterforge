#!/bin/bash
set -euo pipefail
exec uv run --with numpy --with pillow --with soundfile --with scipy --with pedalboard \
  --with pyloudnorm --with pretty_midi --with librosa python -I "$(dirname "$0")/build.py" "$@"
