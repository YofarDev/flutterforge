"""Scaffold a film in an existing app repository."""
import argparse
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import filmcfg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("--app")
    args = parser.parse_args()
    repo = args.repo.resolve(strict=True)
    app = args.app or re.sub("[ _]", "-", repo.name.lower())
    dest = repo / "film"
    if dest.exists() or dest.is_symlink():
        parser.error(f"{dest} already exists")
    with tempfile.TemporaryDirectory(dir=repo) as tmp:
        film = Path(tmp) / "film"
        shutil.copytree(ROOT / "templates/film", film)
        data = film / "film.json"
        data.write_text(json.dumps({**json.loads(data.read_text()), "app": app}, ensure_ascii=False, indent=2) + "\n")
        cfg = filmcfg.load(film)
        for doc in film.glob("*.md"):
            doc.write_text(doc.read_text().replace("__APP__", app))
        (film / "music").mkdir()
        shutil.copytree(ROOT / "templates/remotion", film / "video",
                        ignore=shutil.ignore_patterns("node_modules", ".remotion", "dist", "out", "clips"))
        (film / "video/public").mkdir(exist_ok=True)
        (film / "video/public/clips").symlink_to("../../work/clips")
        filmcfg.write_settings(cfg)
        film.rename(dest)
    print(f"scaffolded {dest} (app: {app})")
    print("next: configure film.json, run doctor and get approval for PLAN.md")


if __name__ == "__main__":
    main()
