#!/bin/bash
# Records one harness run on macOS (see capture/macos.py for the details):
#   capture/macos.sh --film <dir> <tag> [--run <name>] [-- extra harness args]
exec uv run --with numpy --with pillow python -I "$(dirname "$0")/macos.py" "$@"
