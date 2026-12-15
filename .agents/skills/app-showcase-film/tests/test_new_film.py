import json
import subprocess
from pathlib import Path

import filmcfg

ROOT = Path(__file__).resolve().parents[1]


def scaffold(app_repo, *extra):
    return subprocess.run(["bash", str(ROOT / "scripts" / "new_film.sh"), str(app_repo), *extra],
                          capture_output=True, text=True)


def test_new_film_scaffold(tmp_path):
    app = tmp_path / "my app"
    app.mkdir()
    r = scaffold(app, "--app", "my-app")
    assert r.returncode == 0, r.stderr
    film = app / "film"
    for p in ("film.json", ".gitignore", "PLAN.md", "README.md", "video/package.json",
              "video/src/lib/Clip.tsx", "video/src/Film.tsx", "music"):
        assert (film / p).exists(), p
    gi = (film / ".gitignore").read_text().split()
    for line in ("work/", "node_modules/", "out/", "music/stems/", "music/*.wav"):
        assert line in gi
    cfg = filmcfg.load(film)
    assert cfg.app == "my-app"
    assert cfg.repo_root == app.resolve()
    link = film / "video" / "public" / "clips"
    assert link.is_symlink() and str(link.readlink()) == "../../work/clips"


def test_new_film_refuses_existing(tmp_path):
    app = tmp_path / "app"
    (app / "film").mkdir(parents=True)
    (app / "film" / "keep.txt").write_text("mine")
    r = scaffold(app)
    assert r.returncode != 0
    assert "exists" in (r.stderr + r.stdout)
    assert (app / "film" / "keep.txt").read_text() == "mine"


def test_build_sh_syntax():
    assert subprocess.run(["bash", "-n", str(ROOT / "pipeline" / "build.sh")]).returncode == 0


def test_escaped_name_and_single_design_source(tmp_path):
    name = 'R&D "été"'
    result = scaffold(tmp_path, "--app", name)
    assert result.returncode == 0
    cfg = filmcfg.load(tmp_path / "film")
    assert cfg.app == name
    settings = cfg.film_dir / "video/src/data/settings.json"
    assert json.loads(settings.read_text())["wordmark"] == name
    assert json.loads(settings.read_text())["suffix"] == ""
    cfg.raw.update(clipAspect=[4, 3], brandSuffix="Pro")
    filmcfg.write_settings(cfg)
    assert json.loads(settings.read_text())["aspect"] == [4, 3]
    assert json.loads(settings.read_text())["suffix"] == "Pro"
    assert "capture" not in json.loads(settings.read_text())
