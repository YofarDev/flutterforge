#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow", "pyyaml>=6"]
# ///
"""What a store listing still lacks: every deliverable x every locale, read from the files on disk.

Usage (from the app root, or --root DIR):
  uv run <skill>/scripts/listing_status.py [--store play|appstore] [--pilot | --locales en-GB,en-US] [-v]

Prints one line per deliverable: OK, PART (some locales missing), MISS, BAD (wrong size, alpha, too few),
WAIVED (the owner dropped it), N/A (no target), OPT (optional and absent) or DEFER (URLs after the pilot).
ASSETS checks files, TODO lists unsettled extras, APPROVALS and SHIP report recorded decisions separately.
Exit codes: 0 selected assets and extras complete, 1 outstanding work, 2 usage or config.
An exit code never authorizes an upload. --pilot checks each store's source alone, without shared items.

It checks presence, pixel size, alpha and count, and catches phone slides passed off as tablet sets. Text limits
and policy: fplay.sh check, validate_metadata.py, fshots.sh copy-check. Whether the images are good: eyes.

Works without any config. Optional `store_listing.yaml` at the app root, written by the store-listing skill after
the scope gate: every key is shown in references/store_listing.example.yaml.
"""

import argparse
import datetime
import glob
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml
from PIL import Image

# Keep the inventory usable when the skill is copied into a generated app.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import play_listing_config as play_config
sys.path.pop(0)

IPHONE = {(1320, 2868), (1290, 2796), (1260, 2736)}  # the 6.9" set
IPAD = {(2064, 2752), (2048, 2732)}
DUO = [(1398, 2034), (2007, 2853)]
HEADER, UNIVERSAL = (3840, 1646), (5244, 2950)
IMAGE_EXT = {".png", ".jpg", ".jpeg"}
ITEMS = ("play.text", "play.icon", "play.phone", "play.tablet7", "play.tablet10", "play.feature",
         "appstore.text", "appstore.urls", "appstore.iphone", "appstore.ipad", "appstore.duo",
         "appstore.header", "appstore.search", "landing", "film")
HOW = {
    "play.text": "play-store-aso", "play.icon": "app-icon", "play.phone": "store-screenshots",
    "play.tablet7": "store-screenshots, Play tablet sets", "play.tablet10": "store-screenshots, Play tablet sets",
    "play.feature": "store-screenshots, feature_graphic", "appstore.text": "app-store-aso",
    "appstore.urls": "landing page + app-store-aso", "appstore.iphone": "store-screenshots",
    "appstore.ipad": "store-screenshots, ASC 13 simulator", "appstore.header": "store-screenshots, creative_assets",
    "appstore.search": "store-screenshots, creative_assets", "landing": "store-listing references/landing-page.md",
    "film": "app-showcase-film",
}
STORES = ("play", "appstore")
GATES = ("scope", "look", "final")
SHIP = {"landing": None, "play_draft": "play", "appstore_draft": "appstore", "appstore_live": "appstore",
        "play_submit": "play", "appstore_submit": "appstore"}
# Often forgotten and not provable from the files: {id: store it belongs to, None for any}
EXTRAS = {"release_notes": None, "promo_video": "play", "play_alt_text": "play", "data_safety": "play",
          "app_privacy": "appstore", "age_rating": "appstore", "content_rights": "appstore",
          "dsa_trader": "appstore", "review_contact": "appstore", "purchase_shots": "appstore",
          "appstore_settings": "appstore", "featuring": "appstore", "app_ads_txt": None}
IAP = r"^\s+(purchases_flutter|in_app_purchase|adapty_flutter|qonversion_flutter):"
ADS = r"^\s+(google_mobile_ads|applovin_max|unity_ads_plugin|unity_levelplay_mediation|ironsource_mediation):"
KEYS = {"stores", "source_locale", "locales", "paths", "waived", "gates", "extras", "decisions",
        "publication", "ship", "play_partial_locales"}


class Usage(Exception):
    pass


def load_yaml(path):
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise Usage(f"{path.name}: invalid YAML ({str(exc).splitlines()[0]})")
    if not isinstance(data, dict):
        raise Usage(f"{path.name}: not a mapping")
    return data


def load_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def check_locale(value, field):
    if not isinstance(value, str) or not re.fullmatch(play_config.LOCALE_RE, value):
        raise Usage(f'{field}: expected a store locale code (quote Norwegian as "no" in YAML)')


