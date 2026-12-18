"""store-listing skill: listing_status.py against a small fake app."""
import importlib.util
import json
from pathlib import Path

import pytest
from PIL import Image

SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/store-listing/scripts/listing_status.py"
spec = importlib.util.spec_from_file_location("listing_status", SCRIPT)
ls = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ls)

LOCALES = ("en-GB", "fr-FR")
EXTRAS = "extras: {release_notes: done, promo_video: done, play_alt_text: done, data_safety: done, " \
         "app_privacy: done, age_rating: done, content_rights: done, dsa_trader: done, review_contact: done, " \
         "appstore_settings: done, featuring: 'n/a: later'}\n"


def img(path, size, color="red", mode="RGB"):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new(mode, size, color).save(path)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")


@pytest.fixture
def app(tmp_path):
    """A complete listing for an iPhone + iPad app."""
    write(tmp_path / "pubspec.yaml", "name: demo")
    (tmp_path / "android").mkdir()
    write(tmp_path / "ios/Runner.xcodeproj/project.pbxproj", 'TARGETED_DEVICE_FAMILY = "1,2";')
    img(tmp_path / "assets/icon/play_store_512.png", (512, 512))
    for loc in LOCALES:
        write(tmp_path / f"docs/play-store/listing-{loc}-aso.txt",
              "APP NAME\nDemo\nSHORT DESCRIPTION\nShort\nFULL DESCRIPTION\nFull")
        base = tmp_path / "docs/play-store/store-assets" / loc
        for device, size, color in (("phone", (1080, 1920), "red"), ("tablet7", (1080, 1920), "blue"),
                                    ("tablet10", (1440, 2560), "green")):
            for n in range(4):
                img(base / device / f"0{n}_a.png", size, color)
        img(base / "feature_graphic.png", (1024, 500))
        write(tmp_path / f"metadata/app-info/{loc}.json",
              {"name": "a", "subtitle": "b", "privacyPolicyUrl": "https://x.y/p"})
        write(tmp_path / f"metadata/version/1.0.0/{loc}.json",
              {"description": "a", "keywords": "b", "supportUrl": "https://x.y"})
        shots = tmp_path / "assets/appstore/1.0.0" / loc
        img(shots / "iphone-6.9/01-a.png", (1320, 2868))
        img(shots / "ipad-13/01-a.png", (2752, 2064))
        img(shots / "creative/universal.png", (5244, 2950))
    write(tmp_path / "firebase.json", {"hosting": [{"public": "old"}, {"public": "hosting"}]})
    write(tmp_path / "old/index.html", "<html></html>")
    write(tmp_path / "hosting/index.html", '<meta name="viewport"><meta property="og:image"><a href="privacy.html">'
                                           '<a href="https://play.google.com/store/apps/details?id=x">')
    write(tmp_path / "film/out/demo-film.mp4", "x")
    write(tmp_path / "store_listing.yaml", EXTRAS)
    return tmp_path


def state(app, capsys, *args):
    code = ls.main(["--root", str(app), *args])
    out = capsys.readouterr().out
    return code, {l.split()[1]: l.split()[0] for l in out.splitlines() if l[:1].isalpha() and len(l.split()) > 1}, out


def test_complete_listing(app, capsys):
    code, items, out = state(app, capsys)
    assert code == 0 and "ASSETS complete open=0" in out
    assert "APPROVALS pending=scope,look,final recorded=none" in out
    assert "SHIP pending=landing,play_draft,appstore_draft,play_submit,appstore_submit" in out
    assert items["appstore.duo"] == "OPT" and items["appstore.header"] == items["appstore.search"] == "OK"
    assert set(ls.ITEMS) <= set(items)


