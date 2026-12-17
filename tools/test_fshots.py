"""Tests for scripts/fshots.py.

Run: uv run --no-project --with pytest --with pillow --with 'pyyaml>=6' --with fonttools pytest -q tools/test_fshots.py
"""

import importlib.util
import json
import random
import shutil
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import yaml
from PIL import Image

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
_spec = importlib.util.spec_from_file_location("fshots", SCRIPTS / "fshots.py")
fshots = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fshots)

SIZE = (40, 80)
IPAD = (60, 80)
DUO_OUTER = (40, 58)  # the foldable test device: outer and inner display
DUO_INNER = (56, 80)


# --------------------------------------------------------------------------- fixtures

def mkpng(path, size=SIZE, kind="noise", seed=1):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "flat":
        im = Image.new("RGB", size, (200, 200, 200))
    elif kind == "alpha":
        im = Image.frombytes("RGBA", size, random.Random(seed).randbytes(size[0] * size[1] * 4))
    elif kind == "uniformtop":
        im = Image.frombytes("RGB", size, random.Random(seed).randbytes(size[0] * size[1] * 3))
        im.paste((255, 255, 255), (0, 0, size[0], max(8, size[1] // 10)))
    else:
        im = Image.frombytes("RGB", size, random.Random(seed).randbytes(size[0] * size[1] * 3))
    im.save(path)
    return path


def make_font(path, family, chars):
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    names = [".notdef"] + ["g%d" % ord(c) for c in chars]
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(names)
    fb.setupCharacterMap({ord(c): "g%d" % ord(c) for c in chars})
    glyph = TTGlyphPen(None).glyph()
    fb.setupGlyf({n: glyph for n in names})
    fb.setupHorizontalMetrics({n: (500, 0) for n in names})
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": family, "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fb.save(str(path))


def make_app(tmp, locales=None, copy=None, slides=None, devices=("iphone",), crop_top=0.06, shots=("a", "b"),
             theme=None, promo_locales=None, version="1.0.0"):
    root = Path(tmp) / "app"
    root.mkdir(parents=True, exist_ok=True)
    (root / "pubspec.yaml").write_text("name: demo\n")
    locales = locales or {
        "en-US": {"app": "en", "tier": "R"},
        "fr-FR": {"app": "fr", "tier": "R"},
        "ru-RU": {"app": "ru", "tier": "C"},
        "en-GB": {"tier": "P", "parent": "en-US"},
    }
    slides = slides or [{"id": "a", "layout": "hero", "screen": "a"}, {"id": "b", "layout": "hero", "screen": "b"}]
    if promo_locales is None:
        promo_locales = [l for l, d in locales.items() if d["tier"] != "P"]
    devs = {}
    table = {"iphone": ("ASC 6.9", "UDID-PHONE", SIZE, "iphone-6.9"),
             "ipad": ("ASC 13", "UDID-PAD", IPAD, "ipad-13"),
             # a foldable: one simulator, one entry per pose (outer and inner display)
             "duo-outer": ("ASC Duo", "UDID-DUO", DUO_OUTER, "iphone-duo-outer"),
             "duo-inner": ("ASC Duo", "UDID-DUO", DUO_INNER, "iphone-duo-inner")}
    for key in devices:
        sim, udid, size, folder = table[key]
        promo = {"app": {"name": "Demo", "slug": "demo"}, "locales": promo_locales, "fallback_locale": "en-US",
                 "screens_dir": "screens-%s" % key,
                 "screens": {s: {"file": "%s.png" % s, "crop": [0, crop_top, 1, 1]} for s in shots},
                 "copy_dir": "copy", "output": {"devices": ["%dx%d" % size], "format": "png"},
                 "theme": theme or {}, "slides": slides}
        pdir = root / "promo"
        pdir.mkdir(exist_ok=True)
        (pdir / ("%s.json" % key)).write_text(json.dumps(promo))
        devs[key] = {"simulator": sim, "udid": udid, "size": list(size), "folder": folder,
                     "promo": "promo/%s.json" % key}
    cfg = {"version": version, "harness": "integration_test/h.dart", "shots": list(shots), "devices": devs,
           "locales": locales}
    if copy:
        cfg["copy"] = copy
    (root / "store_shots.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
    return root


def run(root, capsys, *args):
    code = fshots.main(["--root", str(root)] + list(args))
    lines = capsys.readouterr().out.splitlines()
    return code, lines


def summary(lines):
    return [l for l in lines if l.startswith("FSHOTS")][-1]


def fill_renders(root, locs=("en-US", "fr-FR", "ru-RU", "en-GB"), folder="iphone-6.9", size=SIZE, version="1.0.0",
                 names=("01-a.png", "02-b.png")):
    for loc in locs:
        for i, n in enumerate(names):
            mkpng(root / "assets/appstore" / version / loc / folder / n, size, seed=i + 7)


def edit_cfg(root, fn):
    p = root / "store_shots.yaml"
    d = yaml.safe_load(p.read_text())
    fn(d)
    p.write_text(yaml.safe_dump(d, sort_keys=False))


@pytest.fixture(autouse=True)
def own_device_slot(tmp_path, monkeypatch):
    """Tests never wait on a real capture, nor look at the machine's emulators."""
    monkeypatch.setenv("FSHOTS_LOCK_DIR", str(tmp_path / "slot"))
    monkeypatch.setattr(fshots, "running_emulators", lambda: [])


# --------------------------------------------------------------------------- config

def test_config_ok(tmp_path, capsys):
    root = make_app(tmp_path)
    code, lines = run(root, capsys, "status")
    assert code == 0, lines
    assert summary(lines).startswith("FSHOTS status ok")


@pytest.mark.parametrize("mutate,needle", [
    (lambda d: d["locales"]["fr-FR"].update(tier="X"), "tier must be one of"),
    (lambda d: d["locales"]["fr-FR"].pop("app"), "needs app"),
    (lambda d: d["locales"]["en-GB"].update(parent="nope"), "parent nope"),
    (lambda d: d["locales"]["en-GB"].update(parent="en-GB"), "must be an R or C"),
    (lambda d: d["devices"]["iphone"].update(promo="promo/missing.json"), "promo not found"),
    (lambda d: d["devices"]["iphone"].pop("size"), "missing size"),
    (lambda d: d.pop("version"), "version is required"),
    (lambda d: d.update(shots=[]), "shots"),
])
def test_config_errors(tmp_path, capsys, mutate, needle):
    root = make_app(tmp_path)
    edit_cfg(root, mutate)
    code, lines = run(root, capsys, "status")
    assert code == 2
    assert any(l.startswith("ERR config") and needle in l for l in lines), lines


def test_config_locale_missing_in_promo(tmp_path, capsys):
    root = make_app(tmp_path, promo_locales=["en-US", "fr-FR"])
    code, lines = run(root, capsys, "status")
    assert code == 2
    assert any("ru-RU is not in" in l for l in lines)


def test_unknown_filter_is_usage_error(tmp_path, capsys):
    root = make_app(tmp_path)
    code, lines = run(root, capsys, "qa", "--devices", "watch")
    assert code == 2


# --------------------------------------------------------------------------- qa

def test_qa_clean(tmp_path, capsys):
    root = make_app(tmp_path)
    fill_renders(root)
    code, lines = run(root, capsys, "qa", "--no-captures")
    assert code == 0, lines
    assert "renders=8 errors=0" in summary(lines)


def test_qa_render_problems(tmp_path, capsys):
    root = make_app(tmp_path)
    fill_renders(root)
    base = root / "assets/appstore/1.0.0"
    mkpng(base / "fr-FR/iphone-6.9/01-a.png", (41, 80))
    mkpng(base / "ru-RU/iphone-6.9/01-a.png", kind="alpha")
    mkpng(base / "en-US/iphone-6.9/02-b.png", kind="flat")
    (base / "en-US/iphone-6.9/03-c.png").write_bytes((base / "en-US/iphone-6.9/01-a.png").read_bytes())
    code, lines = run(root, capsys, "qa", "--no-captures")
    assert code == 1
    text = "\n".join(lines)
    assert "render fr-FR/iphone-6.9/01-a.png size 41x80 expected 40x80" in text
    assert "ru-RU/iphone-6.9/01-a.png has alpha" in text
    assert "en-US/iphone-6.9/02-b.png blank" in text
    assert "en-US/iphone-6.9 count 3 expected 2" in text


def test_qa_missing_locale_folder_with_parent_hint(tmp_path, capsys):
    root = make_app(tmp_path)
    fill_renders(root, locs=("en-US", "fr-FR", "ru-RU"))
    code, lines = run(root, capsys, "qa", "--no-captures")
    assert code == 1
    assert "ERR qa missing en-GB/iphone-6.9 (run copy-parents)" in lines
    shutil.rmtree(root / "assets/appstore/1.0.0/fr-FR")
    _, lines = run(root, capsys, "qa", "--no-captures")
    assert "ERR qa missing fr-FR/iphone-6.9" in lines


def fill_captures(root, codes=("en", "fr"), dev="iphone", size=SIZE, shots=("a", "b"), kind="noise"):
    for c in codes:
        for i, s in enumerate(shots):
            mkpng(root / "build/store_shots/captures" / c / dev / ("%02d_%s.png" % (i + 1, s)), size, kind, seed=i + 3)


def test_qa_captures(tmp_path, capsys):
    root = make_app(tmp_path)
    fill_renders(root)
    fill_captures(root)
    code, lines = run(root, capsys, "qa")
    assert code == 0, lines
    assert "captures=4" in summary(lines)
    cap = root / "build/store_shots/captures"
    (cap / "fr/iphone/02_b.png").unlink()
    mkpng(cap / "en/iphone/01_a.png", (41, 80))
    mkpng(cap / "en/iphone/02_b.png", kind="flat")
    code, lines = run(root, capsys, "qa")
    text = "\n".join(lines)
    assert code == 1
    assert "ERR qa capture missing fr/iphone/b" in text
    assert "capture en/iphone/01_a.png size 41x80" in text
    assert "capture en/iphone/02_b.png blank" in text


def test_qa_capture_alpha_is_fine(tmp_path, capsys):
    # render-view captures are RGBA; only the store renders must be opaque
    root = make_app(tmp_path)
    fill_renders(root)
    fill_captures(root, kind="alpha")
    code, lines = run(root, capsys, "qa")
    assert code == 0, lines


def test_diff_skips_tier_p_copies(tmp_path, capsys):
    root = make_app(tmp_path)
    fill_renders(root)  # en-GB is tier P
    run(root, capsys, "accept")
    data = json.loads((root / "assets/appstore/1.0.0/accepted.json").read_text())
    assert not any(k.startswith("en-GB/") for k in data["files"])
    code, lines = run(root, capsys, "diff")
    assert code == 0 and "new=0" in summary(lines)


def test_qa_statusbar_warning(tmp_path, capsys):
    root = make_app(tmp_path, crop_top=0)
    fill_renders(root)
    fill_captures(root)
    code, lines = run(root, capsys, "qa", "-v")
    assert code == 0
    assert any(l.startswith("WARN qa capture en/iphone/01_a.png statusbar") for l in lines)
    # quiet mode counts but does not print
    _, lines = run(root, capsys, "qa")
    assert not any(l.startswith("WARN") for l in lines)
    assert "warnings=4" in summary(lines)
    # a clean (uniform) top band raises nothing
    fill_captures(root, kind="uniformtop")
    _, lines = run(root, capsys, "qa", "-v")
    assert not any("statusbar" in l for l in lines)


def test_qa_capture_dir_absent_is_warning(tmp_path, capsys):
    root = make_app(tmp_path)
    fill_renders(root)
    code, lines = run(root, capsys, "qa", "-v")
    assert code == 0
    assert any(l.startswith("WARN qa capture dir absent") for l in lines)


# --------------------------------------------------------------------------- accept / diff

def test_accept_and_diff(tmp_path, capsys):
    root = make_app(tmp_path)
    fill_renders(root, locs=("en-US", "fr-FR"))
    base = root / "assets/appstore/1.0.0"
    code, lines = run(root, capsys, "accept")
    assert code == 0 and "count=4" in summary(lines)
    data = json.loads((base / "accepted.json").read_text())
    sig = data["files"]["en-US/iphone-6.9/01-a.png"]
    assert len(sig["dhash"]) == 64 and len(__import__("base64").b64decode(sig["thumb"])) == 2048
    code, lines = run(root, capsys, "diff")
    assert code == 0 and "changed=0 new=0 gone=0 noise=0 same=4" in summary(lines)

    # noise: same picture, one pixel nudged
    p = base / "en-US/iphone-6.9/01-a.png"
    im = Image.open(p).convert("RGB")
    px = im.load()
    r, g, b = px[0, 0]
    px[0, 0] = ((r + 5) % 256, g, b)
    im.save(p)
    # changed: new content
    mkpng(base / "fr-FR/iphone-6.9/01-a.png", seed=99)
    # new + gone
    mkpng(base / "fr-FR/iphone-6.9/03-c.png", seed=5)
    (base / "fr-FR/iphone-6.9/02-b.png").unlink()
    code, lines = run(root, capsys, "diff")
    assert code == 0
    text = "\n".join(lines)
    assert "changed fr-FR/iphone-6.9/01-a.png dh=" in text
    assert "new fr-FR/iphone-6.9/03-c.png" in text
    assert "gone fr-FR/iphone-6.9/02-b.png" in text
    assert "changed=1 new=1 gone=1 noise=1 same=1" in summary(lines)
    dj = json.loads((root / "build/store_shots/diff.json").read_text())
    assert dj["noise"] == ["en-US/iphone-6.9/01-a.png"] and dj["new"] == ["fr-FR/iphone-6.9/03-c.png"]


def test_diff_baseline_fallback_and_missing(tmp_path, capsys):
    root = make_app(tmp_path, version="1.1.0")
    fill_renders(root, locs=("en-US",), version="1.1.0")
    code, lines = run(root, capsys, "diff")
    assert code == 1 and "ERR diff no baseline" in "\n".join(lines)
    old = root / "assets/appstore/1.0.0"
    fill_renders(root, locs=("en-US",), version="1.0.0")
    # same pixels in both versions
    for f in (root / "assets/appstore/1.0.0/en-US/iphone-6.9").glob("*.png"):
        shutil.copy(f, root / "assets/appstore/1.1.0/en-US/iphone-6.9" / f.name)
    edit_cfg(root, lambda d: d.update(version="1.0.0"))
    assert run(root, capsys, "accept", "--locales", "en-US")[0] == 0
    edit_cfg(root, lambda d: d.update(version="1.1.0"))
    code, lines = run(root, capsys, "diff", "--locales", "en-US")
    assert code == 0 and "same=2" in summary(lines)
    assert str(old / "accepted.json") in summary(lines)


# --------------------------------------------------------------------------- sheet

def test_sheet(tmp_path, capsys):
    root = make_app(tmp_path)
    fill_renders(root, locs=("en-US", "fr-FR", "en-GB"))
    run(root, capsys, "accept")
    code, lines = run(root, capsys, "diff")
    code, lines = run(root, capsys, "sheet")
    assert "FSHOTS sheet ok shots=0" in summary(lines)
    assert not (root / "build/store_shots/sheet.jpg").exists()
    base = root / "assets/appstore/1.0.0"
    mkpng(base / "fr-FR/iphone-6.9/01-a.png", seed=77)
    shutil.copy(base / "fr-FR/iphone-6.9/01-a.png", base / "en-GB/iphone-6.9/01-a.png")
    run(root, capsys, "diff")
    code, lines = run(root, capsys, "sheet")
    assert code == 0 and "shots=1 omitted=0" in summary(lines)
    im = Image.open(root / "build/store_shots/sheet.jpg")
    assert im.format == "JPEG" and im.width <= 1600
    code, lines = run(root, capsys, "sheet", "--all")
    assert code == 0 and "shots=all" in summary(lines)


# --------------------------------------------------------------------------- copy-parents

def test_copy_parents(tmp_path, capsys):
    root = make_app(tmp_path, devices=("iphone", "ipad"))
    fill_renders(root, locs=("en-US",))
    fill_renders(root, locs=("en-US",), folder="ipad-13", size=IPAD)
    stale = root / "assets/appstore/1.0.0/en-GB/iphone-6.9/stale.png"
    mkpng(stale)
    code, lines = run(root, capsys, "copy-parents")
    assert code == 0, lines
    gb = root / "assets/appstore/1.0.0/en-GB"
    assert not stale.exists()
    assert len(list((gb / "iphone-6.9").glob("*.png"))) == 2
    assert len(list((gb / "ipad-13").glob("*.png"))) == 2
    assert "files=4" in summary(lines)


def test_copy_parents_missing_parent(tmp_path, capsys):
    root = make_app(tmp_path)
    code, lines = run(root, capsys, "copy-parents")
    assert code == 1
    assert any(l.startswith("ERR copy-parents en-GB: parent folder missing") for l in lines)


# --------------------------------------------------------------------------- kit

def test_kit(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    src = tmp_path / "store_kit.dart"
    src.write_text("// kit v1\n")
    monkeypatch.setattr(fshots, "kit_source", lambda: src)
    assert run(root, capsys, "kit", "--check")[0] == 1
    code, lines = run(root, capsys, "kit")
    assert code == 0 and "action=copied" in summary(lines)
    assert run(root, capsys, "kit", "--check")[0] == 0
    src.write_text("// kit v2\n")
    code, lines = run(root, capsys, "kit", "--check")
    assert code == 1 and "action=drift" in summary(lines)


# --------------------------------------------------------------------------- copy-check

@pytest.fixture
def fonts(tmp_path, monkeypatch):
    d = tmp_path / "fonts"
    ascii_chars = "abcdefghijklmnopqrstuvwxyz" "ABCDEFGHIJKLMNOPRSTUVXYZ0123456789.,!"  # no Q, no W
    make_font(d / "synth_a.ttf", "SynthA", ascii_chars + "日本語のテスト")
    make_font(d / "synth_b.ttf", "SynthB", "Q")
    monkeypatch.setenv("FSHOTS_FONT_DIRS", str(d))
    monkeypatch.setenv("FSHOTS_FONT_CACHE", str(tmp_path / "fontcache.json"))
    return d


THEME = {"fonts": {"headline": {"family": "SynthA", "fallback": []}, "body": {"family": "SynthA", "fallback": []}}}


def write_copy(root, loc, data):
    d = root / "promo" / "copy"
    d.mkdir(parents=True, exist_ok=True)
    (d / ("%s.json" % loc)).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


EN = {"a": {"headline": "Hello world", "kicker": "Premium"}, "b": {"headline": "Two lines", "sub": "A sub line"}}
FR_OK = {"a": {"headline": "Hello monde", "kicker": "Premium"}, "b": {"headline": "Deux lignes", "sub": "Une sub"}}


def cc_app(tmp_path, fr, extra=None, copy=None, slides=None, locales=None):
    locales = locales or {"en-US": {"app": "en", "tier": "R"}, "fr-FR": {"app": "fr", "tier": "R"}}
    root = make_app(tmp_path, locales=locales, theme=THEME, slides=slides,
                    copy=copy or {"sources": ["en-US"]})
    write_copy(root, "en-US", EN)
    write_copy(root, "fr-FR", fr)
    for loc, data in (extra or {}).items():
        write_copy(root, loc, data)
    return root


def test_copy_check_ok(tmp_path, capsys, fonts):
    root = cc_app(tmp_path, FR_OK)
    code, lines = run(root, capsys, "copy-check")
    assert code == 0, lines
    assert "errors=0 warnings=0" in summary(lines)


def test_copy_check_structure(tmp_path, capsys, fonts):
    fr = {"a": {"headline": "Hello *monde", "kicker": ""}, "c": {"headline": "x"}}
    root = cc_app(tmp_path, fr)
    code, lines = run(root, capsys, "copy-check")
    text = "\n".join(lines)
    assert code == 1
    assert "fr-FR b: slide missing" in text
    assert "fr-FR a.kicker: empty" in text
    assert "fr-FR a.headline: unbalanced *" in text
    fr = {"a": {"headline": "Hello"}, "b": {"headline": "Deux", "sub": "Une", "bogus": "x"}}
    write_copy(root, "fr-FR", fr)
    code, lines = run(root, capsys, "copy-check", "-v")
    text = "\n".join(lines)
    assert "fr-FR a.kicker: field missing" in text
    assert "WARN copy-check fr-FR b.bogus unknown field" in text


def test_copy_check_newlines(tmp_path, capsys, fonts):
    fr = {"a": {"headline": "Hello\\nmonde\\nde\\nla", "kicker": "Premium"},
          "b": {"headline": "\\nDeux", "sub": "Une \\nsub"}}
    root = cc_app(tmp_path, fr, copy={"sources": ["en-US"]})
    code, lines = run(root, capsys, "copy-check")
    text = "\n".join(lines)
    assert "fr-FR a.headline: 4 lines, max 3" in text
    assert "fr-FR b.headline: line break at start/end" in text
    assert "fr-FR b.sub: space next to line break" in text


def test_copy_check_cjk_needs_explicit_break(tmp_path, capsys, fonts):
    locales = {"en-US": {"app": "en", "tier": "R"}, "ja-JP": {"app": "ja", "tier": "R"}}
    ja = {"a": {"headline": "日本語のテスト日本語のテスト", "kicker": "Premium"},
          "b": {"headline": "日本語", "sub": "テスト"}}
    root = cc_app(tmp_path, FR_OK, extra={"ja-JP": ja}, locales=locales)
    code, lines = run(root, capsys, "copy-check")
    assert code == 1
    assert any("ja-JP a.headline" in l and "explicit" in l for l in lines)
    ja["a"]["headline"] = "日本語のテスト\\n日本語のテスト"
    write_copy(root, "ja-JP", ja)
    code, lines = run(root, capsys, "copy-check")
    assert code == 0, lines
    # punctuation is a break point too: each run fits one line
    ja["a"]["headline"] = "日本語のテスト!日本語のテスト"
    write_copy(root, "ja-JP", ja)
    code, lines = run(root, capsys, "copy-check")
    assert code == 0, lines


def test_copy_check_budget(tmp_path, capsys, fonts):
    fr = dict(FR_OK, a={"headline": "Hello monde de la terre", "kicker": "Premium"})
    root = cc_app(tmp_path, fr, copy={"sources": ["en-US"], "budget": {"headline": 1.4}})
    code, lines = run(root, capsys, "copy-check")
    assert code == 1
    assert "ERR copy-check fr-FR a.headline: over budget w=23 max=15.4" in lines
    # absolute per-layout budget wins over the ratio
    edit_cfg(root, lambda d: d["copy"].update(budget_by_layout={"hero": {"headline": 30}}))
    code, lines = run(root, capsys, "copy-check")
    assert code == 0, lines


def test_copy_check_glossary(tmp_path, capsys, fonts):
    fr = dict(FR_OK, a={"headline": "Bonjour monde", "kicker": "Premium"})
    root = cc_app(tmp_path, fr)
    (root / "l10n").mkdir()
    (root / "l10n/glossary.yaml").write_text("version: 1\ndo_not_translate:\n  - Hello\n  - Premium\n")
    code, lines = run(root, capsys, "copy-check")
    assert code == 1
    assert "ERR copy-check fr-FR a.headline: glossary term 'Hello' missing" in lines
    assert not any("Premium" in l for l in lines)


def test_copy_check_tofu_and_fallback_font(tmp_path, capsys, fonts):
    # Q is only in SynthB (installed, not in the stack) -> warning; W is nowhere -> tofu
    fr = dict(FR_OK, a={"headline": "Hello Q monde", "kicker": "Premium"},
              b={"headline": "Hello W", "sub": "Une sub"})
    root = cc_app(tmp_path, fr)
    code, lines = run(root, capsys, "copy-check", "-v")
    assert code == 1
    assert "ERR copy-check fr-FR b.headline tofu U+0057" in lines
    assert "WARN copy-check fr-FR a.headline fallback-font U+0051" in lines
    assert "warnings=1" in summary(lines)


def test_copy_check_panorama_needs_list(tmp_path, capsys, fonts):
    slides = [{"id": "a", "layout": "panorama", "screen": "a"}, {"id": "b", "layout": "hero", "screen": "b"}]
    root = cc_app(tmp_path, FR_OK, slides=slides)
    write_copy(root, "en-US", dict(EN, a=[{"headline": "One"}, {"headline": "Two"}]))
    code, lines = run(root, capsys, "copy-check")
    assert any("fr-FR a: panorama needs a list" in l for l in lines)
    write_copy(root, "fr-FR", dict(FR_OK, a=[{"headline": "Un"}, {"headline": "Deux"}]))
    code, lines = run(root, capsys, "copy-check")
    assert code == 0, lines


def test_width_of():
    assert fshots.width_of("a*b*\\nc") == 3
    assert fshots.width_of("日本") == 4


# --------------------------------------------------------------------------- capture protocol + flow

CANNED = """\
flutter: some noise
00:03 +0: loading
STORE locale en
STORE step launch
STORE shot 01_hero 1320x2868
STORE retry 02_strip 1/3: timeout
STORE shot 02_strip 1320x2868
STORE locale-done en 31s
[queue] waiting
STORE locale fr
STORE shot 01_hero 1320x2868
STORE fail 02_strip: tap target not found
"""


def test_log_splitter(tmp_path):
    sp = fshots.LogSplitter(tmp_path / "logs")
    for line in CANNED.splitlines(keepends=True):
        sp.feed(line)
    sp.close()
    assert sp.done == {"en": "31s"}
    assert sp.shots == {"en": ["01_hero", "02_strip"], "fr": ["01_hero"]}
    assert sp.retries == 1
    assert sp.issues["fr"] == "fail 02_strip: tap target not found"
    assert sp.issues["en"].startswith("retry 02_strip")
    en = (tmp_path / "logs/en.log").read_text()
    fr = (tmp_path / "logs/fr.log").read_text()
    assert "STORE locale-done en 31s" in en and "STORE locale fr" not in en
    assert "[queue] waiting" not in en and "[queue] waiting" not in fr
    assert "STORE fail 02_strip" in fr and "flutter: some noise" not in fr
    assert "flutter: some noise" in (tmp_path / "logs/_run.log").read_text()


def test_parse_protocol():
    assert fshots.parse_protocol("flutter: STORE locale-done zh 12s") == ("locale-done", "zh 12s")
    assert fshots.parse_protocol("STORESHOT") is None
    assert fshots.parse_protocol("nothing") is None


class FakeSim:
    def __init__(self, booted=()):
        self.booted = list(booted)
        self.calls = []

    def install(self, monkeypatch):
        monkeypatch.setattr(fshots, "booted_sims", lambda: list(self.booted))
        monkeypatch.setattr(fshots, "available_sims", lambda: None)  # every configured udid is fine
        monkeypatch.setattr(fshots, "sim_boot", self.boot)
        monkeypatch.setattr(fshots, "sim_shutdown", self.shutdown)
        monkeypatch.setattr(fshots, "sim_pose", lambda u, size: None)

    def boot(self, udid):
        self.calls.append(("boot", udid))
        self.booted.append((udid, udid))

    def shutdown(self, udid):
        self.calls.append(("down", udid))
        self.booted = [b for b in self.booted if b[0] != udid]


DEVICE_SIZES = {"iphone": SIZE, "ipad": IPAD, "duo-outer": DUO_OUTER, "duo-inner": DUO_INNER}


def fake_flutter(root, fail_once=None, attempts=None, sizes=None):
    """run_process stand-in: writes captures and protocol lines for the requested locales.

    Captures take the configured size of the device, or `sizes[device]` (a wrong pose)."""
    state = {"n": 0}
    sizes = dict(DEVICE_SIZES, **(sizes or {}))

    def fake(cmd, cwd, on_line, idle_seconds):
        state["n"] += 1
        defs = dict(c[len("--dart-define="):].split("=", 1) for c in cmd if c.startswith("--dart-define="))
        out = Path(defs["OUT"])
        shots = [s for s in defs["SHOTS"].split(",") if s] or ["a", "b"]
        if attempts is not None:
            attempts.append(defs["LOCALES"])
        for code in defs["LOCALES"].split(","):
            on_line("STORE locale %s\n" % code)
            if fail_once == code and state["n"] == 1:
                on_line("STORE fail a: boom\n")
                continue
            size = sizes[defs["DEVICE"]]
            for i, s in enumerate(shots):
                mkpng(out / code / defs["DEVICE"] / ("%02d_%s.png" % (i + 1, s)), size, seed=i)
                on_line("STORE shot %02d_%s %dx%d\n" % (i + 1, s, size[0], size[1]))
            on_line("STORE locale-done %s 3s\n" % code)
        return 0, None

    return fake


def test_capture_flow_retry_and_markers(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path, devices=("iphone", "ipad"))
    sim = FakeSim()
    sim.install(monkeypatch)
    attempts = []
    monkeypatch.setattr(fshots, "run_process", fake_flutter(root, fail_once="fr", attempts=attempts))
    code, lines = run(root, capsys, "capture")
    assert code == 0, lines
    s = summary(lines)
    assert "locales=4/4" in s and "retries=1" in s and "shots=8" in s
    assert attempts[0] == "en,fr" and attempts[1] == "fr"
    assert ("down", "UDID-PHONE") in sim.calls and sim.calls[-1] == ("down", "UDID-PAD")
    assert (root / "build/store_shots/captures/en/iphone/.done").is_file()
    # second run: everything is done, no flutter launch
    attempts.clear()
    code, lines = run(root, capsys, "capture")
    assert code == 0 and attempts == []
    code, lines = run(root, capsys, "capture", "--fresh", "--devices", "iphone")
    assert attempts == ["en,fr"]


def test_capture_failure_reports_log(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    FakeSim().install(monkeypatch)

    def always_fail(cmd, cwd, on_line, idle_seconds):
        on_line("STORE locale en\n")
        on_line("STORE fail a: boom\n")
        return 1, None

    monkeypatch.setattr(fshots, "run_process", always_fail)
    code, lines = run(root, capsys, "capture", "--locales", "en-US")
    assert code == 1
    assert any(l.startswith("ERR capture iphone/en: fail a: boom log=") and l.endswith("en.log") for l in lines)
    assert "locales=0/1" in summary(lines)


def test_capture_busy_and_shutdown_others(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    sim = FakeSim(booted=[("OTHER", "iPhone 17")])
    sim.install(monkeypatch)
    monkeypatch.setattr(fshots, "run_process", fake_flutter(root))
    code, lines = run(root, capsys, "capture")
    assert code == 3 and any(l.startswith("ERR capture busy: iPhone 17 booted") for l in lines)
    code, lines = run(root, capsys, "capture", "--shutdown-others")
    assert code == 0 and ("down", "OTHER") in sim.calls


def test_capture_booted_asc_sim_is_someone_elses(tmp_path, capsys, monkeypatch):
    # fshots always shuts its own simulators down, so a booted config simulator
    # belongs to another session: never use it or shut it down
    root = make_app(tmp_path)
    sim = FakeSim(booted=[("UDID-PHONE", "ASC 6.9")])
    sim.install(monkeypatch)
    monkeypatch.setattr(fshots, "run_process", fake_flutter(root))
    code, lines = run(root, capsys, "capture")
    assert code == 3 and any("busy: ASC 6.9" in l for l in lines)
    assert sim.calls == []


@pytest.mark.parametrize("sims, used", [
    ([("UDID-PHONE", "ASC 6.9"), ("X", "ASC 6.9")], "UDID-PHONE"),  # the configured one can boot
    ([("NEW", "ASC 6.9"), ("X", "Other")], "NEW"),  # its runtime is gone, recreated by name
    ([("X", "Other")], None), ([("A", "ASC 6.9"), ("B", "ASC 6.9")], None)])
def test_capture_replaces_a_dead_simulator_by_name(tmp_path, capsys, monkeypatch, sims, used):
    root = make_app(tmp_path)
    sim = FakeSim()
    sim.install(monkeypatch)
    monkeypatch.setattr(fshots, "available_sims", lambda: sims)
    cmds, fake = [], fake_flutter(root)
    monkeypatch.setattr(fshots, "run_process", lambda cmd, *a, **k: cmds.append(cmd) or fake(cmd, *a, **k))
    code, lines = run(root, capsys, "capture")
    if used:
        assert code == 0 and ("boot", used) in sim.calls and all(used in c for c in cmds)
    else:
        assert code == 1 and sim.calls == [] and cmds == []
        assert any("simctl create" in l or "set its udid" in l for l in lines)


def test_sim_boot_reports_a_refusal(monkeypatch):
    codes = {"boot": 0, "bootstatus": 2}
    monkeypatch.setattr(fshots.subprocess, "run",
                        lambda cmd, **kw: fshots.subprocess.CompletedProcess(cmd, codes[cmd[2]], "", ""))
    assert fshots.sim_boot("U") is False
    codes.update(boot=149, bootstatus=0)  # already booted
    assert fshots.sim_boot("U") is True


def test_capture_all_done_touches_no_simulator(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    sim = FakeSim()
    sim.install(monkeypatch)
    monkeypatch.setattr(fshots, "run_process", fake_flutter(root))
    assert run(root, capsys, "capture")[0] == 0
    assert sim.calls == [("boot", "UDID-PHONE"), ("down", "UDID-PHONE")]
    # a captions-only refresh while another session holds a simulator
    sim.booted = [("UDID-PHONE", "ASC 6.9")]
    sim.calls.clear()
    code, lines = run(root, capsys, "capture")
    assert code == 0 and "cached=yes" in summary(lines) and sim.calls == []
    # a --shots run recaptures even when markers say done
    sim.booted = []
    attempts = []
    monkeypatch.setattr(fshots, "run_process", fake_flutter(root, attempts=attempts))
    code, lines = run(root, capsys, "capture", "--shots", "a")
    assert code == 0 and attempts == ["en,fr"]


def test_capture_shuts_down_on_exception(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    sim = FakeSim()
    sim.install(monkeypatch)

    def boom(*a, **k):
        raise RuntimeError("kaput")

    monkeypatch.setattr(fshots, "run_process", boom)
    with pytest.raises(RuntimeError):
        run(root, capsys, "capture")
    assert sim.calls[-1] == ("down", "UDID-PHONE")


def test_capture_missing_shot_after_done(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    FakeSim().install(monkeypatch)

    def partial(cmd, cwd, on_line, idle_seconds):
        defs = dict(c[len("--dart-define="):].split("=", 1) for c in cmd if c.startswith("--dart-define="))
        on_line("STORE locale en\n")
        mkpng(Path(defs["OUT"]) / "en/iphone/01_a.png")
        on_line("STORE locale-done en 1s\n")
        return 0, None

    monkeypatch.setattr(fshots, "run_process", partial)
    code, lines = run(root, capsys, "capture", "--locales", "en-US", "--retries", "0")
    assert code == 1 and any("missing shots: b" in l for l in lines)
    assert not (root / "build/store_shots/captures/en/iphone/.done").exists()


def test_capture_wrong_size_is_not_done(tmp_path, capsys, monkeypatch):
    # a foldable simulator left in the other pose captures a full set at the
    # other display's size: report it, write no marker, do not retry
    root = make_app(tmp_path, devices=("duo-outer", "duo-inner"))
    sim = FakeSim()
    sim.install(monkeypatch)
    attempts = []
    monkeypatch.setattr(fshots, "run_process",
                        fake_flutter(root, attempts=attempts, sizes={"duo-inner": DUO_OUTER}))
    code, lines = run(root, capsys, "capture")
    assert code == 1, lines
    assert any(l.startswith("ERR capture duo-inner/en: 01_a.png is %dx%d, expected %dx%d" % (DUO_OUTER + DUO_INNER))
               for l in lines), lines
    assert "locales=2/4" in summary(lines)
    assert attempts == ["en,fr", "en,fr"]  # one run per device, no retry of the wrong pose
    assert sim.calls == [("boot", "UDID-DUO"), ("down", "UDID-DUO")]  # one boot for both displays
    assert (root / "build/store_shots/captures/en/duo-outer/.done").is_file()
    assert not (root / "build/store_shots/captures/en/duo-inner/.done").exists()


# --------------------------------------------------------------------------- render staging / install

def test_stage_and_install_naming(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    fill_captures(root, codes=("en", "fr"))
    cfg = fshots.Cfg(root, root / "store_shots.yaml")
    dev = cfg.devices["iphone"]
    out = fshots.Out("render")
    stale = dev.promo.screens_dir / "en-US/old.png"
    mkpng(stale)
    staged = fshots.stage_screens(cfg, dev, ["en-US", "fr-FR"], cfg.capture_dir, out)
    assert staged == ["en-US", "fr-FR"] and not stale.exists()
    assert sorted(p.name for p in (dev.promo.screens_dir / "fr-FR").glob("*.png")) == ["a.png", "b.png"]
    run_dir = tmp_path / "run"
    for loc in ("en-US", "fr-FR", "ru-RU"):
        mkpng(run_dir / loc / "phone" / "01_a.png")
        mkpng(run_dir / loc / "phone" / "02_b.png")
    n = fshots.install_renders(cfg, dev, run_dir, ["en-US", "fr-FR", "ru-RU"], out)
    assert n == 6
    assert (root / "assets/appstore/1.0.0/ru-RU/iphone-6.9/02-b.png").is_file()
    assert out.errors == 0


def test_render_command_with_fake_generator(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    fill_captures(root, codes=("en", "fr"))
    calls = []

    def fake_gen(engine, promo_path, locales, out_dir, log_path, params=None, cache_dir=None):
        calls.append(list(locales))
        run_dir = Path(out_dir) / "app_store_promo_generator/demo/20260101_000000"
        for loc in locales:
            mkpng(run_dir / loc / "phone" / "01_a.png")
            mkpng(run_dir / loc / "phone" / "02_b.png")
        (run_dir / "qa_report.md").write_text("# qa")
        (run_dir / "qa_report.json").write_text(json.dumps({"issues": [
            {"level": "error", "locale": "en-US", "slide": "a", "message": "aspect ratio above 2:1 (2.1)"},
            {"level": "warning", "locale": "ru-RU", "slide": "a", "message": "screen not localised"},
            {"level": "warning", "locale": "ru-RU", "slide": "b", "message": "screen not localised"}]}))
        return run_dir

    monkeypatch.setattr(fshots, "run_generator", fake_gen)
    code, lines = run(root, capsys, "render")
    assert code == 0, lines
    assert calls == [["en-US", "fr-FR", "ru-RU"]]
    s = summary(lines)
    assert "images=6" in s and "warnings=2" in s and "qa_report.md" in s
    assert (root / "assets/appstore/1.0.0/fr-FR/iphone-6.9/01-a.png").is_file()
    assert (root / "promo/screens-iphone/en-US/a.png").is_file()

    # a real QA error is reported and fails the run
    def bad_gen(engine, promo_path, locales, out_dir, log_path, params=None, cache_dir=None):
        run_dir = fake_gen(engine, promo_path, locales, out_dir, log_path)
        (run_dir / "qa_report.json").write_text(json.dumps({"issues": [
            {"level": "error", "locale": "de-DE", "slide": "b", "message": "text overflow"}]}))
        return run_dir

    monkeypatch.setattr(fshots, "run_generator", bad_gen)
    code, lines = run(root, capsys, "render", "--locales", "fr-FR")
    assert code == 1 and "ERR render iphone de-DE b text overflow" in lines


def render_fake(monkeypatch, errors=(), seen=None):
    def gen(engine, promo_path, locales, out_dir, log_path, params=None, cache_dir=None):
        if seen is not None:
            seen.append((params, cache_dir))
        run_dir = Path(out_dir) / "demo/20260101_000000"
        for loc in locales:
            mkpng(run_dir / loc / "phone" / "01_a.png")
            mkpng(run_dir / loc / "phone" / "02_b.png")
        (run_dir / "qa_report.json").write_text(json.dumps({"issues": [
            {"level": "error", "locale": loc, "slide": "a", "message": "text overflow"} for loc in errors]}))
        return run_dir

    monkeypatch.setattr(fshots, "run_generator", gen)


def test_render_installs_the_locales_without_errors(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    fill_captures(root, codes=("en", "fr"))
    render_fake(monkeypatch, errors=("fr-FR",))
    code, lines = run(root, capsys, "render")
    base = root / "assets/appstore/1.0.0"
    assert code == 1 and "not_installed=fr-FR" in summary(lines) and "images=4" in summary(lines)
    assert (base / "en-US/iphone-6.9/01-a.png").is_file() and not (base / "fr-FR").exists()
    render_fake(monkeypatch, errors=("*",))  # names no locale: nothing is installed
    code, lines = run(root, capsys, "render")
    assert code == 1 and "images=0" in summary(lines)


def test_render_slides_is_a_preview_and_passes_parameters(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    fill_captures(root, codes=("en", "fr"))
    seen = []
    render_fake(monkeypatch, seen=seen)
    code, lines = run(root, capsys, "render", "--slides", "a", "--workers", "2")
    assert code == 0 and "preview=not-installed" in summary(lines), lines
    assert not (root / "assets/appstore/1.0.0").exists()
    params, cache_dir = seen[0]
    assert params == {"assets": "screenshots", "slides": "a", "workers": 2}
    assert cache_dir == fshots.Cfg(root, root / "store_shots.yaml").work_dir / "cache"
    code, lines = run(root, capsys, "render", "--assets", "feature")
    assert code == 1 and any("unknown --assets feature" in x for x in lines)
    code, lines = run(root, capsys, "render", "--assets", "creative")
    assert code == 1 and any("creative_assets" in x for x in lines)


def test_qa_issues_ignores_aspect_ratio(tmp_path):
    (tmp_path / "qa_report.json").write_text(json.dumps({"issues": [
        {"level": "error", "locale": "x", "slide": "a", "message": "aspect ratio above 2:1"},
        {"level": "error", "locale": "x", "slide": "b", "message": "tofu"}]}))
    errors, warns = fshots.qa_issues(tmp_path)
    assert errors == [("x", "b", "tofu")] and warns == 0


def test_generator_cmd_engines(monkeypatch, tmp_path):
    monkeypatch.setenv("FSHOTS_GENERATOR", str(tmp_path / "gen.py"))
    cmd, env = fshots.generator_cmd("s4m", "p.json", ["en-US", "fr-FR"], "/o")
    assert cmd[:3] == ["s4m", "run", "gen.py"] and "locales=en-US,fr-FR" in cmd and env == {}
    cmd, env = fshots.generator_cmd("uv", "p.json", ["en-US"], "/o")
    assert cmd[0] == "uv" and "--locales" in cmd and env == {"SCRIPT4ME_OUTPUT_DIR": "/o"}
    params = {"assets": "creative", "slides": "", "workers": 4}
    cmd, _ = fshots.generator_cmd("s4m", "p.json", ["en-US"], "/o", params)
    assert "assets=creative" in cmd and "workers=4" in cmd and "slides=" not in cmd
    cmd, _ = fshots.generator_cmd("uv", "p.json", ["en-US"], "/o", params)
    assert cmd[cmd.index("--assets") + 1] == "creative" and "--slides" not in cmd


def test_status(tmp_path, capsys):
    root = make_app(tmp_path)
    fill_renders(root, locs=("en-US",))
    code, lines = run(root, capsys, "status")
    assert code == 0
    assert "status iphone captured=0/2 R=1/2 C=0/1 P=0/1 baseline=none" in lines


def test_capture_desktop_target_never_touches_simulators(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    cfg_path = root / "store_shots.yaml"
    cfg = yaml.safe_load(cfg_path.read_text())
    dev = cfg["devices"]["iphone"]
    dev.pop("udid")
    dev.pop("simulator")
    dev["target"] = "macos"
    cfg_path.write_text(yaml.safe_dump(cfg))
    # another session's simulator stays untouched: a desktop run is not busy
    sim = FakeSim(booted=[("UDID-PHONE", "ASC 6.9")])
    sim.install(monkeypatch)
    cmds = []
    inner = fake_flutter(root)

    def spy(cmd, cwd, on_line, idle_seconds):
        cmds.append(cmd)
        return inner(cmd, cwd, on_line, idle_seconds)

    monkeypatch.setattr(fshots, "run_process", spy)
    code, lines = run(root, capsys, "capture")
    assert code == 0 and sim.calls == []
    assert cmds and cmds[0][cmds[0].index("-d") + 1] == "macos"


def test_sim_boot_times_out_and_restarts_once(monkeypatch):
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd[2])
        if cmd[2] == "bootstatus":
            raise fshots.subprocess.TimeoutExpired(cmd, kw["timeout"])

    monkeypatch.setattr(fshots.subprocess, "run", fake_run)
    assert fshots.sim_boot("U") is False
    assert calls == ["boot", "bootstatus", "shutdown", "boot", "bootstatus"]


def test_capture_boot_failure_reports_and_shuts_down(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    sim = FakeSim()
    sim.install(monkeypatch)
    monkeypatch.setattr(fshots, "sim_boot", lambda u: False)
    code, lines = run(root, capsys, "capture")
    assert code == 1 and any("did not boot" in l for l in lines)
    assert sim.calls == [("down", "UDID-PHONE")]


class FakeDuo:
    """A foldable behind `sim_screens` and `hub_press`: folds and rotates like Device Hub."""
    TURN = ["landscapeRight", "portraitUpsideDown", "landscapeLeft", "portrait"]

    def __init__(self, monkeypatch, works=True):
        self.open, self.turn, self.works, self.pressed = False, 0, works, []
        self.glitch = 2  # right after a boot, the other display reads as active
        monkeypatch.setattr(fshots, "sim_screens", self.screens)
        monkeypatch.setattr(fshots, "hub_press", self.press)
        self.now = 0.0
        monkeypatch.setattr(fshots.time, "time", lambda: self.now)
        monkeypatch.setattr(fshots.time, "sleep", self.sleep)

    def sleep(self, seconds):
        self.now += seconds

    def screens(self, udid):
        inner = self.open != (self.glitch > 0)
        self.glitch -= 1
        return ([(DUO_OUTER, True, not inner), (DUO_INNER, False, inner)],
                self.TURN[self.turn] if inner else "portrait")

    def press(self, udid, button):
        self.pressed.append(button)
        if not self.works:
            return "osascript is not allowed assistive access"
        if button == "Rotate Right":
            self.turn = (self.turn + 1) % 4
        else:
            self.open = button == "Open"
        return "ok"


def test_sim_pose_unfolds_and_rotates(monkeypatch):
    duo = FakeDuo(monkeypatch)
    assert fshots.sim_pose("U", DUO_OUTER) is None and duo.pressed == []  # a boot starts folded
    assert fshots.sim_pose("U", DUO_INNER) is None
    assert duo.pressed == ["Open"] + ["Rotate Right"] * 3  # unfolds to landscape
    duo.pressed.clear()
    assert fshots.sim_pose("U", DUO_INNER[::-1]) is None and duo.pressed == ["Rotate Right"]
    duo.pressed.clear()
    assert fshots.sim_pose("U", DUO_OUTER) is None and duo.pressed == ["Closed"]


def test_sim_pose_reports_what_blocks_it(monkeypatch):
    duo = FakeDuo(monkeypatch, works=False)
    assert "not allowed assistive access" in fshots.sim_pose("U", DUO_INNER)
    assert "Accessibility" in fshots.sim_pose("U", DUO_INNER)
    duo.pressed.clear()
    assert fshots.sim_pose("U", SIZE) == "no display of 40x80 (it has 40x58, 56x80)"
    assert "landscape is not supported" in fshots.sim_pose("U", DUO_OUTER[::-1])
    assert duo.pressed == []


def test_sim_pose_leaves_other_simulators_alone(monkeypatch):
    monkeypatch.setattr(fshots, "hub_press", lambda *a: pytest.fail("pressed"))
    for state in (None, ([(SIZE, True, True)], "portrait")):  # no devicectl answer, one display
        monkeypatch.setattr(fshots, "sim_screens", lambda u: state)
        assert fshots.sim_pose("U", IPAD) is None


def test_sim_screens_reads_devicectl(monkeypatch):
    def display(size, kind, **kw):
        return dict({"nativeSize": list(size), "type": {kind: {}}}, **kw)

    def answer(stdout):
        monkeypatch.setattr(fshots.subprocess, "run", lambda cmd, **kw: fshots.subprocess.CompletedProcess(cmd, 0, stdout, ""))
        return fshots.sim_screens("U")

    info = {"displays": [display(DUO_OUTER, "integrated", primary=True, active=False),
                         display(DUO_INNER, "integrated", primary=False, active=True),
                         display((720, 480), "external", active=False)],
            "orientation": {"currentDeviceOrientation": "landscapeRight"}}
    assert answer(json.dumps({"result": info})) == (
        [(DUO_OUTER, True, False), (DUO_INNER, False, True)], "landscapeRight")
    assert answer("") is None and answer('{"result": {}}') is None


def test_capture_boots_a_foldable_once(tmp_path, capsys, monkeypatch):
    up, down = ("boot", "UDID-DUO"), ("down", "UDID-DUO")
    for order, calls in ((("iphone", "duo-outer", "duo-inner"),
                          [("boot", "UDID-PHONE"), ("down", "UDID-PHONE"), up, down]),
                         # folding back needs a boot to be in portrait for sure
                         (("duo-inner", "duo-outer"), [up, down, up, down])):
        root = make_app(tmp_path / order[0], devices=order)
        sim = FakeSim()
        sim.install(monkeypatch)
        monkeypatch.setattr(fshots, "run_process", fake_flutter(root))
        code, lines = run(root, capsys, "capture")
        assert code == 0 and sim.calls == calls, lines
    # the second display is already captured: the simulator is still shut down
    root = make_app(tmp_path / "resume", devices=("duo-outer", "duo-inner"))
    monkeypatch.setattr(fshots, "run_process", fake_flutter(root))
    assert run(root, capsys, "capture", "--devices", "duo-inner")[0] == 0
    sim = FakeSim()
    sim.install(monkeypatch)
    assert run(root, capsys, "capture")[0] == 0
    assert sim.calls == [up, down]


def test_capture_reboots_a_foldable_shut_down_between_displays(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path, devices=("duo-outer", "duo-inner"))
    sim = FakeSim()
    sim.install(monkeypatch)
    inner = fake_flutter(root)

    def shut_down_by_someone_else(*args):
        res = inner(*args)
        sim.booted = []
        return res

    monkeypatch.setattr(fshots, "run_process", shut_down_by_someone_else)
    assert run(root, capsys, "capture")[0] == 0
    assert sim.calls == [("boot", "UDID-DUO"), ("boot", "UDID-DUO"), ("down", "UDID-DUO")]


def test_capture_pose_failure_runs_nothing(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path, devices=("duo-inner",))
    sim = FakeSim()
    sim.install(monkeypatch)
    asked = []
    monkeypatch.setattr(fshots, "sim_pose", lambda u, size: asked.append((u, size)) or "pose not set: x")
    monkeypatch.setattr(fshots, "run_process", lambda *a: pytest.fail("captured in the wrong pose"))
    code, lines = run(root, capsys, "capture")
    assert code == 1 and any(l == "ERR capture duo-inner: pose not set: x" for l in lines), lines
    assert asked == [("UDID-DUO", DUO_INNER)]
    assert sim.calls == [("boot", "UDID-DUO"), ("down", "UDID-DUO")]


def test_copy_check_split_font_and_installed_namesake(tmp_path, capsys, fonts):
    # the theme's file lacks Q; an installed font with the same family name has it.
    # The file is what renders: Q comes from the fallback, in the middle of a word.
    make_font(tmp_path / "fonts" / "synth_a_full.ttf", "SynthA", "Q")
    root = cc_app(tmp_path, dict(FR_OK, a={"headline": "HeQo monde", "kicker": "Premium"}))
    promo = root / "promo" / "iphone.json"
    data = json.loads(promo.read_text())
    shutil.copy(tmp_path / "fonts" / "synth_a.ttf", root / "promo" / "file.ttf")
    head = {"family": "SynthA", "files": ["file.ttf"], "fallback": ["SynthB"]}
    data["theme"] = {"fonts": {"headline": head, "body": THEME["fonts"]["body"]}}
    promo.write_text(json.dumps(data))
    code, lines = run(root, capsys, "copy-check", "-v")
    assert "WARN copy-check fr-FR a.headline split-font U+0051" in lines, lines


def test_copy_check_numbers_must_survive_translation(tmp_path, capsys, fonts):
    en = {"a": {"headline": "Over 1,000 films", "kicker": "Premium"}, "b": {"headline": "24 modes", "sub": "A sub line"}}
    fr = {"a": {"headline": "Plus de 1 000 films", "kicker": "Premium"}, "b": {"headline": "Modes", "sub": "Une sub"}}
    root = cc_app(tmp_path, fr)
    write_copy(root, "en-US", en)
    code, lines = run(root, capsys, "copy-check")
    assert code == 1
    assert any("fr-FR b: en-US's number(s) 24 missing" in l for l in lines), lines
    assert not any("fr-FR a:" in l and "missing" in l for l in lines)   # 1,000 == 1 000
    fr["b"]["sub"] = "24 modes"                               # a number may move to another field
    write_copy(root, "fr-FR", fr)
    code, lines = run(root, capsys, "copy-check")
    assert code == 0, lines
    fr["b"]["headline"] = "3 modes"                           # digits for a spelled-out source word are fine
    write_copy(root, "fr-FR", fr)
    code, lines = run(root, capsys, "copy-check")
    assert code == 0, lines


def test_copy_check_policy_wording_per_language(tmp_path, capsys, fonts):
    fr = dict(FR_OK, b={"headline": "Le *meilleur* quiz", "sub": "Gratuit"})
    root = cc_app(tmp_path, fr)
    code, lines = run(root, capsys, "copy-check", "-v")
    assert code == 0, lines                                   # warnings only: a human judges
    text = "\n".join(lines)
    assert "WARN copy-check fr-FR b.headline: policy wording 'meilleur'" in text
    assert "WARN copy-check fr-FR b.sub: policy wording 'Gratuit'" in text
    edit_cfg(root, lambda d: d["copy"].update(banned_terms={"fr": ["deux"]}))
    write_copy(root, "fr-FR", FR_OK)
    code, lines = run(root, capsys, "copy-check", "-v")
    assert any("policy wording 'Deux'" in l for l in lines), lines


def test_banned_patterns_word_bounds():
    en = fshots.banned_patterns("en")
    assert not any(p.search("Freedom to explore") for p in en)
    assert any(p.search("The best quiz") for p in en)
    assert any(p.search("無料で遊べる") for p in fshots.banned_patterns("ja"))
    assert fshots.numbers_in("١٠٠٠ فيلم") == ["1000"]


def test_initial_refresh_review_then_diff(tmp_path, capsys, monkeypatch):
    root = make_app(tmp_path)
    fill_renders(root)
    monkeypatch.setattr(fshots, "cmd_capture", lambda ctx: 0)
    monkeypatch.setattr(fshots, "cmd_render", lambda ctx: 0)
    code, lines = run(root, capsys, "refresh")
    assert code == 0 and "baseline=initial" in summary(lines)
    assert (root / "build/store_shots/sheet.jpg").is_file()
    assert not (root / "assets/appstore/1.0.0/accepted.json").exists()
    assert run(root, capsys, "accept")[0] == 0
    code, lines = run(root, capsys, "refresh")
    assert code == 0 and any("FSHOTS diff ok changed=0" in l for l in lines)


@pytest.mark.parametrize("key", ["feature", "banner"])
def test_feature_copy_required_and_checked(tmp_path, capsys, fonts, key):
    root = cc_app(tmp_path, FR_OK)
    p = root / "promo/iphone.json"
    cfg = json.loads(p.read_text())
    cfg["feature_graphic"] = {"screens": ["a"]}
    if key != "feature":
        cfg["feature_graphic"]["copy"] = key
    p.write_text(json.dumps(cfg))
    write_copy(root, "en-US", {**EN, key: {"headline": "10 levels"}})
    code, lines = run(root, capsys, "copy-check")
    assert code == 1 and f"fr-FR {key}: slide missing" in "\n".join(lines)
    write_copy(root, "fr-FR", {**FR_OK, key: {"headline": "Niveaux"}})
    assert run(root, capsys, "copy-check")[0] == 1
    write_copy(root, "fr-FR", {**FR_OK, key: {"headline": "10 niveaux"}})
    assert run(root, capsys, "copy-check")[0] == 0


def test_creative_assets_installed_checked_and_copied(tmp_path, capsys):
    root = make_app(tmp_path)
    path = root / "promo/iphone.json"
    data = json.loads(path.read_text())
    data["creative_assets"] = {"header": {"screens": ["a"], "copy": "header"}}
    path.write_text(json.dumps(data))
    cfg = fshots.Cfg(root, root / "store_shots.yaml")
    dev = cfg.devices["iphone"]
    run_dir = tmp_path / "run"
    for shot in ("01_a", "02_b"):
        mkpng(run_dir / "en-US/phone" / (shot + ".png"))
    out = fshots.Out("render")
    fshots.install_renders(cfg, dev, run_dir, ["en-US"], out)
    assert out.errors == 1  # header not rendered
    mkpng(run_dir / "en-US/creative_header.png", (3840, 1646))
    assert fshots.install_renders(cfg, dev, run_dir, ["en-US"], fshots.Out("render")) == 3
    assert fshots.install_renders(cfg, dev, run_dir, ["en-US"], fshots.Out("render"), ["creative"]) == 1
    code, lines = run(root, capsys, "qa", "--no-captures", "--locales", "en-US")
    assert code == 0, lines
    run(root, capsys, "copy-parents", "--devices", "iphone")
    parent = next(k for k, v in cfg.locales.items() if v.get("parent") == "en-US")
    assert (root / "assets/appstore/1.0.0" / parent / "creative/header.png").is_file()
    (root / "assets/appstore/1.0.0/en-US/creative/header.png").unlink()
    code, lines = run(root, capsys, "qa", "--no-captures", "--locales", "en-US")
    assert code == 1 and any("creative/header.png" in x for x in lines)
    (root / "promo/copy").mkdir(exist_ok=True)
    entry = {"headline": "Hello"}
    for loc in ("en-US", "fr-FR", "ru-RU"):
        (root / "promo/copy" / (loc + ".json")).write_text(json.dumps({"a": entry, "b": entry}))
    code, lines = run(root, capsys, "copy-check")
    assert code == 1 and any("fr-FR header: slide missing" in x for x in lines)


# --------------------------------------------------------------------------- android

class FakeEmulator:
    log = []
    problem = None

    def __init__(self, avd, log_path):
        self.avd = avd

    def boot(self):
        self.log.append(("boot", self.avd))
        return self.problem

    def shape(self, size, density=None):
        self.log.append(("shape", tuple(size), density))

    def stop(self):
        self.log.append(("stop", self.avd))


def android_app(tmp_path, monkeypatch):
    root = make_app(tmp_path, devices=("iphone", "ipad"))

    def to_avd(d):
        for key, dev in d["devices"].items():
            dev.pop("udid")
            dev.pop("simulator")
            dev["avd"] = "Tablet"
        d["devices"]["ipad"]["density"] = 320

    edit_cfg(root, to_avd)
    FakeEmulator.log, FakeEmulator.problem = [], None
    monkeypatch.setattr(fshots, "Emulator", FakeEmulator)
    monkeypatch.setattr(fshots, "booted_sims", lambda: [])
    return root


def test_capture_on_an_emulator_boots_once_and_reshapes(tmp_path, capsys, monkeypatch):
    root = android_app(tmp_path, monkeypatch)
    cmds = []

    def flutter(cmd, cwd, on_line, idle_seconds):
        cmds.append(cmd)
        defines = dict(a[len("--dart-define="):].split("=", 1) for a in cmd if a.startswith("--dart-define="))
        size = SIZE if defines["DEVICE"] == "iphone" else IPAD
        for code in defines["LOCALES"].split(","):
            on_line("STORE locale %s" % code)
            for i, shot in enumerate(("a", "b")):
                mkpng(Path(defines["OUT"]) / code / defines["DEVICE"] / ("0%d_%s.png" % (i + 1, shot)), size)
            on_line("STORE locale-done %s 1s" % code)
        return 0, None

    monkeypatch.setattr(fshots, "run_process", flutter)
    code, lines = run(root, capsys, "capture")
    assert code == 0, lines
    assert FakeEmulator.log == [("boot", "Tablet"), ("shape", SIZE, None), ("shape", IPAD, 320), ("stop", "Tablet")]
    assert cmds[0][cmds[0].index("-d") + 1] == "emulator-5554"
    assert any(a.startswith("--dart-define=FSHOTS_BRIDGE=http://10.0.2.2:") for a in cmds[0])


def test_capture_refuses_a_stranger_emulator(tmp_path, capsys, monkeypatch):
    root = android_app(tmp_path, monkeypatch)
    monkeypatch.setattr(fshots, "running_emulators", lambda: ["emulator-5554"])
    code, lines = run(root, capsys, "capture")
    assert code == 3 and any("busy: emulator-5554" in x for x in lines), lines
    assert FakeEmulator.log == []


def test_bridge_writes_shots_and_reads_fixtures_only(tmp_path):
    root = tmp_path / "app"
    (root / "integration_test/fixtures").mkdir(parents=True)
    (root / "integration_test/fixtures/a b.txt").write_bytes(b"demo")
    (root / ".env").write_bytes(b"secret")
    server = fshots.start_bridge(root, tmp_path / "captures")
    base = "http://127.0.0.1:%d" % server.server_port

    def call(path, data=None):
        req = urllib.request.Request(base + path, data=data, method="PUT" if data is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=5) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as exc:
            return exc.code, b""

    try:
        assert call("/out/en/phone/01_a.png", b"png") == (200, b"")
        assert (tmp_path / "captures/en/phone/01_a.png").read_bytes() == b"png"
        assert call("/out/en/../01_a.png", b"x")[0] == 403
        assert call("/out/en/phone/..%2F..%2Fx", b"x")[0] == 403
        assert call("/repo/integration_test/fixtures/a%20b.txt") == (200, b"demo")
        assert call("/repo/.env")[0] == 404
        assert call("/repo/integration_test/../.env")[0] == 404
    finally:
        server.shutdown()
        server.server_close()


def test_device_slot_is_exclusive(tmp_path):
    import fcntl

    with fshots.device_slot("app capture"):
        with open(tmp_path / "slot/devices.lock") as other:
            with pytest.raises(OSError):
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
    with open(tmp_path / "slot/devices.lock") as other:
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_capture_boot_failure_is_not_reused_by_the_next_device(tmp_path, capsys, monkeypatch):
    root = android_app(tmp_path, monkeypatch)
    FakeEmulator.problem = "emulator Tablet did not boot"
    code, lines = run(root, capsys, "capture")
    assert code == 1 and sum("did not boot" in x for x in lines) == 2, lines
    assert FakeEmulator.log == [("boot", "Tablet"), ("stop", "Tablet")] * 2