def check_locales(values, field):
    if not isinstance(values, list):
        raise Usage(f"{field}: expected a list of store locales")
    for value in values:
        check_locale(value, field)


def recorded_dates(section, values):
    dates = {}
    for name, value in values.items():
        if value in (None, ""):
            continue
        try:
            dates[name] = datetime.date.fromisoformat(str(value)[:10])
        except ValueError:
            raise Usage(f"store_listing.yaml: {section}.{name} must start with its date (2026-12-16 ...)")
        if section == "ship" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}\s+\S.*", str(value), re.S):
            raise Usage(f"store_listing.yaml: ship.{name} needs a dated approval with its scope")
    return dates


def language(locale):
    low = locale.replace("_", "-").lower()
    if low.startswith("zh"):
        return "zh-hant" if any(x in low for x in ("hant", "tw", "hk")) else "zh-hans"
    return {"nb": "no"}.get(low.split("-")[0], low.split("-")[0])


def has_region(locale):
    return len(locale.replace("_", "-").split("-")) > 1 and not re.search(r"-(hans|hant)$", locale, re.I)


def match(locale, available, wanted=()):
    """The file or folder locale for a store locale: exact, else another code for the same one
    (it / it-IT, zh-Hans / zh-CN, nb / no-NO). Never another region (fr-FR for fr-CA): an empty slot
    shows the primary language's images. A bare code serves a region only when `wanted` has no other
    variant of that language."""
    for a in available:
        if a.lower() == locale.lower():
            return a
    same = [a for a in available if language(a) == language(locale)
            and not (has_region(a) and has_region(locale))]
    variants = [w for w in wanted if language(w) == language(locale)]
    return same[0] if len(same) == 1 and len(variants) <= 1 else None


def expand(root, pattern, locale):
    return root / str(pattern).replace("{locale}", locale)


def found_locales(root, pattern):
    """Locales for which `pattern` (holding {locale}) exists."""
    pattern = str(pattern)
    if "{locale}" not in pattern:
        return []
    head, tail = pattern.split("{locale}", 1)
    rx = re.compile(re.escape(head) + r"([A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,4})*)" + re.escape(tail) + "$")
    out = set()
    for path in glob.glob(glob.escape(f"{root}/{head}") + "*" + glob.escape(tail)):
        m = rx.search(str(Path(path).relative_to(root)))
        if m:
            out.add(m.group(1))
    return sorted(out)


def images(folder, recursive=False):
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(p for p in (folder.rglob("*") if recursive else folder.iterdir())
                  if p.suffix.lower() in IMAGE_EXT and p.is_file())


def info(path):
    """((w, h), has alpha) or (None, False) for an unreadable image."""
    try:
        with Image.open(path) as im:
            return im.size, im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
    except OSError:
        return None, False


def fingerprint(path):
    """A 24x40 grey thumbnail, centred and normalised: the dot product of two is their correlation."""
    with Image.open(path) as im:
        data = list(im.convert("L").resize((24, 40), Image.BILINEAR).tobytes())
    mean = sum(data) / len(data)
    data = [x - mean for x in data]
    norm = sum(x * x for x in data) ** 0.5 or 1
    return [x / norm for x in data]


def same_slides(files, phone):
    """Are most of these images the phone slides at another size?

    Measured 2026-12-16: 0.79 to 0.98 for phone slides re-rendered on tablet canvases, 0.23 at
    most for real tablet captures."""
    prints = [fingerprint(p) for p in phone]
    close = sum(1 for f in files if (fp := fingerprint(f)) and
                max((sum(a * b for a, b in zip(fp, p)) for p in prints), default=0) > 0.75)
    return close * 2 >= len(files)


def portrait(size):
    return (min(size), max(size)) if size else None


