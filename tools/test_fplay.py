"""Tests for scripts/fplay.py (no network: the Play client is faked).

Run: uv run --no-project --with pytest --with pillow --with 'pyyaml>=6' pytest -q tools/test_fplay.py
"""

import hashlib
import importlib.util
import json
import threading
from pathlib import Path

import pytest
import yaml
from PIL import Image

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
_spec = importlib.util.spec_from_file_location("fplay", SCRIPTS / "fplay.py")
fplay = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fplay)

LISTING = """APP NAME (max 30)
{title}

SHORT DESCRIPTION (max 80)
{short}

FULL DESCRIPTION (max 4000)
First line.

FEATURES
• one
• two
"""


def mkimg(path, size=(1080, 1920), mode="RGB", color=(10, 20, 30), fmt="PNG"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fill = color + (255,) if mode == "RGBA" else color
    Image.new(mode, size, fill).save(path, fmt)
    return path


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def make_app(tmp_path, locales=("en-GB", "de-DE"), shots=2, cfg_extra=None):
    root = tmp_path / "app"
    root.mkdir()
    for i, loc in enumerate(locales):
        (root / "store").mkdir(exist_ok=True)
        (root / "store" / ("listing-%s.txt" % loc)).write_text(
            LISTING.format(title="Title %s" % loc, short="Short %s" % loc), encoding="utf-8")
        for n in range(shots):
            mkimg(root / "assets" / loc / "phone" / ("%02d.png" % (n + 1)), color=(i, n, 1))
        mkimg(root / "assets" / loc / "feature_graphic.png", size=(1024, 500), color=(i, 9, 9))
    cfg = {"package": "com.example.app", "listing": "store/listing-{locale}.txt",
           "images": "assets/{locale}"}
    cfg.update(cfg_extra or {})
    (root / "play_listing.yaml").write_text(yaml.safe_dump(cfg))
    return root


class FakePlay:
    """In-memory Play edits API: live state + one pending edit."""

    def __init__(self, listings=None, images=None):
        self.live_listings = dict(listings or {})
        self.live_images = dict(images or {})   # (loc, kind) -> [sha256]
        self.calls = []
        self.lock = threading.Lock()
        self.edit = None
        self.fail_commit = None
        self.track_body = None

    def _log(self, *call):
        with self.lock:
            self.calls.append(call)

    def insert_edit(self):
        self.edit = {"listings": {k: dict(v) for k, v in self.live_listings.items()},
                     "images": {k: list(v) for k, v in self.live_images.items()}}
        self._log("insert")
        return "E1"

    def delete_edit(self, edit):
        self._log("delete")
        self.edit = None

    def listings(self, edit):
        return list(self.edit["listings"].values())

    def update_listing(self, edit, language, body):
        self._log("listing", language)
        self.edit["listings"][language] = dict(body)

    def images(self, edit, language, kind):
        return [{"sha256": s, "url": "u"} for s in self.edit["images"].get((language, kind), [])]

    def delete_images(self, edit, language, kind):
        self._log("deleteall", language, kind)
        with self.lock:
            self.edit["images"][(language, kind)] = []

    def upload_image(self, edit, language, kind, path):
        self._log("upload", language, kind, Path(path).name)
        with self.lock:
            self.edit["images"].setdefault((language, kind), []).append(sha(path))

    def track(self, edit, track):
        return json.loads(json.dumps(self.track_body))

    def update_track(self, edit, track, body):
        self._log("track", track)
        self.edit["track"] = body

    def validate(self, edit):
        self._log("validate")

    def commit(self, edit, not_sent_for_review=False):
        if self.fail_commit:
            raise self.fail_commit
        self._log("commit", not_sent_for_review)
        self.live_listings = self.edit["listings"]
        self.live_images = self.edit["images"]
        if "track" in self.edit:
            self.track_body = self.edit["track"]
        self.edit = None


@pytest.fixture
def fake(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    play = FakePlay()
    monkeypatch.setattr(fplay, "make_client_factory", lambda cfg, args: ((lambda: play), "sa@example"))
    return play


def run(root, capsys, *args):
    code = fplay.main(["--root", str(root)] + list(args))
    return code, capsys.readouterr().out.splitlines()


def kinds(calls, name):
    return [c for c in calls if c[0] == name]


# --------------------------------------------------------------------------- parsing

def test_parse_listing_sections_and_inner_headings():
    text = LISTING.format(title="My App", short="Short one") + "\nTITLE\nstill description\n"
    fields = fplay.parse_listing_text(text)
    assert fields["title"] == "My App"
    assert fields["shortDescription"] == "Short one"
    assert fields["fullDescription"].startswith("First line.\n\nFEATURES\n• one")
    assert fields["fullDescription"].endswith("TITLE\nstill description")
    assert "video" not in fields


def test_render_roundtrip():
    listing = {"title": "A", "shortDescription": "B", "fullDescription": "C\n\nD", "video": "https://y/x"}
    assert fplay.parse_listing_text(fplay.render_listing_text(listing)) == listing


def test_listing_directory_layout(tmp_path):
    d = tmp_path / "en-US"
    d.mkdir()
    (d / "title.txt").write_text("T\n")
    (d / "full_description.txt").write_text("Full")
    assert fplay.read_listing(d) == {"title": "T", "fullDescription": "Full"}


def test_parse_notes():
    text = "<en-GB>\n• one\n• two\n</en-GB>\n<fr-FR>\n• un\n</fr-FR>\n"
    assert fplay.parse_notes(text) == [("en-GB", "• one\n• two"), ("fr-FR", "• un")]


# --------------------------------------------------------------------------- config / check

def test_config_discovers_locales(tmp_path):
    root = make_app(tmp_path, locales=("en-GB", "zh-TW", "id"))
    cfg = fplay.Cfg(root, root / "play_listing.yaml")
    assert cfg.locales == ["en-GB", "id", "zh-TW"]


def test_config_errors(tmp_path, capsys):
    root = make_app(tmp_path)
    (root / "play_listing.yaml").write_text(yaml.safe_dump(
        {"package": "bad", "listing": "store/x.txt", "image_dirs": {"phone": "nope"}, "typo": 1}))
    code, lines = run(root, capsys, "check")
    assert code == 2
    text = "\n".join(lines)
    assert "unknown key: typo" in text and "package" in text and "{locale}" in text and "nope" in text


def test_check_ok(tmp_path, capsys):
    root = make_app(tmp_path)
    code, lines = run(root, capsys, "check")
    assert code == 0, lines
    assert lines[-1].startswith("FPLAY check ok locales=2 images=6")


def test_check_limits_and_images(tmp_path, capsys):
    root = make_app(tmp_path, locales=("en-GB",))
    (root / "store" / "listing-en-GB.txt").write_text(LISTING.format(title="x" * 31, short="s"))
    mkimg(root / "assets/en-GB/phone/03.png", mode="RGBA")
    mkimg(root / "assets/en-GB/phone/04.png", size=(1000, 2400))
    mkimg(root / "assets/en-GB/phone/05.png", size=(1080, 2400))  # 20:9 is within 2.3x
    mkimg(root / "assets/en-GB/feature_graphic.png", size=(1000, 500))
    code, lines = run(root, capsys, "check")
    text = "\n".join(lines)
    assert code == 1
    assert "title: 31/30" in text
    assert "03.png: has an alpha channel" in text
    assert "04.png: 1000x2400 longer side more than 2.3 times" in text
    assert "05.png" not in text
    assert "feature graphic is 1000x500" in text


def test_screenshot_eligibility_warning(tmp_path, capsys):
    root = make_app(tmp_path, locales=("en-GB",), shots=3)
    mkimg(root / "assets/en-GB/phone/04.png", size=(1080, 2400))  # uploads, but 20:9 is not eligible
    code, lines = run(root, capsys, "check", "-v")
    assert code == 0, lines
    assert any("phone: 3 of 4 screenshots are 9:16 or 16:9" in l for l in lines)
    mkimg(root / "assets/en-GB/phone/04.png", size=(1080, 1920))
    code, lines = run(root, capsys, "check", "-v")
    assert not any("9:16 or 16:9" in l for l in lines)


@pytest.mark.parametrize("field,value,level,needle", [
    ("title", "Brain Quiz \U0001f9e0", "err", "emoji"),
    ("title", "Math!! Battle", "err", "repeated special characters"),
    ("title", "Mots crois\u00e9s :)", "err", "emoticon"),
    ("title", "BRAIN Training", "warn", "ALL CAPS BRAIN"),
    ("title", "Best Math Quiz", "warn", "promo wording best"),
    ("shortDescription", "Guess the movie. Download now", "warn", "call to action"),
    ("shortDescription", "Quiz \u2605 cin\u00e9ma", "warn", "emoji"),
])
def test_metadata_lint_flags(field, value, level, needle):
    found = fplay.lint_metadata(field, value)
    assert any(lv == level and needle in text for lv, text in found), found


@pytest.mark.parametrize("field,value", [
    ("title", "Who Made This Movie? Quiz"),
    ("title", "Notes\u2122 : le n\u00b0 de page"),
    ("title", "\u65e5\u672c\u8a9e\u30af\u30a4\u30ba"),
    ("shortDescription", "Guess the film from its director, cast and year, offline."),
    ("fullDescription", "BEST!! \U0001f3ac"),  # only title and short description are linted
])
def test_metadata_lint_clean(field, value):
    assert fplay.lint_metadata(field, value) == []


def test_check_fails_on_title_emoji(tmp_path, capsys):
    root = make_app(tmp_path, locales=("en-GB",))
    (root / "store" / "listing-en-GB.txt").write_text(LISTING.format(title="Quiz \U0001f3ac", short="s"))
    code, lines = run(root, capsys, "check")
    assert code == 1 and any("title: emoji/symbols" in l for l in lines)


def test_unknown_locale_is_usage_error(tmp_path, capsys):
    root = make_app(tmp_path)
    code, lines = run(root, capsys, "check", "--locales", "xx-YY")
    assert code == 2 and "unknown locale" in lines[0]


# --------------------------------------------------------------------------- diff / push

def test_push_new_listings_then_nothing_to_push(tmp_path, capsys, fake):
    root = make_app(tmp_path)
    code, lines = run(root, capsys, "push", "--pending-checked", "--jobs", "3")
    assert code == 0, lines
    assert "NEW de-DE listing" in lines
    assert lines[-1].startswith("FPLAY push ok changed=2 text=2 image_sets=4 committed=yes")
    assert len(kinds(fake.calls, "upload")) == 6
    assert fake.live_listings["de-DE"]["title"] == "Title de-DE"
    # upload order follows file names
    assert fake.live_images[("en-GB", "phoneScreenshots")] == [
        sha(root / "assets/en-GB/phone/01.png"), sha(root / "assets/en-GB/phone/02.png")]

    fake.calls.clear()
    code, lines = run(root, capsys, "push", "--pending-checked")
    assert code == 0
    assert "nothing-to-push" in lines[-1]
    assert not kinds(fake.calls, "upload") and not kinds(fake.calls, "listing")
    assert kinds(fake.calls, "commit") == [("commit", True)]  # the empty draft probe only
    assert kinds(fake.calls, "delete")  # the edit is discarded


def test_push_only_changed_parts(tmp_path, capsys, fake):
    root = make_app(tmp_path)
    run(root, capsys, "push", "--pending-checked")
    fake.calls.clear()
    (root / "store" / "listing-de-DE.txt").write_text(LISTING.format(title="Neu", short="Short de-DE"))
    mkimg(root / "assets/en-GB/phone/02.png", color=(200, 0, 0))
    code, lines = run(root, capsys, "push", "--pending-checked")
    assert code == 0, lines
    assert "TEXT de-DE title" in lines
    assert "IMAGES en-GB phone 2 (live 2)" in lines
    assert kinds(fake.calls, "listing") == [("listing", "de-DE")]
    assert kinds(fake.calls, "deleteall") == [("deleteall", "en-GB", "phoneScreenshots")]
    assert len(kinds(fake.calls, "upload")) == 2


def test_missing_section_keeps_live_value(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))
    fake.live_listings["en-GB"] = {"language": "en-GB", "title": "Live", "shortDescription": "Short en-GB",
                                   "fullDescription": "x", "video": "https://youtu.be/v"}
    (root / "store" / "listing-en-GB.txt").write_text("FULL DESCRIPTION\nNew body\n")
    code, lines = run(root, capsys, "push", "--pending-checked", "--text-only")
    assert code == 0, lines
    assert fake.live_listings["en-GB"] == {"language": "en-GB", "title": "Live",
                                           "shortDescription": "Short en-GB", "fullDescription": "New body",
                                           "video": "https://youtu.be/v"}


def test_diff_is_read_only_and_reports_live_only(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))
    fake.live_listings["fr-FR"] = {"language": "fr-FR", "title": "Fr"}
    code, lines = run(root, capsys, "diff")
    assert code == 0
    assert "LIVE-ONLY fr-FR (left as it is)" in lines
    assert not kinds(fake.calls, "upload") and not kinds(fake.calls, "commit")
    assert (root / "build/play_listing/plan.json").is_file()


