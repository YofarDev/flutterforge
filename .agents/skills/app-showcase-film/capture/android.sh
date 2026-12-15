#!/bin/bash
# Records one harness run on an Android device (see capture/android.py):
#   capture/android.sh --film <dir> <tag> [--run <name>] [-- extra harness args]
exec uv run --with numpy --with pillow python -I "$(dirname "$0")/android.py" "$@"