def test_missing_tablets_never_pass(app, capsys):
    for f in (app / "docs/play-store/store-assets/fr-FR/tablet7").iterdir():
        f.unlink()
    for loc in LOCALES:
        for f in (app / "docs/play-store/store-assets" / loc / "tablet10").iterdir():
            f.unlink()
    code, items, out = state(app, capsys)
    assert code == 1 and items["play.tablet7"] == "PART" and "missing: fr-FR" in out and items["play.tablet10"] == "MISS"
    # the pilot filter looks at one locale only
    assert state(app, capsys, "--locales", "en-GB")[1]["play.tablet7"] == "OK"
    write(app / "store_listing.yaml", EXTRAS + "waived: {play.tablet7: 'owner: later', play.tablet10: 'owner: later'}")
    code, items, out = state(app, capsys)
    assert code == 0 and items["play.tablet7"] == "WAIVED" and "waived=2" in out


@pytest.mark.parametrize("change,item,needle", [
    (lambda b: img(b / "feature_graphic.png", (1024, 512)), "play.feature", "want 1024x500"),
    (lambda b: img(b / "feature_graphic.png", (1024, 500), (1, 2, 3, 4), "RGBA"), "play.feature", "alpha"),
    (lambda b: (b / "tablet7/00_a.png").write_bytes((b / "phone/00_a.png").read_bytes()), "play.tablet7", "phone screenshots"),
    (lambda b: img(b / "tablet10/00_a.png", (800, 1280)), "play.tablet10", "under 1080"),
    (lambda b: (b / "phone/00_a.png").unlink(), "play.phone", "3 images"),
])
def test_bad_play_images(app, capsys, change, item, needle):
    change(app / "docs/play-store/store-assets/en-GB")
    code, items, out = state(app, capsys, "--store", "play")
    assert code == 1 and items[item] == "BAD" and needle in out and "landing" not in items


def test_app_store_gaps(app, capsys):
    write(app / "ios/Runner.xcodeproj/project.pbxproj", "TARGETED_DEVICE_FAMILY = 1;")
    for loc in LOCALES:
        (app / "assets/appstore/1.0.0" / loc / "creative/universal.png").unlink()
    img(app / "assets/appstore/1.0.0/fr-FR/creative/header.png", (3840, 1646))
    img(app / "assets/appstore/1.0.0/fr-FR/iphone-duo-outer/01-a.png", (1398, 2034))
    code, items, _ = state(app, capsys, "--store", "appstore")
    assert code == 1 and items["appstore.ipad"] == "N/A" and items["appstore.header"] == "PART"
    assert items["appstore.search"] == "MISS" and items["appstore.duo"] == "BAD"


def art(path, size, seed):
    """Distinct large shapes, so that a resized copy correlates and another seed does not."""
    import random
    rng = random.Random(seed)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.frombytes("L", (6, 10), rng.randbytes(60)).convert("RGB").resize(size, Image.BILINEAR).save(path)


def test_phone_slides_rendered_as_tablets_are_caught(app, capsys):
    for loc in LOCALES:
        base = app / "docs/play-store/store-assets" / loc
        for n in range(4):
            art(base / f"phone/0{n}_a.png", (1080, 1920), n)
            art(base / f"tablet7/0{n}_a.png", (1200, 1920), n)
            art(base / f"tablet10/0{n}_a.png", (1440, 2560), 100 + n)
    _, items, out = state(app, capsys, "--store", "play")
    assert items["play.tablet7"] == "BAD" and "not tablet captures" in out and items["play.tablet10"] == "OK"


def test_old_version_and_medium_iphone_do_not_count(app, capsys):
    write(app / "store_shots.yaml", "version: 2.0.0\nlocales: {en-GB: {}, fr-FR: {}}")
    _, items, out = state(app, capsys, "--store", "appstore")
    assert items["appstore.iphone"] == items["appstore.header"] == "MISS" and "assets/appstore/2.0.0" in out
    (app / "store_shots.yaml").unlink()
    for loc in LOCALES:
        img(app / f"assets/appstore/1.0.0/{loc}/iphone-6.9/01-a.png", (1179, 2556))
    assert state(app, capsys, "--store", "appstore")[1]["appstore.iphone"] == "MISS"


def test_urls_are_checked_per_locale(app, capsys):
    write(app / "metadata/app-info/fr-FR.json", {"name": "a", "subtitle": "b"})
    _, items, out = state(app, capsys, "--store", "appstore")
    assert items["appstore.urls"] == "BAD" and "fr-FR: no privacyPolicyUrl" in out