def test_validate_only_discards_edit(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))
    code, lines = run(root, capsys, "push", "--validate-only")
    assert code == 0
    assert "committed=no(validate-only)" in lines[-1]
    assert fake.live_listings == {}
    assert kinds(fake.calls, "validate") and kinds(fake.calls, "delete")


def test_new_locale_without_title_is_refused(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))
    (root / "store" / "listing-en-GB.txt").write_text("SHORT DESCRIPTION\nS\n\nFULL DESCRIPTION\nF\n")
    code, lines = run(root, capsys, "push", "--pending-checked")
    assert code == 1
    assert any("not live yet and needs title" in l for l in lines)
    assert not kinds(fake.calls, "listing")


def test_commit_error_hint_and_edit_deleted(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))
    fake.fail_commit = fplay.ApiError(400, "Changes cannot be sent for review automatically. "
                                           "Please set the query parameter changesNotSentForReview to true.")
    code, lines = run(root, capsys, "push", "--pending-checked", "--submit")
    assert code == 1
    assert any(l.startswith("ERR push api 400") and "without --submit" in l for l in lines)
    assert kinds(fake.calls, "delete")


def test_access_error_exit_3(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))

    def denied():
        raise fplay.ApiError(403, "The caller does not have permission")

    fake.insert_edit = denied
    code, lines = run(root, capsys, "diff")
    assert code == 3
    assert "sa@example" in lines[0] and "Manage store presence" in lines[0]


