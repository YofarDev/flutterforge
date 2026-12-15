#!/bin/bash
# The skill's test suite.
cd "$(dirname "$0")"
exec uv run --with pytest --with numpy --with pillow --with soundfile --with scipy \
  --with pretty_midi --with pedalboard --with pyloudnorm --with librosa python -I -m pytest -q "$@"