def test_store_the_app_does_not_have(app, capsys):
    import shutil
    shutil.rmtree(app / "ios")
    assert state(app, capsys, "--store", "appstore")[0] == 2


def test_locale_matching():
    assert ls.match("it-IT", ["it", "fr-FR"]) == "it"
    assert ls.match("zh-TW", ["zh-Hans", "zh-Hant"]) == "zh-Hant"
    assert ls.match("no-NO", ["nb", "sv"]) == "nb"
    assert ls.match("en-CA", ["en-US", "en-GB"]) is None  # ambiguous: never guessed
    assert ls.match("fr-CA", ["fr-FR"]) is None  # another region never counts
    assert ls.match("fr-FR", ["fr"], ["fr-FR", "de-DE"]) == "fr"
    assert ls.match("fr-CA", ["fr"], ["fr-FR", "fr-CA"]) is None


@pytest.mark.parametrize("text,needle", [
    ("waived: {play.tablets: x}", "unknown waived item"), ("waived: {film: ''}", "reason"),
    ("stores: [amazon]", "unknown store"), ("[", "invalid YAML"), ("waived: [film]", "must be a mapping"),
    ("gates: {pilot: 2026-12-16}", "unknown gate"), ("gates: {look: 'yes'}", "start with its date"),
    ("publication: {play: draft}", "live or prelaunch"), ("ship: {all: ok}", "unknown ship"),
    ("ship: {play_submit: 2026-12-16}", "dated approval"),
    ("source_locale: {appstore: no}", "quote Norwegian"), ("locales: {appstore: [en-US, no]}", "quote Norwegian"),
    ("locales: {play: en-GB}", "expected a list"), ("locales: {apple: [en-US]}", "unknown locales"),
    ("extras: {alt: x}", "unknown extra"), ("gate: {}", "unknown key")])
def test_config_errors(tmp_path, capsys, text, needle):
    app = tmp_path
    write(app / "pubspec.yaml", "name: demo")
    write(app / "store_listing.yaml", text)
    code, _, out = state(app, capsys)
    assert code == 2 and needle in out


def test_extras_are_never_silently_forgotten(app, capsys):
    (app / "store_listing.yaml").unlink()  # recon: no state file yet
    code, _, out = state(app, capsys)
    assert code == 1 and "TODO   extras" in out and "data_safety" in out and "APPROVALS pending=scope,look,final" in out
    assert "app_ads_txt" not in out
    write(app / "pubspec.yaml", "name: demo\ndependencies:\n  google_mobile_ads: ^9.1.0\n")
    write(app / "store_listing.yaml", EXTRAS)
    code, _, out = state(app, capsys)
    assert code == 1 and "app_ads_txt" in out and "data_safety" not in out and "purchase_shots" not in out
    write(app / "pubspec.yaml", "name: demo\ndependencies:\n  purchases_flutter: ^10.0.0\n")
    assert "purchase_shots" in state(app, capsys)[2]
    write(app / "pubspec.yaml", "name: demo\ndependencies:\n  google_mobile_ads: ^9.1.0\n")
    assert state(app, capsys, "--locales", "en-GB")[0] == 0  # the pilot filter is about the files


def test_locales_made_before_the_look_gate(app, capsys):
    import os
    gates = EXTRAS + "source_locale: {play: en-GB, appstore: en-GB}\ngates: {scope: 2026-12-10 all%s}\n"
    write(app / "store_listing.yaml", gates % "")
    for f in app.rglob("*"):
        os.utime(f, (1_700_000_000, 1_700_000_000))  # 2023: a refresh of an existing listing
    assert "WARN   gates.look" not in state(app, capsys)[2]
    late = 1_797_000_000  # 2026-12-11
    os.utime(app / "docs/play-store/store-assets/en-GB/phone/00_a.png", (late, late))
    assert "WARN   gates.look" not in state(app, capsys)[2]
    os.utime(app / "docs/play-store/store-assets/fr-FR/phone/00_a.png", (late, late))
    out = state(app, capsys, "--locales", "en-GB")[2]
    warning = next(line for line in out.splitlines() if line.startswith("WARN   gates.look"))
    assert "play fr-FR" in warning and "appstore" not in warning
    write(app / "store_listing.yaml", gates % ", look: 2026-12-11 ok")
    out = state(app, capsys)[2]
    assert "WARN   gates.look" not in out and "APPROVALS pending=final recorded=scope,look" in out
    write(app / "store_listing.yaml", EXTRAS + "gates: {scope: 2026-12-10}")
    assert "set source_locale.play" in state(app, capsys)[2]