def test_key_inside_repo_refused(tmp_path, capsys):
    root = make_app(tmp_path, locales=("en-GB",))
    key = root / "sa.json"
    key.write_text(json.dumps({"type": "service_account"}))
    code, lines = run(root, capsys, "diff", "--key", str(key))
    assert code == 3 and "inside the app root" in lines[0]


def test_missing_key_exit_3(tmp_path, capsys):
    root = make_app(tmp_path, locales=("en-GB",))
    code, lines = run(root, capsys, "diff", "--key", str(tmp_path / "nope.json"))
    assert code == 3 and "no service-account key" in lines[0]


# --------------------------------------------------------------------------- pull / notes

def test_pull_writes_live_files(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))
    fake.live_listings["fr-FR"] = {"language": "fr-FR", "title": "Fr", "shortDescription": "S",
                                   "fullDescription": "F"}
    fake.live_images[("fr-FR", "phoneScreenshots")] = ["abc"]
    code, lines = run(root, capsys, "pull")
    assert code == 0, lines
    live = root / "build/play_listing/live"
    assert fplay.read_listing(live / "fr-FR.txt") == {"title": "Fr", "shortDescription": "S",
                                                      "fullDescription": "F"}
    assert json.loads((live / "images.json").read_text())["fr-FR"]["phone"] == [{"sha256": "abc", "url": "u"}]


