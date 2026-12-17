"""app-store-release skill: the purchases against the listing, and their review screenshots."""
import importlib.util
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/app-store-release/scripts/store_products.py"
spec = importlib.util.spec_from_file_location("store_products", SCRIPT)
sp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sp)

PRODUCTS = {
    "subscriptions": {"data": [
        {"id": "1", "attributes": {"productId": "x.monthly", "subscriptionPeriod": "ONE_MONTH"}},
        {"id": "2", "attributes": {"productId": "x.yearly", "subscriptionPeriod": "ONE_YEAR"}}]},
    "iap": {"data": [{"id": "3", "attributes": {"productId": "x.credits"}}]}}


@pytest.fixture
def root(tmp_path):
    (tmp_path / "metadata/version/1.0").mkdir(parents=True)
    (tmp_path / "products.json").write_text(json.dumps(PRODUCTS))
    return tmp_path


def check(root, capsys, texts, *extra):
    for loc, text in texts.items():
        (root / f"metadata/version/1.0/{loc}.json").write_text(json.dumps({"description": text}))
    code = sp.main(["check", "9", "--root", str(root), "--products", str(root / "products.json"), *extra])
    return code, capsys.readouterr().out


def test_periods_that_are_not_sold(root, capsys):
    sold = {"en-US": "Monthly and yearly plans. Midweek is fine.", "zh-Hant": "月和年方案"}
    assert check(root, capsys, sold)[0] == 0
    code, out = check(root, capsys, {
        "en-US": "Plans:\nWeekly, monthly and yearly", "fr-FR": "Abonnement hebdomadaire", "ru": "Еженедельно, неделя",
        "zh-Hant": "週、月和年方案", "ar-SA": "اشتراك أسبوعي", "th": "แพ็กเกจรายสัปดาห์"})
    assert code == 1 and out.count("READ ") == 6 and "monthly is not sold" not in out


def test_other_public_texts_and_empty_listing(root, capsys):
    assert check(root, capsys, {})[0] == 2
    (root / "support.html").write_text("<p>\nThe weekly plan</p>")
    code, out = check(root, capsys, {"en-US": "x"}, "--also", "support.html")
    assert code == 1 and "support.html:2" in out


def test_review_screenshots(root, capsys, monkeypatch):
    calls = []

    def asc(*args):
        calls.append(args)
        if "view" in args:
            if args[-3] == "1":
                return {"data": {"type": "x", "id": "s1"}}  # already there
            if args[0] == "subscriptions":
                raise sp.AscError("no App Store review screenshot found: resource not found")
            return {"data": {"type": "", "id": ""}}
        return {}

    monkeypatch.setattr(sp, "asc", asc)
    base = ["shots", "9", "--products", str(root / "products.json"), "--dir", str(root / "shots")]
    (root / "shots/en/iphone").mkdir(parents=True)
    (root / "shots/en/iphone/02_x.yearly.png").write_bytes(b"")
    assert sp.main(base) == 1 and "MISS x.credits" in capsys.readouterr().out
    (root / "shots/en/iphone/03_x.credits.png").write_bytes(b"")
    assert sp.main(base) == 0 and not [c for c in calls if "create" in c]
    stuck = {"data": {"id": "s", "attributes": {"assetDeliveryState": {"state": "UPLOAD_COMPLETE"}}}}
    with monkeypatch.context() as m:
        m.setattr(sp, "asc", lambda *a: stuck)
        assert sp.main(base) == 1 and "WAIT x.monthly" in capsys.readouterr().out
    assert sp.main([*base, "--apply"]) == 0
    assert [c[c.index("create") + 2] for c in calls if "create" in c] == ["2", "3"]