def test_example_config_is_valid(app, capsys):
    example = SCRIPT.parents[1] / "references/store_listing.example.yaml"
    write(app / "store_listing.yaml", example.read_text())
    code, items, _ = state(app, capsys)
    assert code == 1 and items["film"] == "WAIVED"


def test_not_an_app(tmp_path, capsys):
    assert ls.main(["--root", str(tmp_path)]) == 2


def test_play_uses_fplay_folder_mapping(app, capsys):
    config = app / "play_listing.yaml"
    data = {"package": "com.example.demo", "listing": "docs/play-store/listing-{locale}-aso.txt",
            "images": "docs/play-store/store-assets/{locale}", "image_dirs": {"phone": "phoneScreenshots", "tablet7": "sevenInchScreenshots",
                         "tablet10": "tenInchScreenshots"}}
    write(config, data)
    assert state(app, capsys, "--store", "play")[0] == 0
    data["image_dirs"]["large"] = data["image_dirs"].pop("tablet10")
    for loc in LOCALES:
        base = app / "docs/play-store/store-assets" / loc
        (base / "tablet10").rename(base / "large")
    write(config, data)
    assert state(app, capsys, "--store", "play")[0] == 0
    del data["image_dirs"]["phone"]
    write(config, data)
    assert state(app, capsys, "--store", "play")[1]["play.phone"] == "MISS"
    data["image_dirs"]["other"] = "tenInchScreenshots"
    write(config, data)
    code, _, out = state(app, capsys, "--store", "play")
    assert code == 2 and "two folders" in out


def test_pilot_selects_one_source_per_store_and_defers_urls(app, capsys):
    for folder in ("metadata/app-info", "metadata/version/1.0.0"):
        (app / folder / "en-GB.json").rename(app / folder / "en-US.json")
    (app / "assets/appstore/1.0.0/en-GB").rename(app / "assets/appstore/1.0.0/en-US")
    write(app / "metadata/app-info/en-US.json", {"name": "a", "subtitle": "b"})
    write(app / "store_listing.yaml", """source_locale: {play: en-GB, appstore: en-US}
locales: {play: [en-GB, en-US], appstore: [en-US, en-GB]}
""")
    code, items, out = state(app, capsys, "--pilot")
    assert code == 0 and "scope=pilot" in out and "1/2" not in out
    assert items["play.text"] == items["appstore.text"] == "OK"
    assert items["appstore.urls"] == "DEFER"
    assert not {"landing", "film", "extras"}.intersection(items)
    code, items, _ = state(app, capsys)
    assert code == 1 and items["play.text"] == items["appstore.text"] == "PART"
    assert items["appstore.urls"] == "BAD"
    (app / "docs/play-store/listing-en-GB-aso.txt").unlink()
    assert state(app, capsys, "--pilot")[1]["play.text"] == "MISS"


def test_pilot_needs_an_explicit_source_for_selected_stores_only(tmp_path, capsys):
    write(tmp_path / "pubspec.yaml", "name: demo")
    write(tmp_path / "store_listing.yaml", "stores: [play, appstore]\nsource_locale: {play: en-GB}")
    code, _, out = state(tmp_path, capsys, "--pilot")
    assert code == 2 and "source_locale.appstore" in out
    assert state(tmp_path, capsys, "--store", "play", "--pilot")[0] == 1
    with pytest.raises(SystemExit) as exc:
        state(tmp_path, capsys, "--pilot", "--locales", "en-GB")
    assert exc.value.code == 2


