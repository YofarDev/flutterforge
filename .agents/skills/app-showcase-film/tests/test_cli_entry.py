"""Every script runs the way build.sh runs it: `python -I <script> --help`
(-I drops the script's folder from sys.path, so each script must add its
sibling folders itself)."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ["pipeline/build.py", "pipeline/beatgrid.py", "qa/readcheck.py", "capture/android.py", "capture/web.py",
           "scripts/retro.py", "scripts/new_film.py", "pipeline/sync.py", "pipeline/runaudio.py", "pipeline/events.py", "pipeline/mixfilm.py",
           "music/compose.py", "music/mix.py", "qa/check_take.py", "qa/check_film.py",
           "regress/compare.py", "capture/macos.py", "scripts/lint_memory.py"]


@pytest.mark.parametrize("script", SCRIPTS)
def test_script_runs_isolated(script, tmp_path):
    r = subprocess.run([sys.executable, "-I", str(ROOT / script), "--help"], capture_output=True, text=True,
                       cwd=tmp_path)
    assert "ModuleNotFoundError" not in r.stderr, r.stderr
    assert "Traceback" not in r.stderr, r.stderr
