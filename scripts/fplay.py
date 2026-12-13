#!/usr/bin/env python3
"""fplay: push a Google Play store listing (text, screenshots, feature graphic,
release notes) through the Google Play Developer API, in one edit for every
language. Replaces clicking through Play Console.

Every subcommand prints problem lines (`ERR <cmd> ...`; `WARN <cmd> ...` with
-v, otherwise counted), the changes it found or made, and one final line
`FPLAY <cmd> ok|fail key=value ...`.
Exit codes: 0 ok, 1 problems, 2 usage/config, 3 credentials/access.

Commands:
  check   offline: text limits, metadata-policy lint, image count/format/size/
          dimensions, screenshot eligibility (no API call)
  diff    read-only: local listing vs the live one, per language and image set
  push    check + diff, then upload what differs and commit the edit as a draft
  pull    write the live listing to <work_dir>/live/<locale>.txt (+ images.json)
  notes   set release notes (<xx-YY>...</xx-YY> blocks) on a track's release

push and notes require --pending-checked after inspecting Publishing overview
unless using --validate-only. They save a draft unless --submit is
given. An app that sends every change for review refuses drafts: they fail
before uploading anything, and only --submit (a review submission) goes through.

Config: play_listing.yaml at the app root (override with --config).

    package: com.example.app                         # applicationId
    listing: docs/play-store/listing-{locale}-aso.txt
        # a text file with sections "APP NAME (max 30)", "SHORT DESCRIPTION
        # (max 80)", "FULL DESCRIPTION (max 4000)", optional "VIDEO" (the
        # "(max N)" suffix is optional), or a directory holding title.txt,
        # short_description.txt, full_description.txt, video.txt.
        # A missing section leaves that field as it is live.
    images: docs/play-store/store-assets/{locale}    # optional
    image_dirs:                                      # optional; these are the defaults
      phone: phoneScreenshots                        # <images>/phone/*.png|jpg, name order
      tablet7: sevenInchScreenshots
      tablet10: tenInchScreenshots
    feature_graphic: feature_graphic.png             # in <images>; null to skip
    icon: null                                       # e.g. icon.png (512x512) per locale
    locales: [en-GB, de-DE]                          # optional; default: every listing file
    key: ~/.config/flutterforge/play-service-account.json   # optional
    work_dir: build/play_listing                     # optional

A missing image folder (or feature graphic) leaves that set as it is live;
fplay never deletes a language or an image set you have no local files for.
Image sets are compared by SHA-256 in order, so unchanged sets are skipped.

Key: --key, else $FPLAY_KEY, else `key:`, else the default path above. It is a
Google Cloud service-account JSON key; the account must be invited in Play
Console (Users and permissions) with "Manage store presence" on the app, plus
"Release to production..." for `notes`. Keys inside the app root are refused.
"""

import argparse
import contextlib
import fcntl
import hashlib
import json
import os
import re
import sys
import threading
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

try:
    import yaml
    from PIL import Image
except ImportError as _exc:  # pragma: no cover
    print("fplay: missing dependency (%s); run via scripts/fplay.sh" % _exc, file=sys.stderr)
    sys.exit(2)

SCOPE = "https://www.googleapis.com/auth/androidpublisher"
DEFAULT_KEY = "~/.config/flutterforge/play-service-account.json"
CONFIG_NAME = "play_listing.yaml"

TEXT_FIELDS = ("title", "shortDescription", "fullDescription", "video")
LIMITS = {"title": 30, "shortDescription": 80, "fullDescription": 4000}
NOTES_LIMIT = 500
HEADINGS = {
    "APP NAME": "title",
    "TITLE": "title",
    "SHORT DESCRIPTION": "shortDescription",
    "FULL DESCRIPTION": "fullDescription",
    "PROMO VIDEO": "video",
    "VIDEO": "video",
}
HEADING_RE = re.compile(
    r"^(APP NAME|TITLE|SHORT DESCRIPTION|FULL DESCRIPTION|PROMO VIDEO|VIDEO)\s*(\([^)]*\))?\s*$")
SECTION_NAMES = {"title": "APP NAME (max 30)", "shortDescription": "SHORT DESCRIPTION (max 80)",
                 "fullDescription": "FULL DESCRIPTION (max 4000)", "video": "VIDEO"}
DIR_FILES = {"title": "title.txt", "shortDescription": "short_description.txt",
             "fullDescription": "full_description.txt", "video": "video.txt"}

SCREENSHOT_TYPES = ("phoneScreenshots", "sevenInchScreenshots", "tenInchScreenshots",
                    "tvScreenshots", "wearScreenshots")
SINGLE_TYPES = ("featureGraphic", "icon")
DEFAULT_IMAGE_DIRS = {"phone": "phoneScreenshots", "tablet7": "sevenInchScreenshots",
                      "tablet10": "tenInchScreenshots"}
LABEL = {"phoneScreenshots": "phone", "sevenInchScreenshots": "tablet7",
         "tenInchScreenshots": "tablet10", "tvScreenshots": "tv", "wearScreenshots": "wear",
         "featureGraphic": "feature", "icon": "icon"}