def test_appstore_one_version_for_both_trees(app, capsys):
    (app / "assets/appstore/1.0.0").rename(app / "assets/appstore/2.0.0")
    for cfg in ("", "version: 2.0.0"):
        write(app / "store_shots.yaml", cfg)
        code, items, out = state(app, capsys, "--store", "appstore")
        assert code == 1 and "2.0.0" in out
        assert items["appstore.text"] == items["appstore.urls"] == "BAD"
        assert items["appstore.iphone"] == "OK"
    write(app / "store_listing.yaml", "paths: {appstore_images: 'assets/appstore/1.0.0/{locale}'}")
    assert state(app, capsys, "--store", "appstore")[0] == 2
    write(app / "store_listing.yaml", "paths: {appstore_images: 'assets/appstore/{version}/{locale}'}")
    (app / "metadata/version/1.0.0").rename(app / "metadata/version/2.0.0")
    assert state(app, capsys, "--store", "appstore")[0] == 0
    (app / "store_shots.yaml").unlink()
    (app / "metadata/version/2.0.0").rename(app / "metadata/version/10.0.0")
    assert state(app, capsys, "--store", "appstore")[1]["appstore.iphone"] == "MISS"


def test_landing_links_follow_each_store_publication(app, capsys):
    path = app / "hosting/index.html"
    html = '<meta name="viewport"><meta property="og:image"><a href="privacy.html">'
    write(path, html)
    def landing(play, apple):
        write(app / "store_listing.yaml", EXTRAS + f"publication: {{play: {play}, appstore: {apple}}}")
        return state(app, capsys)[1]["landing"]
    assert landing("prelaunch", "prelaunch") == "OK"
    assert landing("live", "prelaunch") == "BAD"
    write(path, html + '<a href="https://play.google.com/store/apps/details?id=x">')
    assert landing("live", "prelaunch") == "OK"
    assert landing("prelaunch", "live") == "BAD"
    assert landing("live", "live") == "BAD"
    write(app / "hosting/stores.js", 'const url = "https://apps.apple.com/app/id123"')
    assert landing("live", "live") == "OK"


def test_norwegian_quoted_and_external_yaml_errors(tmp_path, capsys):
    write(tmp_path / "pubspec.yaml", "name: demo")
    write(tmp_path / "store_listing.yaml", 'stores: [appstore]\nlocales: {appstore: ["no"]}')
    write(tmp_path / "store_shots.yaml", 'locales: {no: {app: nb}}')
    code, _, out = state(tmp_path, capsys)
    assert code == 2 and "store_shots.yaml" in out and "quote Norwegian" in out
    write(tmp_path / "store_shots.yaml", 'locales: {"no": {app: nb}}')
    write(tmp_path / "metadata/app-info/no.json", {"name": "a", "subtitle": "b"})
    write(tmp_path / "metadata/version/1.0.0/no.json", {"description": "d", "keywords": "k"})
    assert state(tmp_path, capsys)[1]["appstore.text"] == "OK"


def test_ship_approvals_do_not_propagate(tmp_path, capsys):
    write(tmp_path / "pubspec.yaml", "name: demo")
    write(tmp_path / "store_listing.yaml", """stores: [play, appstore]
gates: {scope: 2026-12-10, look: 2026-12-11, final: 2026-12-12, ship: '2026-12-13 old note'}
ship: {play_draft: '2026-12-14 approved text v2'}
waived: {landing: 'owner keeps existing site'}
""")
    _, _, out = state(tmp_path, capsys)
    assert "legacy note ignored" in out and "APPROVALS pending=none" in out
    assert "SHIP pending=appstore_draft,play_submit,appstore_submit recorded=play_draft" in out
    assert "SHIP pending=play_submit recorded=play_draft" in state(tmp_path, capsys, "--store", "play")[2]