def test_notes_sets_release_notes(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))
    fake.track_body = {"track": "production", "releases": [
        {"status": "completed", "versionCodes": ["19"]},
        {"status": "inProgress", "versionCodes": ["20"]}]}
    notes = tmp_path / "notes.txt"
    notes.write_text("<en-GB>\n• New\n</en-GB>\n<fr-FR>\n• Nouveau\n</fr-FR>\n")
    code, lines = run(root, capsys, "notes", "--pending-checked", str(notes))
    assert code == 1 and "pick one release" in lines[0]
    code, lines = run(root, capsys, "notes", "--pending-checked", str(notes), "--version-code", "20")
    assert code == 0, lines
    assert "review=not-sent" in lines[-1]
    assert kinds(fake.calls, "commit")[-1] == ("commit", True)
    rel = fake.track_body["releases"][1]
    assert rel["releaseNotes"] == [{"language": "en-GB", "text": "• New"},
                                   {"language": "fr-FR", "text": "• Nouveau"}]
    assert "releaseNotes" not in fake.track_body["releases"][0]


def test_notes_length_limit(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))
    notes = tmp_path / "notes.txt"
    notes.write_text("<en-GB>%s</en-GB>" % ("x" * 501))
    code, lines = run(root, capsys, "notes", "--pending-checked", str(notes))
    assert code == 1 and "501/500" in lines[0]
    assert not fake.calls