IMAGE_EXTS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
MAX_SCREENSHOTS = 8
MAX_SIDE_RATIO = 2.3   # phone/tablet screenshots: long side <= 2.3 x short side
ELIGIBLE_MIN = 1080    # recommendation eligibility: 9:16 or 16:9, short side >= 1080
ELIGIBLE_APPS, ELIGIBLE_GAMES = 4, 3
MB = 1024 * 1024

# Metadata policy lint (title and short description). Emoji, symbols and repeated
# punctuation are language-agnostic; the word lists cover English and French only.
ALLOWED_SYMBOLS = set("\u00a9\u00ae\u2122\u00b0")   # (c) (R) TM, degree sign (n\u00b0)
EMOTICON_RE = re.compile(r"(?<!\w)[:;=]-?[()DPp\]\[|](?!\w)|\^_\^|T_T|>_<|\bo_O\b|\bO_o\b")
REPEATED_RE = re.compile(r"([^\w\s])\1+|[!?]{2,}|\u2026")
CAPS_RE = re.compile(r"\b[^\W\d_]{4,}\b")
PROMO_RE = re.compile(
    r"(?<![\w#])(#\s?1\b|best|top|new|free|sale|discount|popular|million downloads|app of the year"
    r"|editor'?s choice|meilleure?s?|nouveau|nouvelle|gratuite?s?|promo|soldes|r\u00e9duction"
    r"|populaire|n\u00b0\s?1)(?!\w)", re.IGNORECASE)
CTA_RE = re.compile(
    r"\b(download|install|play|try|get it|t\u00e9l\u00e9charge[rz]?|installe[rz]?|essaye[rz]?|joue[rz]?)"
    r"\s+(now|today|maintenant|d\u00e8s maintenant|vite)\b", re.IGNORECASE)
LOCALE_RE = r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*"
CONFIG_KEYS = {"package", "listing", "images", "image_dirs", "feature_graphic", "icon",
               "locales", "key", "work_dir"}


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #

class Out:
    """Problem lines, change lines and one summary line (thread-safe)."""

    def __init__(self, cmd, verbose=False):
        self.cmd = cmd
        self.verbose = verbose
        self.errors = 0
        self.warnings = 0
        self._lock = threading.Lock()

    def err(self, detail):
        with self._lock:
            self.errors += 1
            print("ERR %s %s" % (self.cmd, detail), flush=True)

    def warn(self, detail):
        with self._lock:
            self.warnings += 1
            if self.verbose:
                print("WARN %s %s" % (self.cmd, detail), flush=True)

    def line(self, text):
        with self._lock:
            print(text, flush=True)

    def summary(self, ok=None, code=None, **kv):
        if ok is None:
            ok = self.errors == 0
        parts = ["FPLAY", self.cmd, "ok" if ok else "fail"]
        parts += ["%s=%s" % (k, v) for k, v in kv.items()]
        if self.warnings and not self.verbose:
            parts.append("warnings=%d(-v)" % self.warnings)
        print(" ".join(parts), flush=True)
        if code is not None:
            return code
        return 0 if ok else 1


class ConfigError(Exception):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


class AccessError(Exception):
    """No usable credentials (exit 3)."""


class ApiError(Exception):
    def __init__(self, status, message):
        super().__init__("%s %s" % (status, message))
        self.status = status
        self.message = message


# --------------------------------------------------------------------------- #
# Config and local listing
# --------------------------------------------------------------------------- #

def _pattern_regex(pattern):
    head, _, tail = pattern.partition("{locale}")
    return re.compile("^" + re.escape(head) + "(?P<loc>" + LOCALE_RE + ")" + re.escape(tail) + "$")