def test_generated_app_can_run_its_copy_without_fplay(tmp_path):
    import shutil
    import subprocess

    write(tmp_path / "pubspec.yaml", "name: demo")
    write(tmp_path / "store_listing.yaml", "stores: [play]\nsource_locale: {play: en-GB}")
    write(tmp_path / "play_listing.yaml", "listing: metadata/play/{locale}")
    write(tmp_path / "metadata/play/en-GB/title.txt", "Demo")
    write(tmp_path / "metadata/play/en-GB/short_description.txt", "Short")
    write(tmp_path / "metadata/play/en-GB/full_description.txt", "Full")
    dest = tmp_path / ".agents/skills/store-listing/scripts"
    shutil.copytree(SCRIPT.parent, dest, ignore=shutil.ignore_patterns("__pycache__"))
    result = subprocess.run(["uv", "run", "--no-project", str(dest / SCRIPT.name), "--pilot"],
                            cwd=tmp_path, text=True, capture_output=True)
    assert result.returncode == 1 and "OK     play.text" in result.stdout, result.stderr
    assert "PILOT  play=en-GB" in result.stdout and "ASSETS incomplete" in result.stdout


def test_play_partial_text_requires_verified_live_locale(app, capsys):
    write(app / "docs/play-store/listing-en-GB-aso.txt", "TITLE\nDemo")
    code, items, out = state(app, capsys)
    assert code == 1 and items["play.text"] == "BAD" and "shortDescription, fullDescription" in out
    partial = "play_partial_locales: [en-GB]\n"
    write(app / "store_listing.yaml", EXTRAS + partial)
    assert state(app, capsys)[0] == 2
    write(app / "store_listing.yaml", EXTRAS + partial + "publication: {play: live}")
    assert state(app, capsys)[0] == 0
    write(app / "docs/play-store/listing-en-GB-aso.txt", "TITLE\nDemo\nFULL DESCRIPTION\n  ")
    assert state(app, capsys)[1]["play.text"] == "BAD"


def test_play_icon_staging_is_separate(app, capsys):
    cfg = app / "play_listing.yaml"
    base = "listing: docs/play-store/listing-{locale}-aso.txt\nimages: docs/play-store/store-assets/{locale}\n"
    write(cfg, base)
    _, items, _ = state(app, capsys)
    assert items["play.icon"] == "OK" and items["play.icon_upload"] == "WARN"
    write(cfg, base + "icon: custom.png")
    assert state(app, capsys)[1]["play.icon_upload"] == "WARN"
    img(app / "docs/play-store/store-assets/en-GB/custom.png", (512, 512))
    assert state(app, capsys)[1]["play.icon_upload"] == "STAGED"


def test_third_graphics_locale_checks_phone_duplicates(app, capsys):
    import shutil
    base = app / "docs/play-store/store-assets"
    shutil.copytree(base / "fr-FR", base / "it-IT")
    shutil.copyfile(base / "it-IT/phone/00_a.png", base / "it-IT/tablet7/00_a.png")
    write(app / "store_listing.yaml", EXTRAS + "locales: {play_graphics: [en-GB, fr-FR, it-IT]}")
    code, items, out = state(app, capsys)
    assert code == 1 and items["play.tablet7"] == "BAD" and "it-IT: contains phone" in out


def test_invalid_duo_and_intermediate_search(app, capsys):
    base = app / "assets/appstore/1.0.0/en-GB"
    for i, size in enumerate(ls.DUO):
        img(base / f"duo-{i}/01.png", size, mode="RGBA")
    (base / "creative/universal.png").unlink()
    img(base / "creative/header.png", ls.HEADER)
    img(base / "creative/search.jpg", (3000, 2000))
    code, items, out = state(app, capsys)
    assert code == 1 and items["appstore.duo"] == "BAD" and "has alpha" in out
    assert items["appstore.search"] == "OK"
    img(base / "creative/search.jpg", (3000, 2001))
    assert state(app, capsys)[1]["appstore.search"] == "PART"


def test_live_approval_is_independent_of_apple_draft(app, capsys):
    write(app / "store_listing.yaml", EXTRAS + """publication: {appstore: live}
ship: {appstore_draft: '2026-12-14 approved 2.0 draft'}
""")
    out = state(app, capsys, "--store", "appstore")[2]
    assert "SHIP pending=appstore_live,appstore_submit recorded=appstore_draft" in out
