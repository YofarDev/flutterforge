"""Test exports and QA without requiring Chrome."""
import importlib.util
import os
import shutil
import threading
import time
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/store-screenshots/scripts/app_store_promo_generator.py"
spec = importlib.util.spec_from_file_location("promo", SCRIPT)
promo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(promo)


@pytest.fixture
def config(tmp_path):
    return promo.Config({"locales": ["fr"], "export_dir": "export", "tablets": {"tablet7": ["a"]},
                         "slides": [{"id": "a"}, {"id": "b"}]}, tmp_path, "test")


@pytest.fixture
def job(config, tmp_path):
    obj = promo.Job(config, {}, tmp_path)
    yield obj
    shutil.rmtree(obj.work, ignore_errors=True)


def test_partial_export_blocked(config, tmp_path):
    with pytest.raises(promo.PromoError, match="complete set"):
        promo.Job(config, {"slides": "b", "export": True}, tmp_path)


@pytest.mark.parametrize("level,strict", [("error", False), ("warn", True)])
def test_bad_qa_never_exports(config, tmp_path, monkeypatch, level, strict):
    monkeypatch.setenv("SCRIPT4ME_OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(promo, "load_config", lambda _: config)
    monkeypatch.setattr(promo.Job, "run", lambda self: getattr(self.report, level)("fr", "a", "bad"))
    monkeypatch.setattr(promo.Job, "export", lambda self: pytest.fail("unsafe export"))
    with pytest.raises(SystemExit) as exc:
        promo.process_files(["promo.json"], "", "", "", "", False, True, strict, False, "", "", "")
    assert exc.value.code == 1


def test_export_preserves_old_set_on_copy_error(job):
    dest = job.cfg.export_dir / "fr/phone"
    dest.mkdir(parents=True)
    (dest / "01_a.png").write_bytes(b"old")
    new = job.run_dir / "01_a.png"
    new.write_bytes(b"new")
    job.outputs[("fr", "phone")] = [{"path": new}, {"path": job.run_dir / "02_b.png"}]
    with pytest.raises(FileNotFoundError):
        job.export()
    assert (dest / "01_a.png").read_bytes() == b"old"


def test_tablet_requires_own_capture_and_preserves_orientation(job):
    folder = job.cfg.screens_dir / "fr"
    folder.mkdir(parents=True)
    Image.new("RGB", (800, 600), "blue").save(folder / "a.png")
    assert job.render_tablet("fr", "tablet7") == []
    assert job.report.count("error") == 1
    (folder / "tablet7").mkdir()
    shutil.copy(folder / "a.png", folder / "tablet7/a.png")
    record, = job.render_tablet("fr", "tablet7")
    assert (record["width"], record["height"]) == (1920, 1080)
    assert record["text"] == [] and job.report.count("error") == 1


@pytest.mark.parametrize("h,errors", [(800, 0), (828, 0), (829, 1)])
def test_play_ratio(job, h, errors):
    png = BytesIO()
    Image.new("RGB", (360, h)).save(png, "PNG")
    path = job.run_dir / "shot.png"
    path.write_bytes(png.getvalue())
    job.check_image({"slide": "a", "path": str(path)}, "fr", "phone", 360, h, 0, {}, {}, png.getvalue())
    assert job.report.count("error") == errors


def test_hook_comparison_at_measured_width(tmp_path):
    import subprocess
    import sys

    images = [tmp_path / f"{n}.png" for n in range(7)]
    for image in images:
        Image.new("RGB", (80, 120)).save(image)
    out = tmp_path / "pilot/review.html"
    cmd = [sys.executable, "-I", str(SCRIPT.with_name("compare_hooks.py")),
           "--width", "139", "--market", "Play <FR>", "--out", str(out)]
    for i, image in enumerate(images):
        cmd.extend(["--variant" if i < 2 else "--competitor", str(image)])
    subprocess.run(cmd, check=True)
    html = out.read_text()
    assert html.count('width="139"') == 7 and "Play &lt;FR&gt;" in html


def creative_cfg(tmp_path, assets, copy=None):
    return promo.Config({"locales": ["fr"], "export_dir": "export", "creative_assets": assets,
                         "copy": {"fr": copy or {}}}, tmp_path, "test")


@pytest.mark.parametrize("assets", [{"banner": {"screens": ["a"]}}, {"header": {"layout": "hero", "screens": ["a"]}},
                                    {"header": {}}])
def test_creative_config_rejected(tmp_path, assets):
    with pytest.raises(promo.PromoError, match="creative_assets"):
        creative_cfg(tmp_path, assets)


def test_creative_specs_and_layers_keep_the_message_in_the_safe_area():
    for name, spec in promo.CREATIVE.items():
        (w, h), (x, y, sw, sh) = spec["size"], spec["safe"]
        assert 0 < x and x + sw < w and 0 < y and y + sh < h and x * 2 + sw == w
        main = promo.creative_layers("creative_split", {"screens": ["a", "b", "c"]}, spec)[-1]
        assert main["screen"] == "a" and 0.5 < main["x"] < 1 and main["y"] + main["h"] / 2 == pytest.approx(0.5)
        sides = promo.creative_layers("creative_center", {"screens": ["a", "b"]}, spec)
        assert sides[0]["x"] > 1 and sides[1]["x"] < 0  # auxiliary area only


def test_creative_render_is_opaque_png_and_exported(tmp_path):
    cfg = creative_cfg(tmp_path, {"header": {"layout": "creative_custom", "copy": "header"}},
                       {"header": {"headline": "Télécharger sur Google Play 5 €"}})
    obj = promo.Job(cfg, {"assets": "creative", "output_format": "jpg"}, tmp_path)
    # the same document twice with different metrics: exercise the checks, not the cache
    obj.cache = promo.NoCache()
    png = BytesIO()
    Image.new("RGBA", (3840, 1646), (9, 9, 9, 90)).save(png, "PNG")
    inside = {"id": "header", "overflow": False, "headlinePx": 100, "headlineMin": 50, "headlineLines": 1,
              "subPx": 0, "subLines": 0, "ink": [1200, 600, 400, 200]}

    class FakeRenderer:
        ink = inside

        def render(self, *_):
            return png.getvalue(), png.getvalue(), {"texts": [self.ink]}, {}

    try:
        assert obj.devices == []
        obj.render_creative(FakeRenderer(), "fr", "header")
        assert obj.report.count("error") == 0
        obj.set_checks()
        assert obj.report.count("warning") == 2  # price and other platform
        FakeRenderer.ink = {**inside, "ink": [900, 600, 400, 200]}
        obj.render_creative(FakeRenderer(), "fr", "header")
        assert "safe area" in obj.report.items[-1]["message"]
        obj.creative_sheet(obj._ui_font(20))
        obj.report.items.clear()
        obj.export()
    finally:
        shutil.rmtree(obj.work, ignore_errors=True)
    with Image.open(cfg.export_dir / "fr/creative/header.png") as image:
        assert image.mode == "RGB" and image.size == (3840, 1646) and image.format == "PNG"


def test_render_cache_issues_are_those_of_one_thread_only():
    report = promo.Report()
    with report.capture() as mine:
        report.warn("fr", "a", "mine")
        other = threading.Thread(target=lambda: report.warn("de", "b", "theirs"))
        other.start()
        other.join()
    assert [i["message"] for i in mine] == ["mine"]
    assert [i["message"] for i in report.items] == ["mine", "theirs"]


def test_prepared_files_give_the_same_url_in_every_run(tmp_path):
    source = tmp_path / "screen.png"
    Image.new("RGB", (40, 80), "red").save(source)
    urls = []
    for run in ("run1", "run2"):
        assets = promo.Assets(tmp_path / run)
        urls.append(assets.screen(source, [0, 0, 1, 0.5])[0])
    assert urls[0] == urls[1]


def test_render_cache_prunes_entries_nothing_used(tmp_path):
    old, recent = tmp_path / "old", tmp_path / "recent"
    old.mkdir()
    recent.mkdir()
    past = time.time() - (promo.CACHE_DAYS + 1) * 86400
    os.utime(old, (past, past))
    promo.RenderCache(tmp_path, "salt")
    assert recent.is_dir() and not old.exists()


def test_play_stress_run_excludes_native_tablets(tmp_path):
    cfg = promo.Config({"locales": ["de-DE", "ar"], "fallback_locale": "en-GB",
                        "output": {"devices": ["phone", "tablet7", "tablet10"]},
                        "slides": [{"id": "hook"}]}, tmp_path, "stress")
    job = promo.Job(cfg, {"devices": "phone"}, tmp_path)
    try:
        assert job.devices == ["phone"] and job.locales == ["de-DE", "ar"]
        assert cfg.export_dir is None
    finally:
        shutil.rmtree(job.work, ignore_errors=True)