class Cfg:
    def __init__(self, root, path):
        self.root = Path(root)
        self.path = Path(path)
        if not self.path.is_file():
            raise ConfigError(["config %s not found (format: header of scripts/fplay.py)" % self.path])
        try:
            data = yaml.safe_load(self.path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise ConfigError(["config %s: %s" % (self.path.name, exc)])
        if not isinstance(data, dict):
            raise ConfigError(["config %s: not a mapping" % self.path.name])
        problems = []
        for key in sorted(set(data) - CONFIG_KEYS):
            problems.append("config unknown key: %s" % key)
        self.package = data.get("package")
        if not isinstance(self.package, str) or not re.match(r"^[A-Za-z]\w*(\.[A-Za-z]\w*)+$", self.package):
            problems.append("config package: expected an applicationId like com.example.app")
        self.listing = data.get("listing")
        if not isinstance(self.listing, str) or "{locale}" not in self.listing:
            problems.append("config listing: expected a path containing {locale}")
        self.images = data.get("images")
        if self.images is not None and (not isinstance(self.images, str) or "{locale}" not in self.images):
            problems.append("config images: expected a path containing {locale}")
        dirs = data.get("image_dirs")
        self.image_dirs = dict(DEFAULT_IMAGE_DIRS)
        if dirs is not None:
            if not isinstance(dirs, dict):
                problems.append("config image_dirs: expected a mapping folder -> image type")
            else:
                self.image_dirs = {}
                for folder, kind in dirs.items():
                    if kind not in SCREENSHOT_TYPES:
                        problems.append("config image_dirs.%s: %s is not one of %s"
                                        % (folder, kind, ", ".join(SCREENSHOT_TYPES)))
                    self.image_dirs[str(folder)] = kind
                if len(set(self.image_dirs.values())) != len(self.image_dirs):
                    problems.append("config image_dirs: two folders map to the same image type")
        self.singles = {"featureGraphic": data.get("feature_graphic", "feature_graphic.png"),
                        "icon": data.get("icon")}
        for kind, name in self.singles.items():
            if name is not None and not isinstance(name, str):
                problems.append("config %s: expected a file name or null"
                                % ("feature_graphic" if kind == "featureGraphic" else kind))
        self.key = data.get("key")
        self.work_dir = self.root / (data.get("work_dir") or "build/play_listing")
        locales = data.get("locales")
        if locales is not None and (not isinstance(locales, list)
                                    or not all(isinstance(x, str) for x in locales)):
            problems.append("config locales: expected a list of Play language codes")
            locales = None
        if problems:
            raise ConfigError(problems)
        self.locales = list(locales) if locales else self.discover()
        if not self.locales:
            raise ConfigError(["config listing: no file matches %s" % self.listing])

    def listing_path(self, locale):
        return self.root / self.listing.replace("{locale}", locale)

    def images_path(self, locale):
        return self.root / self.images.replace("{locale}", locale) if self.images else None

    def discover(self):
        rx = _pattern_regex(self.listing)
        found = set()
        for p in self.root.glob(self.listing.replace("{locale}", "*")):
            m = rx.match(p.relative_to(self.root).as_posix())
            if m:
                found.add(m.group("loc"))
        return sorted(found)


def parse_listing_text(text):
    """Sections of a listing text file -> {field: value}. A heading counts once
    per field, so a later 'TITLE' line inside the description stays text."""
    fields, cur, buf = {}, None, []

    def flush():
        if cur is not None:
            fields[cur] = "\n".join(buf).strip()

    for raw in text.replace("\r\n", "\n").split("\n"):
        m = HEADING_RE.match(raw.strip())
        if m and HEADINGS[m.group(1)] not in fields and HEADINGS[m.group(1)] != cur:
            flush()
            cur, buf = HEADINGS[m.group(1)], []
            continue
        if cur is not None:
            buf.append(raw.rstrip())
    flush()
    return fields


def render_listing_text(listing):
    parts = []
    for field in TEXT_FIELDS:
        value = (listing.get(field) or "").strip()
        if field == "video" and not value:
            continue
        parts.append("%s\n%s\n" % (SECTION_NAMES[field], value))
    return "\n".join(parts)


def read_listing(path):
    if path.is_dir():
        fields = {}
        for field, name in DIR_FILES.items():
            f = path / name
            if f.is_file():
                fields[field] = f.read_text(encoding="utf-8").replace("\r\n", "\n").strip()
        return fields
    if path.is_file():
        return parse_listing_text(path.read_text(encoding="utf-8"))
    return None


class Local:
    def __init__(self, locale, text_path, text, sets, problems):
        self.locale = locale
        self.text_path = text_path
        self.text = text            # None when no listing file
        self.sets = sets            # {image type: [Path]} (singles: one file)
        self.problems = problems


def load_local(cfg, locale):
    problems = []
    text_path = cfg.listing_path(locale)
    text = read_listing(text_path)
    sets = {}
    d = cfg.images_path(locale)
    if d is not None and d.is_dir():
        for folder, kind in cfg.image_dirs.items():
            sub = d / folder
            if not sub.is_dir():
                continue
            files = sorted(f for f in sub.iterdir()
                           if f.suffix.lower() in IMAGE_EXTS and not f.name.startswith("."))
            others = [f.name for f in sub.iterdir() if f.is_file() and f.suffix.lower() not in IMAGE_EXTS
                      and not f.name.startswith(".")]
            if others:
                problems.append("%s/%s: ignored non-image files %s" % (locale, folder, ",".join(sorted(others))))
            if files:
                sets[kind] = files
        for kind, name in cfg.singles.items():
            if name and (d / name).is_file():
                sets[kind] = [d / name]
    return Local(locale, text_path, text, sets, problems)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _has_alpha(img):
    return img.mode in ("RGBA", "LA", "PA") or (img.mode == "P" and "transparency" in img.info)


def check_image(kind, path):
    """Problems for one image against Play's upload rules (empty list = ok)."""
    problems = []
    ext = path.suffix.lower()
    size = path.stat().st_size
    try:
        with Image.open(path) as img:
            w, h = img.size
            fmt = img.format
            alpha = _has_alpha(img)
    except Exception as exc:  # noqa: BLE001 - any unreadable file is a problem line
        return ["unreadable image (%s)" % exc]
    if fmt not in ("PNG", "JPEG"):
        problems.append("format %s (PNG or JPEG only)" % fmt)
    elif (fmt == "PNG") != (ext == ".png"):
        problems.append("%s content in a %s file" % (fmt, ext))
    if kind == "icon":
        if (w, h) != (512, 512):
            problems.append("icon is %dx%d (512x512)" % (w, h))
        if fmt != "PNG":
            problems.append("icon must be PNG")
        if size > 1 * MB:
            problems.append("icon is %.1f MB (max 1 MB)" % (size / MB))
        return problems
    if alpha:
        problems.append("has an alpha channel (Play wants 24-bit PNG or JPEG)")
    if kind == "featureGraphic":
        if (w, h) != (1024, 500):
            problems.append("feature graphic is %dx%d (1024x500)" % (w, h))
        if size > 15 * MB:
            problems.append("feature graphic is %.1f MB (max 15 MB)" % (size / MB))
        return problems
    if min(w, h) < 320 or max(w, h) > 3840:
        problems.append("%dx%d outside 320..3840 px" % (w, h))
    if max(w, h) > MAX_SIDE_RATIO * min(w, h):
        problems.append("%dx%d longer side more than %.1f times the shorter" % (w, h, MAX_SIDE_RATIO))
    if size > 8 * MB:
        problems.append("%.1f MB (max 8 MB)" % (size / MB))
    return problems


def _symbols(text):
    """Emoji and pictographic symbols (Unicode category So), minus (c) (R) TM."""
    return sorted({c for c in text if unicodedata.category(c) == "So" and c not in ALLOWED_SYMBOLS})


def lint_metadata(field, value):
    """Metadata-policy problems as (level, text); level 'err' or 'warn'.

    Title: emoji, emoticons and repeated special characters are policy violations
    (err); ALL CAPS and ranking/price/promo wording need a human look (warn: a brand
    may be all caps). Short description: the same items plus calls to action, all
    warnings (Google lists them as strongly recommended)."""
    if field not in ("title", "shortDescription") or not value:
        return []
    hard = "err" if field == "title" else "warn"
    found = []
    syms = _symbols(value)
    if syms:
        found.append((hard, "emoji/symbols %s" % " ".join(syms)))
    emo = EMOTICON_RE.search(value)
    if emo:
        found.append((hard, "emoticon %r" % emo.group(0)))
    rep_ = REPEATED_RE.search(value)
    if rep_:
        found.append((hard, "repeated special characters %r" % rep_.group(0)))
    caps = [w for w in CAPS_RE.findall(value) if w.isupper()]
    if caps:
        found.append(("warn", "ALL CAPS %s (only if it is the brand name)" % ",".join(caps)))
    promo = sorted({m.group(0).lower() for m in PROMO_RE.finditer(value)})
    if promo:
        found.append(("warn", "ranking/price/promo wording %s" % ",".join(promo)))
    if field == "shortDescription":
        cta = CTA_RE.search(value)
        if cta:
            found.append(("warn", "call to action %r" % cta.group(0)))
        if "\n" in value:
            found.append(("warn", "line break"))
    return found


def eligible_screenshot(path):
    """True when a phone screenshot counts toward recommendation eligibility."""
    try:
        with Image.open(path) as img:
            w, h = img.size
    except Exception:  # noqa: BLE001 - check_image reports unreadable files
        return False
    return min(w, h) >= ELIGIBLE_MIN and (w * 16 == h * 9 or w * 9 == h * 16)


def check_local(local, out):
    """Validate one locale's local files; returns the number of errors added."""
    before = out.errors
    loc = local.locale
    for pr in local.problems:
        out.warn(pr)
    if local.text is None:
        out.err("%s no listing at %s" % (loc, local.text_path))
    else:
        for field, limit in LIMITS.items():
            value = local.text.get(field)
            if value is None:
                out.warn("%s %s: no section, live value kept" % (loc, field))
                continue
            if not value:
                out.err("%s %s: empty" % (loc, field))
            elif len(value) > limit:
                out.err("%s %s: %d/%d characters" % (loc, field, len(value), limit))
            for level, problem in lint_metadata(field, value):
                (out.err if level == "err" else out.warn)("%s %s: %s" % (loc, field, problem))
        video = local.text.get("video")
        if video and not re.match(r"^https?://", video):
            out.err("%s video: not a URL: %s" % (loc, video))
    for kind, files in local.sets.items():
        if kind in SCREENSHOT_TYPES and len(files) > MAX_SCREENSHOTS:
            out.err("%s %s: %d screenshots (max %d)" % (loc, LABEL[kind], len(files), MAX_SCREENSHOTS))
        if kind == "phoneScreenshots" and len(files) < 2:
            out.warn("%s phone: %d screenshot (Play needs 2 to publish)" % (loc, len(files)))
        if kind == "phoneScreenshots" and files:
            good = sum(1 for f in files if eligible_screenshot(f))
            if good < ELIGIBLE_APPS:
                out.warn("%s phone: %d of %d screenshots are 9:16 or 16:9 at %d px or more "
                         "(recommendation formats need %d for apps, %d for games)"
                         % (loc, good, len(files), ELIGIBLE_MIN, ELIGIBLE_APPS, ELIGIBLE_GAMES))
        for f in files:
            for pr in check_image(kind, f):
                out.err("%s %s %s: %s" % (loc, LABEL[kind], f.name, pr))
    return out.errors - before


# --------------------------------------------------------------------------- #
# Play API
# --------------------------------------------------------------------------- #

class PlayClient:
    """Thin wrapper over androidpublisher v3 edits (one per thread)."""

    def __init__(self, creds, package):
        from googleapiclient.discovery import build
        self.pkg = package
        self.edits = build("androidpublisher", "v3", credentials=creds, cache_discovery=False).edits()

    @staticmethod
    def _x(request):
        from googleapiclient.errors import HttpError
        try:
            return request.execute(num_retries=3)
        except HttpError as exc:
            message = str(exc)
            try:
                message = json.loads(exc.content.decode("utf-8"))["error"]["message"]
            except Exception:  # noqa: BLE001 - keep str(exc)
                pass
            raise ApiError(int(exc.resp.status), message) from None

    def insert_edit(self):
        return self._x(self.edits.insert(packageName=self.pkg, body={}))["id"]

    def delete_edit(self, edit):
        self._x(self.edits.delete(packageName=self.pkg, editId=edit))

    def listings(self, edit):
        res = self._x(self.edits.listings().list(packageName=self.pkg, editId=edit))
        return res.get("listings", [])

    def update_listing(self, edit, language, body):
        self._x(self.edits.listings().update(packageName=self.pkg, editId=edit,
                                             language=language, body=body))

    def images(self, edit, language, kind):
        res = self._x(self.edits.images().list(packageName=self.pkg, editId=edit,
                                               language=language, imageType=kind))
        return res.get("images", [])

    def delete_images(self, edit, language, kind):
        self._x(self.edits.images().deleteall(packageName=self.pkg, editId=edit,
                                              language=language, imageType=kind))

    def upload_image(self, edit, language, kind, path):
        from googleapiclient.http import MediaFileUpload
        media = MediaFileUpload(str(path), mimetype=IMAGE_EXTS[path.suffix.lower()], resumable=False)
        self._x(self.edits.images().upload(packageName=self.pkg, editId=edit, language=language,
                                           imageType=kind, media_body=media))

    def track(self, edit, track):
        return self._x(self.edits.tracks().get(packageName=self.pkg, editId=edit, track=track))

    def update_track(self, edit, track, body):
        self._x(self.edits.tracks().update(packageName=self.pkg, editId=edit, track=track, body=body))

    def validate(self, edit):
        self._x(self.edits.validate(packageName=self.pkg, editId=edit))

    def commit(self, edit, not_sent_for_review=False):
        kw = {"changesInReviewBehavior": "ERROR_IF_IN_REVIEW"}
        if not_sent_for_review:
            kw["changesNotSentForReview"] = True
        self._x(self.edits.commit(packageName=self.pkg, editId=edit, **kw))


def resolve_key(cfg, key_opt):
    raw = key_opt or os.environ.get("FPLAY_KEY") or cfg.key or DEFAULT_KEY
    key = Path(os.path.expanduser(raw))
    if not key.is_absolute():
        key = (cfg.root / key)
    key = key.resolve()
    if not key.is_file():
        raise AccessError("no service-account key at %s (setup: play-store-aso skill, "
                          "'Play Developer API')" % key)
    root = cfg.root.resolve()
    if key == root or root in key.parents:
        raise AccessError("key %s is inside the app root; move it outside the repository" % key)
    return key


def make_client_factory(cfg, args):
    """-> (factory, service-account email). Raises AccessError."""
    key = resolve_key(cfg, args.key)
    try:
        info = json.loads(key.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise AccessError("key %s is not a JSON file (%s)" % (key, exc))
    if info.get("type") != "service_account":
        raise AccessError("key %s is not a service-account key" % key)
    from google.oauth2 import service_account
    creds = service_account.Credentials.from_service_account_info(info, scopes=[SCOPE])
    return (lambda: PlayClient(creds, cfg.package)), info.get("client_email", "?")


def run_parallel(factory, items, fn, jobs):
    """fn(client, item) over items on `jobs` threads, one client per thread."""
    tl = threading.local()

    def work(item):
        client = getattr(tl, "client", None)
        if client is None:
            client = tl.client = factory()
        return fn(client, item)

    if jobs <= 1 or len(items) <= 1:
        return [work(i) for i in items]
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        return list(ex.map(work, items))


@contextlib.contextmanager
def edit_lock(package, email):
    """Keep local fplay sessions from invalidating one another, even across checkouts."""
    directory = Path.home() / ".cache/flutterforge/play-locks"
    key = hashlib.sha256(f"{package}/{email.lower()}".encode()).hexdigest()
    try:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        handle = (directory / (key + ".lock")).open("a")
    except OSError as exc:
        raise AccessError(f"cannot open Play lock: {exc}") from exc
    with handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise AccessError(f"another fplay operation is active for {package} / {email}. Retry later") from exc
        yield


@contextlib.contextmanager
def open_edit(client):
    edit = client.insert_edit()
    state = {"open": True}
    try:
        yield edit, state
    finally:
        if state["open"]:
            with contextlib.suppress(Exception):
                client.delete_edit(edit)


def api_hint(exc, ctx):
    msg = exc.message
    if exc.status in (401, 403):
        return ("%s (give %s access to %s in Play Console > Users and permissions: "
                "Manage store presence; and enable the Google Play Android Developer API "
                "in the key's Cloud project)" % (msg, ctx.email, ctx.cfg.package))
    if "changesNotSentForReview" in msg and "must not be set" in msg:
        return msg + (" (this app sends every change for review: only --submit goes through, "
                      "and it needs the owner's approval of the submission)")
    if "changesNotSentForReview" in msg:
        return msg + (" (rerun without --submit to save a draft, then send it from Play Console > "
                      "Publishing overview)")
    if exc.status == 404:
        return "%s (is %s the right package, and is the app created in Play Console?)" % (msg, ctx.cfg.package)
    return msg


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

class Ctx:
    def __init__(self, cfg, args, out, locales):
        self.cfg = cfg
        self.args = args
        self.out = out
        self.locales = locales
        self.factory = None
        self.email = "?"
        self.resources = contextlib.ExitStack()

    def connect(self):
        self.factory, self.email = make_client_factory(self.cfg, self.args)
        self.resources.enter_context(edit_lock(self.cfg.package, self.email))
        return self.factory()


def _norm(value):
    return (value or "").replace("\r\n", "\n").strip()


def snapshot(ctx, client, edit, locales, kinds_for):
    """Live listings and image hashes for `locales` -> (listings, images)."""
    listings = {item.get("language"): item for item in client.listings(edit)}
    tasks = [(loc, kind) for loc in locales if loc in listings for kind in kinds_for(loc)]
    found = run_parallel(ctx.factory, tasks,
                         lambda c, t: c.images(edit, t[0], t[1]), ctx.args.jobs)
    images = {t: imgs for t, imgs in zip(tasks, found)}
    return listings, images


def make_plan(locals_, listings, images, args):
    plan = []
    for local in locals_:
        loc = local.locale
        live = listings.get(loc)
        item = {"locale": loc, "new": live is None, "text": [], "body": None, "images": []}
        if local.text is not None and not args.images_only:
            changed = [f for f in TEXT_FIELDS
                       if f in local.text and _norm(local.text[f]) != _norm((live or {}).get(f))]
            if changed:
                body = {"language": loc}
                for f in TEXT_FIELDS:
                    value = local.text[f] if f in local.text else (live or {}).get(f)
                    if value is not None:
                        body[f] = _norm(value)
                item["text"], item["body"] = changed, body
        if not args.text_only:
            for kind, files in local.sets.items():
                remote = [i.get("sha256") for i in images.get((loc, kind), [])]
                if args.force_images or [sha256(f) for f in files] != remote:
                    item["images"].append((kind, files, len(remote)))
        if item["text"] or item["images"]:
            plan.append(item)
    return plan


def print_plan(out, plan):
    texts = imgs = 0
    for item in plan:
        loc = item["locale"]
        if item["new"]:
            out.line("NEW %s listing" % loc)
        if item["text"]:
            texts += 1
            out.line("TEXT %s %s" % (loc, ",".join(item["text"])))
        for kind, files, live in item["images"]:
            imgs += 1
            out.line("IMAGES %s %s %d (live %d)" % (loc, LABEL[kind], len(files), live))
    return texts, imgs


def _write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _locals(ctx):
    return [load_local(ctx.cfg, loc) for loc in ctx.locales]


def _types_for(locals_):
    by = {l.locale: list(l.sets) for l in locals_}
    return lambda loc: by.get(loc, [])


def _new_listing_problems(out, plan):
    for item in plan:
        if item["new"] and item["body"] is not None:
            missing = [f for f in LIMITS if not item["body"].get(f)]
            if missing:
                out.err("%s is not live yet and needs %s" % (item["locale"], ",".join(missing)))
        elif item["new"] and item["images"]:
            out.err("%s is not live yet: push its text before its images" % item["locale"])


def cmd_check(ctx):
    locals_ = _locals(ctx)
    images = 0
    for local in locals_:
        check_local(local, ctx.out)
        images += sum(len(f) for f in local.sets.values())
    return ctx.out.summary(locales=len(locals_), images=images)


def _diff(ctx, client, edit, locals_):
    listings, images = snapshot(ctx, client, edit, ctx.locales, _types_for(locals_))
    plan = make_plan(locals_, listings, images, ctx.args)
    texts, imgs = print_plan(ctx.out, plan)
    if not ctx.args.locales:
        for loc in sorted(set(listings) - set(ctx.locales)):
            ctx.out.line("LIVE-ONLY %s (left as it is)" % loc)
    _write_json(ctx.cfg.work_dir / "plan.json", [
        {"locale": i["locale"], "new": i["new"], "text": i["text"],
         "images": [{"type": k, "files": [str(f) for f in fs], "live": n} for k, fs, n in i["images"]]}
        for i in plan])
    return plan, texts, imgs


def cmd_diff(ctx):
    locals_ = _locals(ctx)
    client = ctx.connect()
    with open_edit(client) as (edit, _state):
        plan, texts, imgs = _diff(ctx, client, edit, locals_)
    _new_listing_problems(ctx.out, plan)
    return ctx.out.summary(locales=len(locals_), changed=len(plan), text=texts, image_sets=imgs)


def probe_draft_mode(client, out):
    """Commit an empty edit with changesNotSentForReview before any upload: apps
    that send changes for review automatically refuse it, and finding out at the
    final commit wastes every upload. Returns False (with an ERR) when refused."""
    edit = client.insert_edit()
    try:
        client.commit(edit, True)
    except ApiError as exc:
        with contextlib.suppress(Exception):
            client.delete_edit(edit)
        if "must not be set" in exc.message:
            out.err("draft refused: this app sends every change for review, so nothing was uploaded. "
                    "Rerun with --submit only after the owner approves submitting for review")
            return False
        raise
    return True


def cmd_push(ctx):
    out, args = ctx.out, ctx.args
    locals_ = _locals(ctx)
    for local in locals_:
        check_local(local, out)
    if out.errors:
        return out.summary(stage="check")
    client = ctx.connect()
    if not args.submit and not args.validate_only and not probe_draft_mode(client, out):
        return out.summary(stage="draft-probe")
    with open_edit(client) as (edit, state):
        plan, texts, imgs = _diff(ctx, client, edit, locals_)
        _new_listing_problems(out, plan)
        if out.errors:
            return out.summary(stage="plan")
        if not plan:
            return out.summary(changed=0, note="nothing-to-push")
        for item in plan:
            if item["body"] is not None:
                client.update_listing(edit, item["locale"], item["body"])
        uploads = [(item["locale"], kind, files) for item in plan for kind, files, _ in item["images"]]

        def replace(c, task):
            loc, kind, files = task
            c.delete_images(edit, loc, kind)
            for f in files:
                c.upload_image(edit, loc, kind, f)
            out.line("UPLOADED %s %s %d" % (loc, LABEL[kind], len(files)))

        run_parallel(ctx.factory, uploads, replace, args.jobs)
        client.validate(edit)
        if args.validate_only:
            return out.summary(changed=len(plan), text=texts, image_sets=imgs, committed="no(validate-only)")
        client.commit(edit, not args.submit)
        state["open"] = False
    return out.summary(changed=len(plan), text=texts, image_sets=imgs, committed="yes",
                       review="sent" if args.submit else "not-sent")


def cmd_pull(ctx):
    dest = Path(ctx.args.out) if ctx.args.out else ctx.cfg.work_dir / "live"
    kinds = list(dict.fromkeys(list(ctx.cfg.image_dirs.values()) + list(SINGLE_TYPES)))
    client = ctx.connect()
    with open_edit(client) as (edit, _state):
        live = [item.get("language") for item in client.listings(edit)]
        wanted = [l for l in live if not ctx.args.locales or l in ctx.locales]
        listings, images = snapshot(ctx, client, edit, wanted, lambda _l: kinds)
    dest.mkdir(parents=True, exist_ok=True)
    report = {}
    for loc in wanted:
        (dest / ("%s.txt" % loc)).write_text(render_listing_text(listings[loc]), encoding="utf-8")
        report[loc] = {LABEL[k]: [{"sha256": i.get("sha256"), "url": i.get("url")}
                                  for i in images.get((loc, k), [])] for k in kinds}
    _write_json(dest / "images.json", report)
    return ctx.out.summary(locales=len(wanted), dir=dest)


NOTES_RE = re.compile(r"<(" + LOCALE_RE + r")>(.*?)</\1>", re.S)


def parse_notes(text):
    return [(m.group(1), m.group(2).strip()) for m in NOTES_RE.finditer(text)]


def cmd_notes(ctx):
    out, args = ctx.out, ctx.args
    path = Path(args.file)
    if not path.is_file():
        out.err("no notes file %s" % path)
        return out.summary(code=2)
    notes = parse_notes(path.read_text(encoding="utf-8"))
    if args.locales:
        notes = [(l, t) for l, t in notes if l in ctx.locales]
    if not notes:
        out.err("no <xx-YY>...</xx-YY> blocks in %s" % path)
    if len(dict(notes)) != len(notes):
        out.err("duplicate release note language")
    for loc, text in notes:
        if not text:
            out.err("%s notes: empty" % loc)
        elif len(text) > NOTES_LIMIT:
            out.err("%s notes: %d/%d characters" % (loc, len(text), NOTES_LIMIT))
    if out.errors:
        return out.summary(stage="check")
    client = ctx.connect()
    if not args.submit and not args.validate_only and not probe_draft_mode(client, out):
        return out.summary(stage="draft-probe")
    with open_edit(client) as (edit, state):
        track = client.track(edit, args.track)
        releases = track.get("releases", [])
        if args.version_code is not None:
            target = [r for r in releases if str(args.version_code) in (r.get("versionCodes") or [])]
        else:
            target = releases if len(releases) == 1 else []
        if len(target) != 1:
            codes = ["%s:%s" % (r.get("status"), ",".join(r.get("versionCodes") or [])) for r in releases]
            out.err("track %s: pick one release with --version-code (releases: %s)"
                    % (args.track, "; ".join(codes) or "none"))
            return out.summary(stage="track")
        existing = {n["language"]: n for n in target[0].get("releaseNotes") or []}
        existing.update({lang: {"language": lang, "text": text} for lang, text in notes})
        target[0]["releaseNotes"] = list(existing.values())
        client.update_track(edit, args.track, track)
        client.validate(edit)
        if args.validate_only:
            return out.summary(track=args.track, languages=len(notes), committed="no(validate-only)")
        client.commit(edit, not args.submit)
        state["open"] = False
    return out.summary(track=args.track, versions=",".join(target[0].get("versionCodes") or []),
                       languages=len(notes), committed="yes", review="sent" if args.submit else "not-sent")


COMMANDS = {"check": cmd_check, "diff": cmd_diff, "push": cmd_push, "pull": cmd_pull, "notes": cmd_notes}


def _review_options(sp):
    sp.add_argument("--pending-checked", action="store_true",
                    help="confirm Publishing overview was checked and pending changes are in scope")
    sp.add_argument("--submit", action="store_true",
                    help="send the changes for review when committing (default: save a draft)")
    # Former opt-in for drafts; drafts are now the default. Kept so old commands still work.
    sp.add_argument("--changes-not-sent-for-review", dest="draft", action="store_true",
                    help=argparse.SUPPRESS)


def build_parser():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root")
    common.add_argument("--config")
    common.add_argument("--locales", help="comma-separated Play language codes")
    common.add_argument("--key", help="service-account JSON key")
    common.add_argument("--jobs", type=int, default=4, help="parallel API calls (default 4)")
    common.add_argument("-v", "--verbose", action="store_true")
    p = argparse.ArgumentParser(prog="fplay", description="Google Play listing via the Play Developer API")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("check", parents=[common], help="offline checks")
    for name in ("diff", "push"):
        sp = sub.add_parser(name, parents=[common])
        sp.add_argument("--text-only", action="store_true")
        sp.add_argument("--images-only", action="store_true")
        sp.add_argument("--force-images", action="store_true", help="re-upload image sets even if identical")
        if name == "push":
            sp.add_argument("--validate-only", action="store_true",
                            help="upload and validate, then discard the edit")
            _review_options(sp)
    sp = sub.add_parser("pull", parents=[common])
    sp.add_argument("--out", help="destination dir (default <work_dir>/live)")
    sp = sub.add_parser("notes", parents=[common])
    sp.add_argument("file")
    sp.add_argument("--track", default="production")
    sp.add_argument("--version-code", type=int)
    sp.add_argument("--validate-only", action="store_true")
    _review_options(sp)
    return p


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # Accept options before the command too: move the command to the front.
    idx = next((i for i, a in enumerate(argv) if a in COMMANDS), None)
    if idx:
        argv = [argv[idx]] + argv[:idx] + argv[idx + 1:]
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.cmd:
        parser.print_help()
        return 2
    out = Out(args.cmd, args.verbose)
    if getattr(args, "text_only", False) and getattr(args, "images_only", False):
        out.err("--text-only and --images-only exclude each other")
        return out.summary(code=2)
    if getattr(args, "submit", False) and getattr(args, "draft", False):
        out.err("--submit and --changes-not-sent-for-review exclude each other")
        return out.summary(code=2)
    root = Path(args.root or os.getcwd()).resolve()
    try:
        cfg = Cfg(root, Path(args.config) if args.config else root / CONFIG_NAME)
    except ConfigError as exc:
        for pr in exc.problems:
            out.err(pr)
        return out.summary(code=2)
    locales = cfg.locales
    if args.locales:
        wanted = [x.strip() for x in args.locales.split(",") if x.strip()]
        bad = [x for x in wanted if x not in cfg.locales and args.cmd not in ("pull", "notes")]
        if bad:
            out.err("unknown locale(s) %s (config/listing files have %s)" % (",".join(bad), ",".join(cfg.locales)))
            return out.summary(code=2)
        locales = wanted
    ctx = Ctx(cfg, args, out, locales)
    try:
        if args.cmd in ("push", "notes") and not args.validate_only and not args.pending_checked:
            out.err("check Publishing overview and confirm the scope with --pending-checked before committing")
            return out.summary(code=2)
        with ctx.resources:
            return COMMANDS[args.cmd](ctx)
    except AccessError as exc:
        out.err(str(exc))
        return out.summary(code=3)
    except ApiError as exc:
        out.err("api %s: %s" % (exc.status, api_hint(exc, ctx)))
        return out.summary(code=3 if exc.status in (401, 403) else 1)


if __name__ == "__main__":
    sys.exit(main())