class Status:
    def __init__(self, root, only_store=None, only_locales=None, pilot=False):
        self.root = Path(root).resolve()
        if not (self.root / "pubspec.yaml").is_file():
            raise Usage(f"no pubspec.yaml in {self.root}: run from the app root or pass --root")
        self.cfg = load_yaml(self.root / "store_listing.yaml")
        self.play_cfg = load_yaml(self.root / "play_listing.yaml")
        self.shots_cfg = load_yaml(self.root / "store_shots.yaml")
        odd = [k for k in self.cfg if k not in KEYS]
        if odd:
            raise Usage(f"store_listing.yaml: unknown key {odd[0]}. Use one of {', '.join(sorted(KEYS))}")

        def mapping(key, known, label=None):
            value = self.cfg.get(key)
            if value is None:
                return {}
            if not isinstance(value, dict):
                raise Usage(f"store_listing.yaml: {key} must be a mapping")
            odd = [k for k in value if k not in known]
            if odd:
                raise Usage(f"store_listing.yaml: unknown {label or key} {odd[0]}. Use one of {', '.join(known)}")
            return value

        self.paths = mapping("paths", ("landing", "film", "appstore_images"))
        for key, path in self.paths.items():
            if not isinstance(path, str) or not path.strip() or Path(path).is_absolute():
                raise Usage(f"store_listing.yaml: paths.{key} must be a relative path")
        if "appstore_images" in self.paths and "{locale}" not in self.paths["appstore_images"]:
            raise Usage("store_listing.yaml: paths.appstore_images must contain {locale}")
        self.waived = mapping("waived", ITEMS, "waived item")
        self.extras = mapping("extras", EXTRAS, "extra")
        self.publication = mapping("publication", STORES)
        for store, state in self.publication.items():
            if state not in ("live", "prelaunch"):
                raise Usage(f"store_listing.yaml: publication.{store} must be live or prelaunch")
        self.partial_play = self.cfg.get("play_partial_locales", [])
        check_locales(self.partial_play, "store_listing.yaml: play_partial_locales")
        if self.partial_play and self.publication.get("play") != "live":
            raise Usage("play_partial_locales requires publication.play: live")
        self.source = mapping("source_locale", STORES)
        for store, loc in self.source.items():
            check_locale(loc, f"store_listing.yaml: source_locale.{store}")
        self.targets = mapping("locales", (*STORES, "play_graphics"))
        for key, values in self.targets.items():
            check_locales(values, f"store_listing.yaml: locales.{key}")
        self.gate_dates = recorded_dates("gates", mapping("gates", (*GATES, "ship"), "gate"))
        self.ship_dates = recorded_dates("ship", mapping("ship", SHIP))
        empty = [k for k, v in self.waived.items() if not str(v or "").strip()]
        if empty:
            raise Usage(f"store_listing.yaml: waived {empty[0]} needs the owner's reason")
        stores = self.cfg.get("stores") or [s for s, d in (("play", "android"), ("appstore", "ios"))
                                            if (self.root / d).is_dir()]
        if not isinstance(stores, list):
            raise Usage("store_listing.yaml: stores must be a list")
        bad = [s for s in stores if s not in STORES]
        if bad:
            raise Usage(f"store_listing.yaml: unknown store {bad[0]}")
        if only_store and only_store not in stores:
            raise Usage(f"{only_store} is not a store of this app ({', '.join(stores) or 'none'})")
        self.only_store = only_store
        self.stores = [s for s in stores if only_store in (None, s)]
        self.only_locales = only_locales
        self.pilot = pilot
        if pilot:
            if not self.stores:
                raise Usage("--pilot needs a target store")
            for store in self.stores:
                if store not in self.source:
                    raise Usage(f"--pilot needs source_locale.{store} in store_listing.yaml")
        self.lines = []  # (status, item, detail)
        self.version = None
        self.all_locales = {}  # before the --locales filter
        self.produced = {}  # store -> function(locale) giving the files of that locale

    # ---- helpers ----
    def locales(self, key, default):
        wanted = self.targets.get(key) or default
        check_locales(wanted, f"{key} locales")
        self.all_locales[key] = wanted
        if self.pilot:
            store = "play" if key == "play_graphics" else key
            source = self.source[store]
            if self.targets.get(key) and source not in wanted:
                raise Usage(f"source_locale.{store} ({source}) is missing from locales.{key}")
            return [source]
        if self.only_locales:
            wanted = [l for l in wanted if l in self.only_locales or match(l, self.only_locales)]
        return wanted

    def add(self, status, item, detail=""):
        if item in self.waived:
            status, detail = "WAIVED", str(self.waived[item])
        self.lines.append((status, item, detail))

    def per_locale(self, item, locales, check, optional=False, where="", note=""):
        """check(locale) -> None when fine, "" when absent, or a problem text."""
        if not locales:
            self.add("OPT" if optional else "MISS", item,
                     "no locale matches --locales" if self.only_locales else "no locale found")
            return
        absent, bad = [], []
        for loc in locales:
            result = check(loc)
            if result == "":
                absent.append(loc)
            elif result:
                bad.append(f"{loc}: {result}")
        done = len(locales) - len(absent) - len(bad)
        detail = f"{done}/{len(locales)} locales"
        if bad:
            self.add("BAD", item, detail + "\n" + "\n".join(bad))
        elif not absent:
            self.add("OK", item, detail + note)
        elif len(absent) == len(locales):
            self.add("OPT" if optional else "MISS", item, "none" + (f" in {where}" if where else ""))
        else:
            self.add("PART", item, detail + "\nmissing: " + ", ".join(absent))

    # ---- Google Play ----
    def play(self):
        listing = self.play_cfg.get("listing") or "docs/play-store/listing-{locale}-aso.txt"
        imgs = self.play_cfg.get("images") or "docs/play-store/store-assets/{locale}"
        try:
            folders = play_config.image_dirs(self.play_cfg.get("image_dirs"))
        except play_config.ConfigError as exc:
            raise Usage(f"play_listing.yaml: {exc}")
        dirs = {play_config.LABEL[kind]: folder for folder, kind in folders.items()}
        texts = found_locales(self.root, listing)
        if self.play_cfg.get("locales") is not None:
            check_locales(self.play_cfg["locales"], "play_listing.yaml: locales")
        locales = self.locales("play", self.play_cfg.get("locales") or texts)
        graphics = self.locales("play_graphics", self.all_locales["play"])

        def text(loc):
            path = expand(self.root, listing, loc)
            fields = play_config.read_listing(path)
            if fields is None:
                return ""
            required = ("title", "shortDescription", "fullDescription")
            if loc in self.partial_play:
                if not any(fields.get(k) for k in required):
                    return "no listing text"
                required = [k for k in required if k in fields]
            missing = [k for k in required if not fields.get(k)]
            return "missing or empty " + ", ".join(missing) if missing else None

        self.per_locale("play.text", locales, text, where=listing)

        self.produced["play"] = lambda l: [expand(self.root, listing, l), *images(expand(self.root, imgs, l), True)]

        configured = self.play_cfg.get("icon")
        if configured is not None and not isinstance(configured, str):
            raise Usage("play_listing.yaml: icon must be a file name or null")
        icon = configured or "icon.png"
        candidates = [expand(self.root, imgs, l) / str(icon) for l in graphics]
        candidates += [self.root / "assets/icon/play_store_512.png"]
        hit = next((c for c in candidates if c.is_file()), None)
        size = info(hit)[0] if hit else None
        if not hit:
            self.add("MISS", "play.icon", "512x512")
        else:
            self.add("OK" if size == (512, 512) else "BAD", "play.icon",
                     f"{hit.relative_to(self.root)} {size and 'x'.join(map(str, size))}")

        # fplay only uploads explicitly configured icons in selected listing locales.
        if "play.icon" not in self.waived:
            upload_locales = self.play_cfg.get("locales") or texts
            staged = [l for l in graphics if configured and self.play_cfg.get("images")
                      and l in upload_locales and (expand(self.root, imgs, l) / configured).is_file()]
            self.add("STAGED" if staged else "WARN", "play.icon_upload",
                     ", ".join(staged) if staged else "no icon staged for fplay (check images, icon and locales)")

        def shots(loc, device):
            files = images(expand(self.root, imgs, loc) / str(dirs[device]))
            if not files:
                return ""
            if not 4 <= len(files) <= 8:
                return f"{len(files)} images (want 4 to 8)"
            for f in files:
                px, alpha = info(f)
                if not px:
                    return f"{f.name} unreadable"
                if alpha:
                    return f"{f.name} has alpha"
                if min(px) < 1080:
                    return f"{f.name} is {px[0]}x{px[1]} (short side under 1080)"
            if device != "phone" and "phone" in dirs:
                phone = images(expand(self.root, imgs, loc) / str(dirs["phone"]))
                hashes = {hashlib.sha256(p.read_bytes()).digest() for p in phone}
                if any(hashlib.sha256(f.read_bytes()).digest() in hashes for f in files):
                    return "contains phone screenshots"
                if loc in graphics[:2] and phone and all(info(f)[0] for f in phone) and same_slides(files, phone):
                    return "the phone slides at another size, not tablet captures (only two locales compared: expect all)"
            return None

        for device in ("phone", "tablet7", "tablet10"):
            if device not in dirs:
                self.add("MISS", f"play.{device}", "not mapped in play_listing.yaml image_dirs")
                continue
            self.per_locale(f"play.{device}", graphics, lambda l, d=device: shots(l, d),
                            where=f"{imgs}/{dirs[device]}",
                            note="" if device == "phone" else " (look: a tablet layout, not a stretched phone)")

        def feature(loc):
            f = expand(self.root, imgs, loc) / str(self.play_cfg.get("feature_graphic") or "feature_graphic.png")
            if not f.is_file():
                return ""
            px, alpha = info(f)
            if px != (1024, 500):
                return f"{px and 'x'.join(map(str, px))}, want 1024x500"
            if alpha:
                return "has alpha"
            return "over 15 MB" if f.stat().st_size > 15 * 1024 * 1024 else None

        self.per_locale("play.feature", graphics, feature, where=imgs)

    # ---- App Store ----
    def appstore_version(self, metadata, base, pattern):
        """Pick one version for both trees. Never fill gaps from another release."""
        configured = self.shots_cfg.get("version")
        pinned = next((p for p in reversed(Path(pattern).parts) if re.fullmatch(r"\d+(?:\.\d+)*", p)), None)
        if configured and pinned and str(configured) != pinned:
            raise Usage(f"paths.appstore_images targets {pinned}, store_shots.yaml targets {configured}")
        if configured or pinned:
            return str(configured or pinned)
        roots = [metadata]
        if not pattern:
            roots.append(base)
        elif "{version}" in pattern:
            roots.append(self.root / pattern.split("{version}", 1)[0])
        versions = (p.name for root in roots for p in root.glob("*")
                    if p.is_dir() and re.fullmatch(r"\d+(?:\.\d+)*", p.name))
        return max(versions, key=lambda v: tuple(map(int, v.split("."))), default=None)

    def appstore(self):
        meta = self.root / "metadata"
        base = self.root / str(self.shots_cfg.get("out_dir") or "assets/appstore")
        pattern = self.paths.get("appstore_images") or ""
        version = self.appstore_version(meta / "version", base, pattern)
        self.version = version
        app_info = {p.stem: p for p in (meta / "app-info").glob("*.json")}
        ver_info = {p.stem: p for p in (meta / "version" / version).glob("*.json")} if version else {}
        shot_locales = self.shots_cfg.get("locales")
        if shot_locales is not None:
            if not isinstance(shot_locales, dict):
                raise Usage("store_shots.yaml: locales must be a mapping")
            check_locales(list(shot_locales), "store_shots.yaml: locales")
        locales = self.locales("appstore", list(shot_locales or {}) or sorted(set(app_info) | set(ver_info)))
        everyone = self.all_locales["appstore"]

        def text(loc):
            a, v = match(loc, app_info, everyone), match(loc, ver_info, everyone)
            if not a and not v:
                return ""
            fields = ((load_json(app_info[a]) if a else {}, ("name", "subtitle")),
                      (load_json(ver_info[v]) if v else {}, ("description", "keywords")))
            lack = [k for data, keys in fields for k in keys if not str(data.get(k) or "").strip()]
            return "no " + ", ".join(lack) if lack else None

        self.per_locale("appstore.text", locales, text)

        def urls(loc):
            found = 0
            lack = []
            for key, files in (("privacyPolicyUrl", app_info), ("supportUrl", ver_info)):
                m = match(loc, files, everyone)
                ok = bool(m) and str(load_json(files[m]).get(key) or "").startswith("https://")
                found += ok
                lack += [] if ok else [key]
            return None if not lack else ("no " + ", ".join(lack) if found else "")

        if self.pilot and any(urls(loc) is not None for loc in locales):
            self.add("DEFER", "appstore.urls", "check after landing page")
        else:
            self.per_locale("appstore.urls", locales, urls)

        if pattern:
            pattern = pattern.replace("{version}", version or "{version}")
        else:
            folder = base / version if version else base
            pattern = str(folder.relative_to(self.root)) + "/{locale}"
        have = found_locales(self.root, pattern)
        sets = {}
        for loc in locales:
            m = match(loc, have, everyone)
            sets[loc] = [(f, *info(f)) for f in images(expand(self.root, pattern, m), True)] if m else []

        def files_of(loc):
            t = [files[m] for files in (app_info, ver_info) if (m := match(loc, files, everyone))]
            m = match(loc, have, everyone)
            return t + (images(expand(self.root, pattern, m), True) if m else [])

        self.produced["appstore"] = files_of

        def shots(loc, sizes):
            files = [(f, a) for f, px, a in sets[loc] if portrait(px) in sizes]
            if not files:
                return ""
            by_folder = {}
            for f, _ in files:
                by_folder.setdefault(f.parent, []).append(f)
            if any(len(v) > 10 for v in by_folder.values()):
                return "more than 10 images"
            return next((f"{f.name} has alpha" for f, a in files if a), None)

        self.per_locale("appstore.iphone", locales, lambda l: shots(l, IPHONE), where=pattern)
        project = self.root / "ios/Runner.xcodeproj/project.pbxproj"
        families = set(re.findall(r"TARGETED_DEVICE_FAMILY = \"?([\d,]+)", project.read_text(encoding="utf-8"))
                       if project.is_file() else [])
        if families and not any("2" in f.split(",") for f in families):
            self.add("N/A", "appstore.ipad", "iPhone-only app (TARGETED_DEVICE_FAMILY)")
        else:
            self.per_locale("appstore.ipad", locales, lambda l: shots(l, IPAD), where=pattern)

        def duo(loc):
            results = [shots(loc, {size}) for size in DUO]
            errors = [problem for problem in results if problem]
            if errors:
                return ", ".join(errors)
            if "" in results:
                return "" if results == ["", ""] else "only one of the two displays"
            return None

        self.per_locale("appstore.duo", locales, duo, optional=True)

        def creative(loc, accepts):
            files = [(f, px, a) for f, px, a in sets[loc] if px and (px == UNIVERSAL or accepts(px))]
            if not files:
                return ""
            for f, px, alpha in files:
                if alpha:
                    return f"{f.name} has alpha"
                if f.suffix.lower() != ".png" and px in (HEADER, UNIVERSAL):
                    return f"{f.name} must be a PNG"
            return None

        def search_size(px):
            w, h = px
            return 1920 <= w <= 3840 and 2 * w == 3 * h

        self.per_locale("appstore.header", locales, lambda l: creative(l, lambda px: px == HEADER), where=pattern)
        self.per_locale("appstore.search", locales, lambda l: creative(l, search_size), where=pattern)

    # ---- shared ----
    def landing(self):
        if self.paths.get("landing"):
            pages = [self.root / self.paths["landing"]]
        else:
            hosting = load_json(self.root / "firebase.json").get("hosting") or []
            hosting = hosting if isinstance(hosting, list) else [hosting]
            pages = [self.root / h["public"] / "index.html" for h in hosting if h.get("public")]
        pages = [p for p in pages if p.is_file()]
        if not pages:
            self.add("MISS", "landing", "no index.html")
            return

        links = {"play": r"play\.google\.com/store", "appstore": r"apps\.apple\.com"}
        required = [(f"{store} link", links[store]) for store in self.stores
                    if self.publication.get(store) == "live"]
        if not required and any(s not in self.publication for s in self.stores):
            # Older state files have no publication status. Keep the original presence check.
            required = [("store link", "|".join(links[s] for s in self.stores if s not in self.publication))]

        def lack(page):
            html = "".join(p.read_text(encoding="utf-8", errors="replace") for p in [page, *page.parent.glob("*.js")])
            return [label for label, rx in (*required,
                                            ("og:image", r"og:image"), ("viewport", r"name=[\"']viewport"),
                                            ("privacy link", r"privacy|confidential|policy"))
                    if not re.search(rx, html, re.I)]

        page = min(pages, key=lambda p: len(lack(p)))  # several hosting sites: the most complete one
        gaps = lack(page)
        self.add("BAD" if gaps else "OK", "landing",
                 str(page.relative_to(self.root)) + (": no " + ", no ".join(gaps) if gaps else ""))

    def film(self):
        if self.paths.get("film"):
            files = [p for p in [self.root / self.paths["film"]] if p.is_file()]
        else:
            files = [p for p in sorted((self.root / "film/out").glob("*.mp4")) if p.stem not in ("preview", "web")]
        self.add("OK" if files else "MISS", "film", str(files[0].relative_to(self.root)) if files else "film/out/*.mp4")

    def open_extras(self):
        """The forgotten ones nobody settled. `app_ads_txt` needs an ads SDK, `purchase_shots` a purchase one."""
        pubspec = (self.root / "pubspec.yaml").read_text(encoding="utf-8")
        ads, iap = re.search(ADS, pubspec, re.M), re.search(IAP, pubspec, re.M)
        return [k for k, store in EXTRAS.items() if not str(self.extras.get(k) or "").strip()
                and (store is None or store in self.stores) and (k != "app_ads_txt" or ads)
                and (k != "purchase_shots" or iap)]

    def too_early(self):
        """Why the look gate seems skipped: other locales written since the scope gate, look not approved."""
        if "scope" not in self.gate_dates or "look" in self.gate_dates:
            return None
        lack = [s for s in self.produced if not self.source.get(s)]
        if lack:
            return f"set source_locale.{lack[0]}: work done before the look gate cannot be seen without it"
        early = []
        for store, files in self.produced.items():
            for loc in self.all_locales[store]:
                if loc != self.source[store] and any(
                        datetime.date.fromtimestamp(f.stat().st_mtime) >= self.gate_dates["scope"]
                        for f in files(loc) if f.is_file()):
                    early.append(f"{store} {loc}")
        return f"the look is not approved, yet these changed since the scope gate: {', '.join(early)}" if early else None

    def run(self):
        if "play" in self.stores:
            self.play()
        if "appstore" in self.stores:
            self.appstore()
        if not self.only_store and not self.pilot:
            self.landing()
            self.film()
        return self.lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".")
    ap.add_argument("--store", choices=("play", "appstore"))
    selection = ap.add_mutually_exclusive_group()
    selection.add_argument("--locales", help="comma-separated locales across the selected stores")
    selection.add_argument("--pilot", action="store_true", help="only source_locale per store, defer missing URLs")
    ap.add_argument("-v", "--verbose", action="store_true", help="every problem line, not the first two")
    args = ap.parse_args(argv)
    try:
        selected = [l.strip() for l in (args.locales or "").split(",") if l.strip()]
        status = Status(args.root, args.store, selected or None, args.pilot)
        lines = status.run()
    except Usage as exc:
        print(f"ERR {exc}")
        return 2
    if status.version:
        print(f"VERSION appstore         {status.version}")
    if status.pilot:
        print("PILOT  " + " ".join(f"{store}={status.source[store]}" for store in status.stores))
    for state, item, detail in lines:
        head, *rest = detail.split("\n")
        how = f"  -> {HOW[item]}" if state in ("MISS", "PART", "BAD") and item in HOW else ""
        print(f"{state:<7}{item:<17}{head}{how}")
        shown = rest if args.verbose else rest[:2]
        for line in shown:
            print(" " * 24 + (line if args.verbose else line[:150]))
        if len(rest) > len(shown):
            print(" " * 24 + f"... {len(rest) - len(shown)} more (-v)")
    open_items = [item for state, item, _ in lines if state in ("MISS", "PART", "BAD")]
    extras = [] if status.only_store or status.only_locales or status.pilot else status.open_extras()
    if extras:
        print(f"{'TODO':<7}{'extras':<17}{', '.join(extras)}  -> settle each in store_listing.yaml, or 'n/a: why'")
    early = status.too_early()
    if early:
        print(f"{'WARN':<7}{'gates.look':<17}{early}")
    waived = sum(1 for state, _, _ in lines if state == "WAIVED")
    if "ship" in status.gate_dates:
        print("WARN   gates.ship       legacy note ignored, record each approved action under ship")
    scope = "pilot" if status.pilot else "filtered" if status.only_store or status.only_locales else "all"
    print(f"ASSETS {'incomplete' if open_items else 'complete'} open={len(open_items)} waived={waived} scope={scope}")

    def decisions(label, names, dates):
        passed = ",".join(k for k in names if k in dates) or "none"
        pending = ",".join(k for k in names if k not in dates) or "none"
        print(f"{label} pending={pending} recorded={passed}")

    decisions("APPROVALS", GATES, status.gate_dates)
    actions = [key for key, store in SHIP.items() if (store in status.stores and
               (key != "appstore_live" or status.publication.get(store) == "live" or key in status.ship_dates)) or
               (store is None and not status.only_store and "landing" not in status.waived)]
    decisions("SHIP", actions, status.ship_dates)
    return 1 if open_items or extras else 0


if __name__ == "__main__":
    sys.exit(main())
