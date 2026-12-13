"""Test exports and QA without requiring Chrome."""
import importlib.util
import shutil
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
