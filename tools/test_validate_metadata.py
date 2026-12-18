"""Offline ASC metadata checks for initial releases and updates."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/app-store-release/scripts/validate_metadata.py"


def validate(root, *args):
    return subprocess.run([sys.executable, "-I", str(SCRIPT), str(root), *args],
                          capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path):
    info = tmp_path / "metadata/app-info"
    version = tmp_path / "metadata/version/2.0"
    info.mkdir(parents=True)
    version.mkdir(parents=True)
    privacy = "https://example.org/privacy"
    (info / "fr-FR.json").write_text(json.dumps(dict(name="Demo", subtitle="Calcul mental",
                                                      privacyPolicyUrl=privacy)))
    data = dict(keywords="chiffres,équations", promotionalText="Défis quotidiens",
                description=privacy + " https://www.apple.com/legal/internet-services/itunes/dev/stdeula/",
                supportUrl="https://example.org/support")
    return tmp_path, version / "fr-FR.json", data


def test_release_modes(repo):
    root, path, data = repo
    path.write_text(json.dumps(data))
    assert validate(root).returncode == 2
    assert validate(root, "--first-release", "--update").returncode == 2
    assert validate(root, "--first-release").returncode == 0
    assert "whatsNew required" in validate(root, "--update").stdout
    path.write_text(json.dumps(dict(data, whatsNew="x" * 4000)))
    assert validate(root, "--update").returncode == 0
    assert validate(root, "--first-release").returncode == 1


@pytest.mark.parametrize("changes", [dict(whatsNew="  "), dict(whatsNew="x" * 4001),
                                     dict(keywords="test,ab"), dict(keywords="漢字"), dict(keywords=None)])
def test_bad_update(repo, changes):
    root, path, data = repo
    data["whatsNew"] = "Nouveaux exercices"
    path.write_text(json.dumps({**data, **changes}))
    result = validate(root, "--update")
    assert result.returncode == 1 and "VIOLATION" in result.stdout


def test_empty_repository(tmp_path):
    (tmp_path / "metadata/version/1").mkdir(parents=True)
    assert validate(tmp_path, "--first-release").returncode == 1


def test_version_selection(repo):
    root, path, data = repo
    path.write_text(json.dumps(data))
    old = root / "metadata/version/1.0"
    old.mkdir()
    (old / path.name).write_text("{}")
    assert validate(root, "--first-release").returncode == 1
    assert validate(root, "--first-release", "--version", "2.0").returncode == 0
    assert validate(root, "--first-release", "--version", "1.0").returncode == 1
    assert validate(root, "--first-release", "--version", "3.0").returncode == 1
