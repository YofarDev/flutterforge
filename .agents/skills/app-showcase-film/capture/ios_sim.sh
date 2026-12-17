#!/bin/bash
# Records one harness run on an iOS simulator (see capture/ios_sim.py):
#   capture/ios_sim.sh --film <dir> <tag> [--run <name>] [-- extra harness args]
exec uv run --with numpy --with pillow python -I "$(dirname "$0")/ios_sim.py" "$@"
