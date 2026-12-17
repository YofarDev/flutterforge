"""Unit tests for .agents/skills/ios-readiness/scripts/ios_audit.py: privacy manifest tracking keys."""

import json
import plistlib
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/ios-readiness/scripts/ios_audit.py"


def audit(tmp_path, manifest, admob=False, att=False):
    """Run the audit on a minimal app; return its privacy-tracking* findings by id."""
    runner = tmp_path / "ios/Runner"
    runner.mkdir(parents=True)
    (tmp_path / "pubspec.yaml").write_text(
        "name: demo\nversion: 1.0.0+1\ndependencies:\n  flutter:\n    sdk: flutter\n"
        + ("  google_mobile_ads: ^6.0.0\n" if admob else ""))
    info = {"CFBundleName": "Demo"}
    if att:
        info["NSUserTrackingUsageDescription"] = "Ads"
    (runner / "Info.plist").write_bytes(plistlib.dumps(info))
    (runner / "PrivacyInfo.xcprivacy").write_bytes(plistlib.dumps(manifest))
    out = subprocess.run([sys.executable, "-I", str(SCRIPT), str(tmp_path), "--json"],
                         capture_output=True, text=True, check=True).stdout
    data = json.loads(out)
    found = data["findings"] if isinstance(data, dict) else data
    assert any(f["id"] == "privacy-manifest" and f["level"] == "INFO" for f in found)
    return {f["id"]: f for f in found if f["id"].startswith("privacy-tracking")}


@pytest.mark.parametrize("manifest, needle", [
    ({"NSPrivacyTracking": True, "NSPrivacyTrackingDomains": []}, "empty NSPrivacyTrackingDomains"),
    ({"NSPrivacyTracking": True}, "no NSPrivacyTrackingDomains key"),
    ({"NSPrivacyTracking": False, "NSPrivacyTrackingDomains": ["ads.example.com"]}, "has entries"),
    ({"NSPrivacyTrackingDomains": ["ads.example.com"]}, "has entries"),
])
def test_invalid_combinations_fail(tmp_path, manifest, needle):
    found = audit(tmp_path, manifest)
    assert list(found) == ["privacy-tracking"]
    assert found["privacy-tracking"]["level"] == "FAIL"
    assert needle in found["privacy-tracking"]["title"]


@pytest.mark.parametrize("manifest", [
    {"NSPrivacyTracking": True, "NSPrivacyTrackingDomains": ["ads.example.com"]},
    {"NSPrivacyTracking": False},
])
def test_valid_combinations_are_silent(tmp_path, manifest):
    assert audit(tmp_path, manifest) == {}


def test_admob_with_tracking_prompt_is_only_a_label_reminder(tmp_path):
    found = audit(tmp_path, {"NSPrivacyTracking": False}, admob=True, att=True)
    assert list(found) == ["privacy-tracking-label"]
    reminder = found["privacy-tracking-label"]
    assert reminder["level"] == "INFO"
    assert "used for tracking" in reminder["fix"] and "true" not in reminder["fix"].lower()


def test_admob_without_tracking_prompt_has_no_reminder(tmp_path):
    assert audit(tmp_path, {"NSPrivacyTracking": False}, admob=True) == {}


def test_admob_does_not_hide_an_invalid_manifest(tmp_path):
    found = audit(tmp_path, {"NSPrivacyTracking": True, "NSPrivacyTrackingDomains": []}, admob=True, att=True)
    assert [f["level"] for f in found.values()] == ["FAIL"]