def test_draft_probe_refused_before_uploads(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))
    real_commit = fake.commit

    def commit(edit, not_sent_for_review=False):
        if not_sent_for_review:
            raise fplay.ApiError(400, "Changes are sent for review automatically. The query parameter "
                                      "changesNotSentForReview must not be set.")
        real_commit(edit, not_sent_for_review)

    fake.commit = commit
    code, lines = run(root, capsys, "push", "--pending-checked")  # draft is the default
    assert code == 1
    assert any("draft refused" in l and "--submit" in l for l in lines)
    assert "stage=draft-probe" in lines[-1]
    assert not kinds(fake.calls, "upload") and not kinds(fake.calls, "listing")
    code, lines = run(root, capsys, "push", "--pending-checked", "--submit")
    assert code == 0, lines
    assert "review=sent" in lines[-1]


def test_draft_probe_ok_then_push(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))
    code, lines = run(root, capsys, "push", "--pending-checked")
    assert code == 0, lines
    assert "review=not-sent" in lines[-1]
    assert kinds(fake.calls, "commit") == [("commit", True), ("commit", True)]  # probe + real commit


def test_submit_sends_for_review_without_probe(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))
    code, lines = run(root, capsys, "push", "--pending-checked", "--submit")
    assert code == 0, lines
    assert "review=sent" in lines[-1]
    assert kinds(fake.calls, "commit") == [("commit", False)]


def test_legacy_draft_flag_still_saves_a_draft(tmp_path, capsys, fake):
    root = make_app(tmp_path, locales=("en-GB",))
    code, lines = run(root, capsys, "push", "--pending-checked", "--changes-not-sent-for-review")
    assert code == 0, lines
    assert "review=not-sent" in lines[-1]
    code, lines = run(root, capsys, "push", "--pending-checked", "--submit", "--changes-not-sent-for-review")
    assert code == 2 and "exclude each other" in lines[0]


@pytest.mark.parametrize("cmd", [("push",), ("push", "--submit"), ("notes", "notes.txt")])
def test_pending_check_before_any_edit(tmp_path, capsys, fake, cmd):
    root = make_app(tmp_path, shots=0)
    code, lines = run(root, capsys, *cmd)
    assert code == 2 and "--pending-checked" in lines[0]
    assert not fake.calls


@pytest.mark.parametrize("draft", [True, False])
def test_every_commit_protects_active_review(draft):
    from unittest.mock import Mock
    client = fplay.PlayClient.__new__(fplay.PlayClient)
    client.edits, client.pkg, client._x = Mock(), "com.example.app", Mock()
    client.commit("example", draft)
    kwargs = client.edits.commit.call_args.kwargs
    assert kwargs["changesInReviewBehavior"] == "ERROR_IF_IN_REVIEW"
    assert kwargs.get("changesNotSentForReview", False) is draft


def test_local_edit_lock_covers_pull_diff_and_releases_on_exit(tmp_path, capsys, fake):
    root = make_app(tmp_path, shots=0)
    with fplay.edit_lock("com.example.app", "sa@example"):
        for cmd in ("pull", "diff"):
            code, lines = run(root, capsys, cmd)
            assert code == 3 and "another fplay" in lines[0]
        assert not fake.calls
        with fplay.edit_lock("com.example.other", "sa@example"):
            pass
    assert run(root, capsys, "diff")[0] == 0


def test_notes_preserve_unselected_languages(tmp_path, capsys, fake):
    root = make_app(tmp_path, shots=0)
    en = {"language": "en-GB", "text": "Original"}
    fake.track_body = {"releases": [{"versionCodes": ["20"], "releaseNotes": [
        en, {"language": "fr-FR", "text": "Ancien"}]}]}
    notes = tmp_path / "notes.txt"
    notes.write_text("<fr-FR>Nouveau</fr-FR><en-GB>Changed</en-GB><it-IT>Nuovo</it-IT>")
    code, lines = run(root, capsys, "notes", str(notes), "--pending-checked", "--locales", "fr-FR,it-IT")
    assert code == 0, lines
    assert fake.track_body["releases"][0]["releaseNotes"] == [
        en, {"language": "fr-FR", "text": "Nouveau"}, {"language": "it-IT", "text": "Nuovo"}]
