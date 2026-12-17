#!/usr/bin/env python3
"""fshots: scripted App Store / Play screenshot pipeline.

Every subcommand prints only problem lines (`ERR <cmd> ...`, `WARN <cmd> ...`
with -v; otherwise warnings are counted) and one final line
`FSHOTS <cmd> ok|fail key=value ...`.
Exit codes: 0 ok, 1 problems, 2 usage/config, 3 simulator or emulator busy.

Commands: capture, render, copy-parents, qa, accept, diff, sheet, copy-check,
kit, refresh, status.

Config reference: `store_shots.yaml` at the app root (override with --config).

    version: 1.0.0            # renders: <out_dir>/<version>/<store-locale>/<device folder>/NN-<slide>.png
    harness: integration_test/app_store_screenshots_test.dart
    defines: {SCREENSHOT_MODE: "true"}      # extra --dart-define pairs (optional)
    capture_dir: build/store_shots/captures # harness writes <capture_dir>/<app code>/<device>/NN_<shot>.png
    out_dir: assets/appstore
    work_dir: build/store_shots             # logs, generator runs, diff.json, sheet.jpg
    shots: [hero, strip, ...]               # capture file is NN_<id>.png (any NN)
    devices:                                # capture/render order = this order
      iphone: {simulator: "ASC 6.9", udid: ..., size: [1320, 2868],
               folder: iphone-6.9, promo: assets/appstore/promo/promo.json}
      android: {avd: Medium_Phone, size: [1080, 1920], density: 420, folder: phone,
                promo: assets/appstore/promo/promo-android.json}
                              # fshots boots the emulator, sets `wm size`/density and receives the shots
                              # captures must match size; a foldable gets one entry per
                              # display, and capture sets the pose its size needs
    locales:                                # store locale -> app code + tier
      en-US: {app: en, tier: R}             # R real UI captured + localized captions
      ru-RU: {app: ru, tier: C}             # C captions only (promo fallback_locale screens)
      en-GB: {tier: P, parent: en-US}       # P parent's renders copied
    copy:                                   # caption gate (copy-check), all optional
      sources: [en-US, fr-FR]               # default: [promo fallback_locale]
      budget: {headline: 1.4, kicker: 1.6, sub: 1.4}   # ratio x widest source width
      budget_by_layout: {hero: {headline: 40}}         # absolute width, wins over ratio
      cjk_line_units: 22                    # ja/zh headline segment wider than this needs a \\n
      banned_terms: {fr: ["imbattable"]}    # extra policy-wording regexes per language (warnings)
    glossary: l10n/glossary.yaml            # do_not_translate list (optional file)

The generator treats unknown locales as an error (the locale must be in the
promo config `locales`), so every R/C locale is validated against it.
"""

import argparse
import base64
import contextlib
import datetime
import fcntl
import hashlib
import json
import logging
import os
import queue
import re
import shutil
import signal
import statistics
import subprocess
import sys
import threading
import time
import unicodedata
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote

try:
    import yaml
    from PIL import Image, ImageDraw, ImageFont, ImageStat
except ImportError as _exc:  # pragma: no cover
    print("fshots: missing dependency (%s); run via scripts/fshots.sh" % _exc, file=sys.stderr)
    sys.exit(2)

SCRIPT_DIR = Path(__file__).resolve().parent
logging.getLogger("fontTools").setLevel(logging.ERROR)
TIERS = ("R", "C", "P")
# what `render --assets` can select; the feature graphic is not installed by fshots
RENDER_GROUPS = ("screenshots", "creative")
# App Store creative assets of the promo's `creative_assets` (the generator holds the safe areas).
CREATIVE_DIR = "creative"
CREATIVE_SIZES = {"header": (3840, 1646), "search": (3840, 2560), "universal": (5244, 2950)}
KNOWN_FIELDS = ("kicker", "headline", "sub", "labels")
DEFAULT_FALLBACK = ["Avenir Next", "Helvetica Neue", "Arial", "sans-serif"]
GENERIC_FAMILIES = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui"}
ASPECT_IGNORED = "aspect ratio above 2:1"

# Store-policy wording in captions (rankings, price, promotions, calls to action),
# per language: copy-check warns, a human judges the context ("ad-free" is fine).
# Extend per app with store_shots.yaml copy.banned_terms {lang: [regex, ...]}.
BANNED_ANY = [r"#\s*1(?!\d)", r"\d+\s*%"]
BANNED_BY_LANG = {
    "en": [r"best", r"number one", r"no\.?\s*1", r"free", r"(download|install|play|try|get it) now", r"sale",
           r"discount", r"top[- ]rated", r"app of the year"],
    "fr": [r"meilleure?s?", r"num[ée]ro\s*1", r"n°\s*1", r"gratuite?s?", r"(t[ée]l[ée]chargez|installez|jouez|essayez)"
           r"(-le)? (maintenant|vite)", r"soldes", r"promo(tion)?", r"r[ée]duction"],
    "de": [r"beste[nrs]?", r"nummer\s*1", r"kostenlos", r"gratis", r"jetzt (herunterladen|laden|installieren|spielen|testen)",
           r"rabatt", r"angebot", r"sale"],
    "es": [r"mejor(es)?", r"n[úu]mero\s*1", r"gratis", r"gratuit[oa]s?", r"(desc[áa]rga(lo)?|instala|juega|prueba) (ahora|ya)",
           r"oferta", r"descuento", r"rebajas"],
    "it": [r"miglior[ei]?", r"numero\s*1", r"gratis", r"gratuit[oaie]", r"(scarica|installa|gioca|prova) (ora|subito)",
           r"sconto", r"offerta", r"saldi"],
    "pt": [r"melhor(es)?", r"n[úu]mero\s*1", r"gr[áa]tis", r"gratuit[oa]s?", r"(baixe|instale|jogue|experimente) (agora|j[áa])",
           r"desconto", r"promo[çc][ãa]o", r"oferta"],
    "nl": [r"beste", r"nummer\s*1", r"gratis", r"(download|installeer|speel|probeer) (nu|het nu)", r"korting",
           r"aanbieding", r"uitverkoop"],
    "sv": [r"b[äa]sta", r"nummer\s*1", r"gratis", r"(ladda ner|installera|spela|testa) nu", r"rabatt", r"rea"],
    "da": [r"bedste", r"nummer\s*1", r"gratis", r"(download|installer|spil|pr[øo]v) nu", r"rabat", r"udsalg"],
    "no": [r"beste", r"nummer\s*1", r"gratis", r"(last ned|installer|spill|pr[øo]v) n[åa]", r"rabatt", r"salg"],
    "nb": [r"beste", r"nummer\s*1", r"gratis", r"(last ned|installer|spill|pr[øo]v) n[åa]", r"rabatt", r"salg"],
    "fi": [r"paras", r"parhaat", r"yk[kö]{2}nen", r"ilmai(nen|seksi)", r"(lataa|pelaa|kokeile) nyt", r"alennus", r"ale"],
    "pl": [r"najlepsz\w*", r"numer\s*1", r"darmow\w*", r"za darmo", r"(pobierz|zagraj|wypr[óo]buj) (teraz|ju[żz])",
           r"zni[żz]k\w*", r"promocj\w*", r"wyprzeda[żz]\w*"],
    "cs": [r"nejlep[šs][íi]", r"[čc][íi]slo\s*1", r"zdarma", r"(st[áa]hn[ěe]te|st[áa]hni|hraj(te)?) (te[ďd]|nyn[íi])",
           r"sleva", r"v[ýy]prodej"],
    "tr": [r"en iyi", r"1 numara", r"[üu]cretsiz", r"bedava", r"(hemen|[şs]imdi) (indir|oyna|y[üu]kle|dene)",
           r"indirim", r"kampanya"],
    "ru": [r"лучш\w*", r"номер\s*1", r"№\s*1", r"бесплатн\w*", r"(скачай(те)?|установи(те)?|играй(те)?) (сейчас|прямо сейчас)",
           r"скидк\w*", r"распродаж\w*", r"акци[яи]"],
    "uk": [r"найкращ\w*", r"номер\s*1", r"№\s*1", r"безкоштовн\w*", r"(завантаж(те)?|встанови(ть)?|грай(те)?) (зараз|негайно)",
           r"знижк\w*", r"розпродаж\w*", r"акці[яї]"],
    "el": [r"καλύτερ\w*", r"νούμερο\s*1", r"δωρεάν", r"(κατέβασέ το|παίξε|εγκατάστησέ το) τώρα", r"έκπτωσ\w*", r"προσφορ\w*"],
    "ro": [r"cel(e|ui)? mai bun\w*", r"num[ăa]rul\s*1", r"gratuit\w*", r"gratis", r"(descarc[ăa]|joac[ăa]|instaleaz[ăa]) acum",
           r"reducere", r"ofert[ăa]"],
    "hu": [r"legjobb", r"els[őo] sz[áa]m[úu]", r"ingyen(es)?", r"(t[öo]ltsd le|j[áa]tssz|telep[íi]tsd) most", r"kedvezm[ée]ny",
           r"akci[óo]"],
    "vi": [r"t[ốo]t nh[ấa]t", r"s[ốo]\s*1", r"mi[ễe]n ph[íi]", r"t[ảa]i (ngay|xu[ốo]ng ngay)", r"ch[ơo]i ngay",
           r"gi[ảa]m gi[áa]", r"khuy[ếe]n m[ãa]i"],
    "id": [r"terbaik", r"nomor\s*1", r"gratis", r"(unduh|download|main|coba) sekarang", r"diskon", r"promo"],
    "ms": [r"terbaik", r"nombor\s*1", r"percuma", r"(muat turun|main|cuba) sekarang", r"diskaun", r"promosi"],
    # scripts without word spaces: plain substrings
    "ja": [r"最高", r"最強", r"No\.?\s*1", r"ナンバーワン", r"無料", r"今すぐ(ダウンロード|インストール|プレイ)", r"割引", r"セール"],
    "ko": [r"최고", r"1위", r"무료", r"지금 (다운로드|설치|플레이)", r"할인", r"세일"],
    "zh": [r"最好", r"最佳", r"第一", r"免[费費]", r"(立即|马上|馬上)下[载載]", r"折扣", r"促[销銷]", r"特[价價]"],
    "th": [r"ดีที่สุด", r"อันดับ\s*1", r"ฟรี", r"ดาวน์โหลด(เลย|ตอนนี้)", r"เล่นเลย", r"ส่วนลด", r"ลดราคา"],
    "hi": [r"सबसे अच्छा", r"सर्वश्रेष्ठ", r"नंबर\s*1", r"मुफ़?्त", r"अभी (डाउनलोड|खेलें|इंस्टॉल)", r"छूट", r"सेल"],
    "ar": [r"الأفضل", r"أفضل", r"رقم\s*1", r"مجان\w*", r"(حمّل|حمل|نزّل|نزل|العب) الآن", r"خصم", r"تخفيض"],
    "he": [r"הטוב ביותר", r"מספר\s*1", r"חינם", r"(הורד|הורידו|שחק|שחקו) עכשיו", r"הנחה", r"מבצע"],
}
UNSPACED_LANGS = {"ja", "ko", "zh", "th", "hi", "ar", "he"}


def banned_patterns(lang, extra=None):
    """Compiled policy-wording patterns for one language (+ store_shots.yaml extras)."""
    pats = list(BANNED_BY_LANG.get(lang, [])) + list((extra or {}).get(lang, []))
    if lang in UNSPACED_LANGS:
        out = [re.compile(x, re.I) for x in pats]
    else:
        out = [re.compile(r"(?<!\w)(?:%s)(?!\w)" % x, re.I) for x in pats]
    return out + [re.compile(x) for x in BANNED_ANY]


def numbers_in(text):
    """Sorted digit runs of a caption, with native digits mapped to ASCII and
    thousands separators dropped ("1 000", "1.000", "١٠٠٠" -> "1000")."""
    ascii_ = "".join(str(unicodedata.digit(c)) if c.isdigit() and unicodedata.digit(c, None) is not None else c
                     for c in text)
    runs = re.findall(r"\d{1,3}(?:[ .,\u00a0\u202f']\d{3})+(?!\d)|\d+", ascii_)
    return sorted(re.sub(r"\D", "", r) for r in runs)


# --------------------------------------------------------------------------- #
# Output convention
# --------------------------------------------------------------------------- #

class Out:
    """Problem lines plus one summary line."""

    def __init__(self, cmd, verbose=False):
        self.cmd = cmd
        self.verbose = verbose
        self.errors = 0
        self.warnings = 0

    def err(self, detail):
        self.errors += 1
        print("ERR %s %s" % (self.cmd, detail), flush=True)

    def warn(self, detail):
        self.warnings += 1
        if self.verbose:
            print("WARN %s %s" % (self.cmd, detail), flush=True)

    def line(self, text):
        print(text, flush=True)

    def info(self, text):
        if self.verbose:
            print(text, flush=True)

    def summary(self, ok=None, **kv):
        if ok is None:
            ok = self.errors == 0
        parts = ["FSHOTS", self.cmd, "ok" if ok else "fail"]
        parts += ["%s=%s" % (k, v) for k, v in kv.items()]
        print(" ".join(parts), flush=True)
        return 0 if ok else 1


# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #

class ConfigError(Exception):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


class Promo:
    """The generator's promo.json (paths relative to the json file)."""

    def __init__(self, path):
        self.path = Path(path)
        self.base = self.path.parent
        with open(self.path, encoding="utf-8") as fh:
            self.data = json.load(fh)
        if not isinstance(self.data, dict):
            raise ValueError("not a JSON object")
        self.locales = list(self.data.get("locales") or [])
        self.fallback_locale = self.data.get("fallback_locale")
        self.slides = list(self.data.get("slides") or [])
        self.theme = self.data.get("theme") or {}
        self.screens = self.data.get("screens") or {}
        self.output = self.data.get("output") or {}

    def rel(self, value):
        p = Path(os.path.expanduser(str(value)))
        return p if p.is_absolute() else self.base / p

    @property
    def screens_dir(self):
        return self.rel(self.data.get("screens_dir") or "screens")

    @property
    def copy_dir(self):
        return self.rel(self.data["copy_dir"]) if self.data.get("copy_dir") else None

    def slide_ids(self):
        return [s.get("id") for s in self.slides]

    @property
    def creative(self):
        """App Store creative assets (header, search, universal) -> config."""
        return self.data.get("creative_assets") or {}

    def expected_count(self):
        count = self.output.get("count")
        if count:
            return int(count)
        return sum(2 if s.get("layout") == "panorama" else int(s.get("span", 1)) for s in self.slides)

    def crop_top(self, shot_id):
        entry = self.screens.get(shot_id, shot_id)
        if isinstance(entry, dict) and entry.get("crop"):
            try:
                return float(entry["crop"][1])
            except (TypeError, ValueError, IndexError):
                return 0.0
        return 0.0

    def text_cfg(self, slide=None):
        merged = {"max_lines": 3, "sub_max_lines": 2}
        merged.update(self.theme.get("text") or {})
        if slide and isinstance(slide.get("text"), dict):
            merged.update(slide["text"])
        return merged


class Device:
    def __init__(self, key, raw, root):
        self.key = key
        self.simulator = raw.get("simulator")
        self.udid = raw.get("udid")
        # flutter device id when the harness does not run on a simulator
        # (e.g. "macos": desktop with an emulated surface); never booted/shut down
        self.target = raw.get("target")
        # an Android emulator fshots boots itself; `size` (and `density`) reshape it
        self.avd = raw.get("avd")
        self.density = raw.get("density")
        if self.avd:
            self.target = "emulator-%d" % EMULATOR_PORT
        self.size = tuple(int(v) for v in raw["size"])
        self.folder = str(raw["folder"])
        p = Path(str(raw["promo"]))
        self.promo_path = p if p.is_absolute() else Path(root) / p
        self._promo = None

    @property
    def promo(self):
        if self._promo is None:
            self._promo = Promo(self.promo_path)
        return self._promo


class Cfg:
    def __init__(self, root, path):
        self.root = Path(root).resolve()
        self.path = Path(path)
        problems = []
        try:
            with open(self.path, encoding="utf-8") as fh:
                raw = yaml.safe_load(fh)
        except OSError as exc:
            raise ConfigError(["cannot read %s (%s)" % (self.path, exc.strerror)])
        except yaml.YAMLError as exc:
            raise ConfigError(["invalid YAML in %s (%s)" % (self.path, str(exc).splitlines()[0])])
        if not isinstance(raw, dict):
            raise ConfigError(["%s is not a mapping" % self.path])
        self.raw = raw

        def rel(value, default):
            p = Path(str(value if value is not None else default))
            return p if p.is_absolute() else self.root / p

        self.version = str(raw.get("version", "")).strip()
        if not self.version:
            problems.append("config: version is required")
        self.harness = str(raw.get("harness") or "")
        defines = raw.get("defines") or {}
        if not isinstance(defines, dict):
            problems.append("config: defines must be a mapping")
            defines = {}
        self.defines = OrderedDict((str(k), str(v)) for k, v in defines.items())
        self.capture_dir = rel(raw.get("capture_dir"), "build/store_shots/captures")
        self.out_dir = rel(raw.get("out_dir"), "assets/appstore")
        self.work_dir = rel(raw.get("work_dir"), "build/store_shots")
        shots = raw.get("shots")
        if not isinstance(shots, list) or not shots or not all(isinstance(s, str) for s in shots):
            problems.append("config: shots must be a non-empty list of ids")
            shots = []
        self.shots = list(shots)

        self.devices = OrderedDict()
        devs = raw.get("devices")
        if not isinstance(devs, dict) or not devs:
            problems.append("config: devices must be a non-empty mapping")
            devs = {}
        for key, d in devs.items():
            key = str(key)
            if not isinstance(d, dict):
                problems.append("config device %s: must be a mapping" % key)
                continue
            missing = [f for f in ("size", "folder", "promo") if not d.get(f)]
            if missing:
                problems.append("config device %s: missing %s" % (key, ", ".join(missing)))
                continue
            size = d["size"]
            if not (isinstance(size, list) and len(size) == 2 and all(isinstance(v, int) for v in size)):
                problems.append("config device %s: size must be [width, height]" % key)
                continue
            dev = Device(key, d, self.root)
            if not dev.promo_path.is_file():
                problems.append("config device %s: promo not found: %s" % (key, dev.promo_path))
                continue
            try:
                dev.promo
            except (ValueError, OSError) as exc:
                problems.append("config device %s: promo unreadable: %s" % (key, exc))
                continue
            self.devices[key] = dev

        self.locales = OrderedDict()
        locs = raw.get("locales")
        if not isinstance(locs, dict) or not locs:
            problems.append("config: locales must be a non-empty mapping")
            locs = {}
        for loc, d in locs.items():
            loc = str(loc)
            d = d or {}
            tier = d.get("tier")
            if tier not in TIERS:
                problems.append("config locale %s: tier must be one of R, C, P (got %r)" % (loc, tier))
                continue
            if tier in ("R", "C") and not d.get("app"):
                problems.append("config locale %s: tier %s needs app" % (loc, tier))
                continue
            self.locales[loc] = {"app": str(d["app"]) if d.get("app") else None, "tier": tier,
                                 "parent": d.get("parent")}
        for loc, d in list(self.locales.items()):
            if d["tier"] != "P":
                continue
            parent = d["parent"]
            if not parent:
                problems.append("config locale %s: tier P needs parent" % loc)
            elif parent not in self.locales or self.locales[parent]["tier"] not in ("R", "C"):
                problems.append("config locale %s: parent %s must be an R or C locale" % (loc, parent))
        for dev in self.devices.values():
            have = set(dev.promo.locales)
            for loc, d in self.locales.items():
                if d["tier"] in ("R", "C") and loc not in have:
                    problems.append("config device %s: locale %s is not in %s locales "
                                    "(the generator rejects unknown locales)" % (dev.key, loc, dev.promo_path.name))
        copy = raw.get("copy") or {}
        self.copy = copy if isinstance(copy, dict) else {}
        g = raw.get("glossary")
        self.glossary = rel(g, "l10n/glossary.yaml")
        if problems:
            raise ConfigError(problems)

    def tier_locales(self, *tiers):
        return [l for l, d in self.locales.items() if d["tier"] in tiers]

    def app_codes(self, locales):
        codes = []
        for loc in locales:
            code = self.locales[loc]["app"]
            if self.locales[loc]["tier"] == "R" and code not in codes:
                codes.append(code)
        return codes

    def version_dir(self):
        return self.out_dir / self.version


class Ctx:
    def __init__(self, cfg, args, out):
        self.cfg = cfg
        self.args = args
        self.out = out

    def devices(self):
        want = _csv(self.args.devices)
        return [d for k, d in self.cfg.devices.items() if not want or k in want]

    def locales(self, *tiers):
        want = _csv(self.args.locales)
        return [l for l in self.cfg.tier_locales(*tiers) if not want or l in want]

    def shots(self):
        want = _csv(self.args.shots)
        return [s for s in self.cfg.shots if not want or s in want]


CJK_BREAKS = r"[\s、・，,。！？!?：:；;]+"


def _csv(value):
    return [v.strip() for v in str(value or "").split(",") if v.strip()]


# --------------------------------------------------------------------------- #
# Image helpers
# --------------------------------------------------------------------------- #

BOX = Image.Resampling.BOX
LANCZOS = Image.Resampling.LANCZOS


def has_alpha(im):
    return "A" in im.getbands() or "transparency" in im.info


def is_uniform(im, threshold=2.0):
    return ImageStat.Stat(im.convert("L")).stddev[0] < threshold


def statusbar_issue(im, crop_top):
    """True when the top band is not uniform although the promo crops nothing."""
    if crop_top > 0:
        return False
    band_h = max(1, int(im.height * 0.05))
    band = im.convert("L").crop((0, 0, im.width, band_h)).resize((256, band_h), BOX)
    data = band.tobytes()
    for r in range(band_h):
        if statistics.pstdev(data[r * 256:(r + 1) * 256]) > 10:
            return True
    return False


def signature(path):
    with Image.open(path) as im0:
        im = im0.convert("RGB")
    sha = hashlib.sha256(im.tobytes()).hexdigest()
    g = im.convert("L")
    small = g.resize((17, 16), BOX).tobytes()
    bits = 0
    for y in range(16):
        for x in range(16):
            bits = (bits << 1) | (1 if small[y * 17 + x] > small[y * 17 + x + 1] else 0)
    thumb = g.resize((32, 64), BOX).tobytes()
    return {"sha": sha, "dhash": format(bits, "064x"), "thumb": base64.b64encode(thumb).decode("ascii")}


def hamming(a, b):
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def mean_abs_diff(a, b):
    ta, tb = base64.b64decode(a), base64.b64decode(b)
    if not ta or len(ta) != len(tb):
        return 255.0
    return sum(abs(x - y) for x, y in zip(ta, tb)) / len(ta)


def pngs(folder):
    folder = Path(folder)
    return sorted(folder.glob("*.png")) if folder.is_dir() else []


# --------------------------------------------------------------------------- #
# capture
# --------------------------------------------------------------------------- #

PROTO_RE = re.compile(r"\bSTORE (locale-done|locale|step|shot|retry|fail)\b ?(.*)$")


def parse_protocol(line):
    """Return (kind, rest) for a harness protocol line, else None."""
    m = PROTO_RE.search(line)
    if not m:
        return None
    return m.group(1), m.group(2).strip()


class LogSplitter:
    """Writes _run.log and per-locale logs; tracks done/failed locales."""

    def __init__(self, log_dir, append=False):
        self.dir = Path(log_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.append = append
        self.run = open(self.dir / "_run.log", "a" if append else "w", encoding="utf-8")
        self.files = {}
        self.current = None
        self.done = {}
        self.shots = {}
        self.issues = {}
        self.retries = 0

    def _locale_file(self, code):
        if code not in self.files:
            self.files[code] = open(self.dir / ("%s.log" % code), "a" if self.append else "w", encoding="utf-8")
        return self.files[code]

    def feed(self, line):
        line = line.rstrip("\r\n")
        self.run.write(line + "\n")
        ev = parse_protocol(line)
        if ev and ev[0] == "locale":
            self.current = ev[1].split()[0] if ev[1] else None
        if self.current:
            self._locale_file(self.current).write(line + "\n")
        if not ev:
            return
        kind, rest = ev
        code = self.current
        if kind == "locale-done":
            parts = rest.split()
            if parts:
                self.done[parts[0]] = parts[1] if len(parts) > 1 else ""
            self.current = None
        elif kind == "shot" and code:
            self.shots.setdefault(code, []).append(rest.split()[0] if rest else "")
        elif kind == "retry":
            self.retries += 1
            if code:
                self.issues[code] = "retry " + rest
        elif kind == "fail" and code:
            self.issues[code] = "fail " + rest

    def close(self):
        self.run.close()
        for fh in self.files.values():
            fh.close()


def booted_sims():
    """[(udid, name)] of booted simulators."""
    res = subprocess.run(["xcrun", "simctl", "list", "devices", "booted", "-j"],
                         capture_output=True, text=True)
    sims = []
    try:
        data = json.loads(res.stdout or "{}")
    except json.JSONDecodeError:
        return sims
    for devs in (data.get("devices") or {}).values():
        for d in devs:
            if d.get("state") == "Booted":
                sims.append((d["udid"], d.get("name", d["udid"])))
    return sims


def available_sims():
    """[(udid, name)] of the simulators that can boot, or None when simctl cannot say."""
    try:
        res = subprocess.run(["xcrun", "simctl", "list", "devices", "available", "-j"],
                             capture_output=True, text=True)
        data = json.loads(res.stdout or "")
    except (OSError, json.JSONDecodeError):
        return None
    return [(d["udid"], d.get("name", d["udid"]))
            for devs in (data.get("devices") or {}).values() for d in devs if d.get("isAvailable")]


def resolve_sims(devices, out):
    """Point each device at a simulator that can boot; False when one has none.

    A UDID dies with its runtime (an Xcode update removes the old one): the simulator
    recreated under the same name takes over, so no app config has to change."""
    sims = available_sims() if any(d.udid for d in devices) else None
    if sims is None:
        return True  # nothing to check, or simctl is down: the boot will say so
    ok = True
    for dev in devices:
        if not dev.udid or dev.udid in [u for u, _ in sims]:
            continue
        same = [u for u, name in sims if dev.simulator and name == dev.simulator]
        if len(same) == 1:
            out.warn("%s: simulator %s cannot boot, using %s (%s)" % (dev.key, dev.udid, dev.simulator, same[0]))
            dev.udid = same[0]
            continue
        ok = False
        name = dev.simulator or "ASC"
        if same:
            out.err("%s: simulator %s cannot boot and %d others are named %s: set its udid in the config"
                    % (dev.key, dev.udid, len(same), name))
        else:
            out.err("%s: simulator %s (%s) is gone or its iOS runtime was removed. Recreate it under the same "
                    "name: xcrun simctl create \"%s\" \"<device type of %dx%d>\" (types: xcrun simctl list "
                    "devicetypes)" % (dev.key, name, dev.udid, name, dev.size[0], dev.size[1]))
    return ok


BOOT_TIMEOUT_S = 300


def sim_boot(udid, tries=2):
    """Boot and wait. `bootstatus -b` can hang forever: bounded, one restart."""
    for attempt in range(tries):
        subprocess.run(["xcrun", "simctl", "boot", udid], capture_output=True, text=True)
        try:
            # `boot` also fails on a booted simulator: only `bootstatus` tells
            return subprocess.run(["xcrun", "simctl", "bootstatus", udid, "-b"], capture_output=True,
                                  text=True, timeout=BOOT_TIMEOUT_S).returncode == 0
        except subprocess.TimeoutExpired:
            if attempt + 1 < tries:
                sim_shutdown(udid)
    return False


def sim_shutdown(udid):
    subprocess.run(["xcrun", "simctl", "shutdown", udid], capture_output=True, text=True)


# --------------------------------------------------------------------------- #
# the machine's one device slot
# --------------------------------------------------------------------------- #

@contextlib.contextmanager
def device_slot(holder):
    """One capture at a time on this machine, whatever the project: a second
    one waits here. The lock dies with its process."""
    folder = Path(os.environ.get("FSHOTS_LOCK_DIR")
                  or Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "flutterforge")
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / "devices.lock", "a+", encoding="utf-8") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            fh.seek(0)
            print("WARN capture waiting for the device slot, held by %s: do not kill or retry"
                  % (fh.read().strip() or "another capture"), flush=True)
            fcntl.flock(fh, fcntl.LOCK_EX)
        fh.seek(0)
        fh.truncate()
        fh.write("%s pid=%d" % (holder, os.getpid()))
        fh.flush()
        yield


# --------------------------------------------------------------------------- #
# Android emulators
# --------------------------------------------------------------------------- #

EMULATOR_PORT = 5554


def android_tool(folder, name):
    """A tool of the Android SDK, or None."""
    for sdk in (os.environ.get("ANDROID_HOME"), os.environ.get("ANDROID_SDK_ROOT"),
                Path.home() / "Library/Android/sdk"):
        if sdk and (Path(sdk) / folder / name).is_file():
            return str(Path(sdk) / folder / name)
    return shutil.which(name)


def adb(*args, timeout=30):
    """Output of an adb command, or "" when it fails."""
    tool = android_tool("platform-tools", "adb")
    if not tool:
        return ""
    try:
        res = subprocess.run([tool] + list(args), capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return res.stdout.strip() if res.returncode == 0 else ""


def running_emulators():
    """Serials of the emulators adb knows about."""
    return [l.split()[0] for l in adb("devices").splitlines() if l.startswith("emulator-")]


class Emulator:
    """One headless emulator this run booted."""

    def __init__(self, avd, log_path):
        self.avd = avd
        self.serial = "emulator-%d" % EMULATOR_PORT
        self.log_path = Path(log_path)
        self.proc = None

    def boot(self):
        """Start and wait for the package manager; returns a problem or None."""
        tool = android_tool("emulator", "emulator")
        if not tool:
            return "Android emulator not found (set ANDROID_HOME)"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "w", encoding="utf-8") as log:
            self.proc = subprocess.Popen(
                [tool, "-avd", self.avd, "-port", str(EMULATOR_PORT), "-no-window", "-gpu", "host",
                 "-no-snapshot", "-no-audio", "-no-boot-anim"], stdout=log, stderr=subprocess.STDOUT)
        deadline = time.time() + BOOT_TIMEOUT_S
        steady = 0
        while time.time() < deadline:
            if self.proc.poll() is not None:
                return "emulator %s died, see %s" % (self.avd, self.log_path)
            up = (adb("-s", self.serial, "shell", "getprop", "sys.boot_completed") == "1"
                  and adb("-s", self.serial, "shell", "pm", "path", "android"))
            steady = steady + 1 if up else 0
            if steady >= 6:  # the system still restarts services just after boot
                return None
            time.sleep(5)
        return "emulator %s did not boot within %ds, see %s" % (self.avd, BOOT_TIMEOUT_S, self.log_path)

    def shape(self, size, density=None):
        """Portrait at `size` pixels, so one AVD serves phone and tablet sets."""
        for args in (("settings", "put", "system", "accelerometer_rotation", "0"),
                     ("settings", "put", "system", "user_rotation", "0"),
                     ("wm", "size", "%dx%d" % tuple(size)),
                     ("wm", "density", str(density) if density else "reset")):
            adb("-s", self.serial, "shell", *args)
        time.sleep(10)  # the launcher and the status bar relayout

    def stop(self):
        adb("-s", self.serial, "shell", "wm", "size", "reset")
        adb("-s", self.serial, "shell", "wm", "density", "reset")
        adb("-s", self.serial, "emu", "kill")
        if self.proc:
            try:
                self.proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                self.proc.kill()


class BridgeHandler(BaseHTTPRequestHandler):
    """An emulator does not see the Mac's files: the kit sends its shots here
    and can read the harness fixtures under integration_test/."""

    def do_PUT(self):
        parts = unquote(self.path).split("/")[1:]
        if len(parts) != 4 or parts[0] != "out" or not all(re.match(r"^\w[\w.-]*$", x) for x in parts[1:]):
            self.send_error(403)
            return
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        if len(body) != length:
            self.send_error(400)
            return
        target = self.server.capture_dir.joinpath(*parts[1:])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        self._answer(b"")

    def do_GET(self):
        path = unquote(self.path)
        fixtures = (self.server.root / "integration_test").resolve()
        target = (self.server.root / path[len("/repo/"):]).resolve()
        if not path.startswith("/repo/") or fixtures not in target.parents or not target.is_file():
            self.send_error(404)
            return
        self._answer(target.read_bytes())

    def _answer(self, body):
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass


def start_bridge(root, capture_dir):
    """Serve on a free loopback port (10.0.2.2 from the emulator)."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), BridgeHandler)
    server.root, server.capture_dir = Path(root), Path(capture_dir)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


# --------------------------------------------------------------------------- #
# foldable simulators (iPhone Duo)
# --------------------------------------------------------------------------- #
# One simulator, two displays: the pose decides which one an app runs on, and a
# boot always starts folded. Neither simctl nor devicectl can set the pose, so it
# goes through the buttons of Xcode's Device Hub; devicectl reads the result.

POSE_TIMEOUT_S = 150
POSE_SETTLE_S = 6
POSE_READS = 5          # equal readings, 1 s apart, before a state is trusted

# argv: udid, button. Selects the simulator's row, then presses the button.
# Prints "ok", or why not yet (the caller tries again).
DEVICE_HUB_SCRIPT = """
on run argv
  set rowId to "TableRow.Device." & (item 1 of argv)
  set wanted to item 2 of argv
  tell application "System Events"
    if not (exists process "DeviceHub") then return "Device Hub is not running"
    tell process "DeviceHub"
      if (count of windows) is 0 then return "Device Hub has no window"
      set g to UI element 1 of UI element 1 of UI element 1 of UI element 1 of window 1
      set found to false
      repeat with r in rows of outline 1 of scroll area 1 of group 1 of g
        try
          if value of attribute "AXIdentifier" of static text 1 of UI element 1 of r is rowId then
            if not (selected of r) then
              set selected of r to true
              return "selecting the simulator"
            end if
            set found to true
            exit repeat
          end if
        end try
      end repeat
      if not found then return "the simulator is not in Device Hub's sidebar"
      repeat with p in groups of g
        repeat with b in buttons of p
          if help of b is wanted then
            perform action "AXPress" of b
            return "ok"
          end if
        end repeat
      end repeat
      return "no button " & wanted
    end tell
  end tell
end run
"""


def sim_screens(udid):
    """([(native size, is primary, is active)], orientation) of the built-in displays, or None."""
    try:
        res = subprocess.run(["xcrun", "devicectl", "device", "info", "displays", "--device", udid,
                              "--json-output", "-"], capture_output=True, text=True, timeout=30)
        info = json.loads(res.stdout)["result"]
        screens = [(tuple(int(v) for v in d["nativeSize"]), bool(d.get("primary")), bool(d.get("active")))
                   for d in info["displays"] if "integrated" in d.get("type", {})]
        return screens, info["orientation"]["currentDeviceOrientation"]
    except (subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        return None


def pose_button(state, size):
    """Device Hub button that brings the simulator closer to a `size` capture; None when it is there."""
    screens, orientation = state
    native, primary, active = next(s for s in screens if sorted(s[0]) == sorted(size))
    if not active:
        return "Closed" if primary else "Open"
    wanted = ("landscapeLeft", "landscapeRight") if size[0] > size[1] else ("portrait",)
    return None if orientation in wanted else "Rotate Right"


def hub_press(udid, button):
    """Press a Device Hub button for this simulator: "ok" or the reason it did not work."""
    dev_dir = subprocess.run(["xcode-select", "-p"], capture_output=True, text=True).stdout.strip()
    subprocess.run(["open", "-g", "-a", str(Path(dev_dir).parent / "Applications/DeviceHub.app")],
                   capture_output=True, text=True)
    try:
        res = subprocess.run(["osascript", "-", udid, button], input=DEVICE_HUB_SCRIPT,
                             capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        return "Device Hub did not answer"
    return res.stdout.strip() or (res.stderr.strip().splitlines() or ["osascript failed"])[-1]


def sim_pose(udid, size):
    """Put a foldable simulator in the pose that captures `size`. None when done, else the problem.

    Does nothing on a single-display simulator. The active display and the
    orientation flicker for a few seconds after a boot or a fold, hence POSE_READS."""
    state = sim_screens(udid)
    if state is None or len(state[0]) < 2:
        return None
    if not any(sorted(s[0]) == sorted(size) for s in state[0]):
        return "no display of %dx%d (it has %s)" % (
            size[0], size[1], ", ".join("%dx%d" % s[0] for s in state[0]))
    if size[0] > size[1] and any(s[1] and sorted(s[0]) == sorted(size) for s in state[0]):
        # devicectl reports the folded device as portrait however it is rotated
        return "landscape is not supported on the outer display: use a portrait size"
    reads, last, why = 0, "?", "the display did not settle"
    deadline = time.time() + POSE_TIMEOUT_S
    while time.time() < deadline:
        state = sim_screens(udid)
        button = pose_button(state, size) if state else "?"
        reads = reads + 1 if button == last else 1
        last = button
        if reads >= POSE_READS and button != "?":
            if button is None:
                return None
            why = hub_press(udid, button)
            if why == "ok":
                why = "Device Hub's %s button had no effect" % button
                reads = 0
                time.sleep(POSE_SETTLE_S)  # the readings lag a fold or a turn
        time.sleep(1)
    return ("pose not set: %s. Allow this terminal under System Settings > Privacy & Security > "
            "Accessibility, or check Device Hub's Closed/Open and Rotate Right buttons" % why)


def _kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)


def run_process(cmd, cwd, on_line, idle_seconds):
    """Run cmd streaming stdout+stderr to on_line. Returns (rc, reason)."""
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors="replace", bufsize=1, start_new_session=True)
    q = queue.Queue()

    def reader():
        for ln in proc.stdout:
            q.put(ln)
        q.put(None)

    threading.Thread(target=reader, daemon=True).start()
    last = time.monotonic()
    try:
        while True:
            try:
                item = q.get(timeout=1.0)
            except queue.Empty:
                if idle_seconds and time.monotonic() - last > idle_seconds:
                    _kill_group(proc)
                    return None, "idle timeout (no output for %dm)" % (idle_seconds // 60)
                continue
            if item is None:
                break
            last = time.monotonic()
            on_line(item)
        return proc.wait(), None
    finally:
        if proc.poll() is None:
            _kill_group(proc)


def find_capture(folder, shot_id):
    for f in sorted(Path(folder).glob("*.png")) if Path(folder).is_dir() else []:
        m = re.match(r"^\d+_(.+)\.png$", f.name)
        if m and m.group(1) == shot_id:
            return f
    return None


def missing_shots(folder, shots):
    return [s for s in shots if find_capture(folder, s) is None]


def wrong_size(folder, shots, size):
    """First capture of `shots` in `folder` whose pixels differ from `size`, as text (or None).

    The harness captures whatever the simulator shows: a wrong simulator, or a
    foldable one in the other pose, yields a full set at the wrong size."""
    for s in shots:
        f = find_capture(folder, s)
        if f is None:
            continue
        with Image.open(f) as im:
            if im.size != tuple(size):
                return "%s is %dx%d, expected %dx%d (check the simulator and its pose)" % (
                    f.name, im.width, im.height, size[0], size[1])
    return None


def marker_path(cfg, code, dev):
    return cfg.capture_dir / code / dev.key / ".done"


def marker_valid(cfg, code, dev):
    mp = marker_path(cfg, code, dev)
    if not mp.is_file():
        return False
    return not missing_shots(cfg.capture_dir / code / dev.key, cfg.shots)


def flutter_cmd(cfg, dev, codes, shots, bridge=None):
    cmd = ["flutter", "test", cfg.harness, "-d", dev.udid or dev.target,
           "--dart-define=OUT=%s" % cfg.capture_dir,
           "--dart-define=LOCALES=%s" % ",".join(codes),
           "--dart-define=SHOTS=%s" % ",".join(shots),
           "--dart-define=DEVICE=%s" % dev.key,
           "--dart-define=REPO=%s" % cfg.root]
    for k, v in cfg.defines.items():
        cmd.append("--dart-define=%s=%s" % (k, v))
    if bridge:
        cmd.append("--dart-define=FSHOTS_BRIDGE=http://10.0.2.2:%d" % bridge)
    return cmd


class Interrupted(Exception):
    pass


def _fmt_time(seconds):
    return "%dm" % (seconds // 60) if seconds >= 60 else "%ds" % seconds


def capture_device(ctx, dev, codes, shots, stats, live, emulators):
    """Capture one device. `live`: simulators this run has booted and not shut down
    yet; `emulators`: the same for Android, AVD name -> Emulator."""
    cfg, a, out = ctx.cfg, ctx.args, ctx.out
    log_dir = cfg.work_dir / "logs" / dev.key
    unfiltered = not _csv(a.shots)
    if a.fresh:
        for c in codes:
            marker_path(cfg, c, dev).unlink(missing_ok=True)
    # a --shots run recaptures those shots everywhere; markers only skip full runs
    done = set(c for c in codes if not a.fresh and unfiltered and marker_valid(cfg, c, dev))
    todo = [c for c in codes if c not in done]
    failures = {}
    if todo and dev.udid:
        # kept up for this device, unless something else shut it down meanwhile
        booted = dev.udid in live and dev.udid in [udid for udid, _ in booted_sims()]
        live.add(dev.udid)  # also when the boot fails: it may be half up
        if not booted and sim_boot(dev.udid) is False:
            problem = "simulator %s did not boot (refused, or not up within %ds): try " \
                      "xcrun simctl boot %s" % (dev.simulator or "", BOOT_TIMEOUT_S, dev.udid)
        else:
            problem = sim_pose(dev.udid, dev.size)
        if problem:
            out.err("%s: %s" % (dev.key, problem))
            stats["total"] += len(codes)
            stats["done"] += len(done)
            return
    bridge = None
    if todo and dev.avd:
        emulator = emulators.get(dev.avd)
        if emulator is None:
            emulator = emulators[dev.avd] = Emulator(dev.avd, cfg.work_dir / "logs" / ("emulator-%s.log" % dev.avd))
            problem = emulator.boot()
            if problem:
                emulators.pop(dev.avd).stop()  # the next device boots its own
                out.err("%s: %s" % (dev.key, problem))
                stats["total"] += len(codes)
                stats["done"] += len(done)
                return
        emulator.shape(dev.size, dev.density)
        bridge = start_bridge(cfg.root, cfg.capture_dir)
    try:
        _capture_attempts(ctx, dev, codes, shots, stats, todo, done, failures, log_dir, unfiltered,
                          bridge.server_port if bridge else None)
    finally:
        if bridge:
            bridge.shutdown()
            bridge.server_close()


def stays_booted(dev, following):
    """Whether the next device can go on with this one's simulator (a boot is the slow, heavy part).

    Only from a smaller display to a larger one, i.e. unfolding: the folded display
    cannot tell how it is rotated, and a boot is what puts it back in portrait."""
    return (following is not None and following.udid == dev.udid
            and following.size[0] * following.size[1] > dev.size[0] * dev.size[1])


def _capture_attempts(ctx, dev, codes, shots, stats, todo, done, failures, log_dir, unfiltered,
                      bridge=None):
    cfg, a, out = ctx.cfg, ctx.args, ctx.out
    attempt = 0
    stuck = set()
    while todo and attempt <= a.retries:
        if attempt > 0:
            stats["retries"] += 1
        splitter = LogSplitter(log_dir, append=attempt > 0)
        try:
            rc, reason = run_process(flutter_cmd(cfg, dev, todo, shots, bridge), cfg.root, splitter.feed,
                                     int(float(a.idle_timeout) * 60))
        finally:
            splitter.close()
        stats["retries"] += splitter.retries
        for code in list(todo):
            folder = cfg.capture_dir / code / dev.key
            if code in splitter.done:
                miss = missing_shots(folder, shots)
                if miss:
                    failures[code] = "missing shots: %s" % ",".join(miss)
                    continue
                bad = wrong_size(folder, shots, dev.size)
                if bad:
                    # a rerun on the same simulator captures the same size: no retry
                    failures[code] = bad
                    stuck.add(code)
                    continue
                if unfiltered:
                    mp = marker_path(cfg, code, dev)
                    mp.parent.mkdir(parents=True, exist_ok=True)
                    mp.write_text(json.dumps({"shots": shots, "time": datetime.datetime.now().isoformat(
                        timespec="seconds")}), encoding="utf-8")
                done.add(code)
                failures.pop(code, None)
                out.info("capture %s/%s done in %ss" % (dev.key, code, splitter.done[code]))
            else:
                failures[code] = splitter.issues.get(code) or reason or "exit %s without locale-done" % rc
        todo[:] = [c for c in todo if c not in done and c not in stuck]
        attempt += 1
    for code in [c for c in codes if c not in done]:
        per = log_dir / ("%s.log" % code)
        path = per if per.is_file() else log_dir / "_run.log"
        out.err("%s/%s: %s log=%s" % (dev.key, code, failures.get(code, "not run"), path))
    stats["done"] += len(done)
    stats["total"] += len(codes)
    for c in codes:
        folder = cfg.capture_dir / c / dev.key
        stats["shots"] += sum(1 for s in shots if find_capture(folder, s))


def cmd_capture(ctx):
    cfg, a, out = ctx.cfg, ctx.args, ctx.out
    devices = ctx.devices()
    locs = ctx.locales("R")
    codes = cfg.app_codes(locs)
    shots = ctx.shots()
    started = time.time()
    if not cfg.harness:
        out.err("config: harness is required for capture")
        return out.summary(False)
    if not devices or not codes or not shots:
        out.err("nothing to capture (devices/locales/shots filter is empty)")
        return out.summary(False)
    for d in devices:
        if not d.udid and not d.target:
            out.err("config device %s: udid, avd or target is required for capture" % d.key)
            return out.summary(False)
    pending = a.fresh or bool(_csv(a.shots)) or any(not marker_valid(cfg, c, d) for d in devices for c in codes)
    if not pending:
        # everything captured already (resume markers): a captions-only refresh
        # must not touch simulators another session may be using
        n = len(codes) * len(devices)
        shots_n = sum(1 for d in devices for c in codes for s in shots
                      if find_capture(cfg.capture_dir / c / d.key, s))
        return out.summary(devices=len(devices), locales="%d/%d" % (n, n), shots=shots_n,
                           retries=0, time="0s", cached="yes")
    if not resolve_sims(devices, out):
        return out.summary(False)
    hardware = any(d.udid or (d.target or "").startswith("emulator-") for d in devices)
    with device_slot("%s capture" % cfg.root.name) if hardware else contextlib.nullcontext():
        rc, stats = _capture_devices(ctx, devices, codes, shots, hardware)
    if rc:
        return rc
    return out.summary(stats["done"] == stats["total"] and out.errors == 0,
                       devices=len(devices), locales="%d/%d" % (stats["done"], stats["total"]),
                       shots=stats["shots"], retries=stats["retries"],
                       time=_fmt_time(int(time.time() - started)), logs=cfg.work_dir / "logs")


def _capture_devices(ctx, devices, codes, shots, hardware):
    """(exit code, stats), holding the device slot. A code means nothing ran."""
    a, out = ctx.args, ctx.out
    stats = {"retries": 0, "done": 0, "total": 0, "shots": 0}
    try:
        booted = booted_sims() if any(d.udid for d in devices) or any(d.avd for d in devices) else []
    except OSError as exc:
        if any(d.udid for d in devices):
            out.err("simctl unavailable: %s" % exc)
            return out.summary(False), stats
        booted = []
    # an emulator a device names as its `target` was booted for this run
    wanted = {d.target for d in devices if not d.avd}
    others = [s for s in running_emulators() if s not in wanted] if hardware else []
    # fshots always shuts its devices down, so any booted one (ASC ones
    # included) is someone else's run or a leftover: one at a time
    for name in [n for _, n in booted] + others:
        if not a.shutdown_others:
            out.err("busy: %s booted (pass --shutdown-others if it is a leftover)" % name)
            out.summary(False)
            return 3, stats
    for udid, _ in booted:
        sim_shutdown(udid)
    for serial in others:
        adb("-s", serial, "emu", "kill")
    deadline = time.time() + 60  # its port is free only once it is gone
    while others and set(others) & set(running_emulators()) and time.time() < deadline:
        time.sleep(2)
    live, emulators = set(), {}
    old_handlers = {}

    def handler(signum, frame):
        raise Interrupted()

    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(ValueError):
            old_handlers[sig] = signal.signal(sig, handler)
    try:
        for dev, following in zip(devices, devices[1:] + [None]):
            capture_device(ctx, dev, codes, shots, stats, live, emulators)
            if dev.udid in live and not stays_booted(dev, following):
                sim_shutdown(dev.udid)
                live.discard(dev.udid)
            if dev.avd in emulators and (following is None or following.avd != dev.avd):
                emulators.pop(dev.avd).stop()
    except Interrupted:
        out.err("interrupted")
    finally:
        # only devices this run booted: another one could belong to another
        # session (and this command refuses to start then)
        for udid in live:
            sim_shutdown(udid)
        for emulator in emulators.values():
            emulator.stop()
        for sig, h in old_handlers.items():
            signal.signal(sig, h)
    return 0, stats


# --------------------------------------------------------------------------- #
# render
# --------------------------------------------------------------------------- #

def stage_screens(cfg, dev, store_locales, capture_dir, out):
    """Copy NN_<id>.png captures into the promo's screens_dir/<store-locale>/<id>.png."""
    staged = []
    sdir = dev.promo.screens_dir
    for loc in store_locales:
        code = cfg.locales[loc]["app"]
        src = Path(capture_dir) / code / dev.key
        files = [f for f in pngs(src) if "_" in f.name]
        dst = sdir / loc
        if not files:
            out.err("%s/%s: no captures in %s" % (dev.key, loc, src))
            continue
        if dst.exists():
            shutil.rmtree(dst)
        dst.mkdir(parents=True)
        for f in files:
            shutil.copy2(f, dst / f.name.split("_", 1)[1])
        staged.append(loc)
    return staged


def generator_path():
    env = os.environ.get("FSHOTS_GENERATOR")
    if env:
        return Path(env)
    return SCRIPT_DIR.parent / ".agents/skills/store-screenshots/scripts/app_store_promo_generator.py"


def default_workers():
    """Browsers rendering at once: each takes a core and about 400 MB."""
    return max(1, min(4, (os.cpu_count() or 2) // 2))


def generator_cmd(engine, promo_path, locales, out_dir, params=None):
    """Return (cmd, env_extra). `params`: extra generator parameters; empty ones are left out."""
    if engine == "auto":
        engine = "s4m" if shutil.which("s4m") else "uv"
    gen = generator_path()
    loc = ",".join(locales)
    extra = [(k, str(v)) for k, v in (params or {}).items() if v]
    if engine == "s4m":
        cmd = ["s4m", "run", gen.name, str(promo_path), "--param", "locales=%s" % loc]
        for k, v in extra:
            cmd += ["--param", "%s=%s" % (k, v)]
        return cmd + ["--output-dir", str(out_dir)], {}
    cmd = ["uv", "run", "--no-project", "--python", "3.12", "--with", "pillow", "--with", "playwright",
           "python", str(gen), str(promo_path), "--locales", loc]
    for k, v in extra:
        cmd += ["--%s" % k, v]
    return cmd, {"SCRIPT4ME_OUTPUT_DIR": str(out_dir)}


def run_generator(engine, promo_path, locales, out_dir, log_path, params=None, cache_dir=None):
    """Run the generator; returns the newest run dir (or None)."""
    if Path(out_dir).exists():
        shutil.rmtree(out_dir)
    Path(out_dir).mkdir(parents=True)
    cmd, extra = generator_cmd(engine, promo_path, locales, out_dir, params)
    env = dict(os.environ)
    env.update(extra)
    if cache_dir:  # outside out_dir, which is emptied: a re-render does only what changed
        env.setdefault("SCRIPT4ME_CACHE_DIR", str(cache_dir))
    env.pop("SCRIPT4ME_RUN_ID", None)
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "w", encoding="utf-8") as fh:
        try:
            result = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env)
        except OSError as exc:
            fh.write("failed to start generator: %s\n" % exc)
            return None
    run = newest_run(out_dir)
    if result.returncode and run and not qa_issues(run)[0]:
        return None
    return run


def newest_run(out_dir):
    # Script4Me prefixes the script name. The standalone uv engine does not.
    runs = [p.parent for pattern in ("app_store_promo_generator/*/*/qa_report.json", "*/*/qa_report.json")
            for p in Path(out_dir).glob(pattern)]
    return max(runs, key=lambda p: (p.stat().st_mtime, p.name)) if runs else None


def qa_issues(run_dir):
    """(blocking errors as [(locale, slide, message)], warning count)."""
    report = Path(run_dir) / "qa_report.json"
    if not report.is_file():
        return [("*", "*", "qa_report.json missing in %s" % run_dir)], 0
    data = json.loads(report.read_text(encoding="utf-8"))
    errors, warnings = [], 0
    for i in data.get("issues", []):
        if i.get("level") == "error":
            if ASPECT_IGNORED not in i.get("message", ""):
                errors.append((i.get("locale", "*"), i.get("slide", "*"), i.get("message", "")))
        elif i.get("level") == "warning":
            warnings += 1
    return errors, warnings


def install_renders(cfg, dev, run_dir, locales, out, assets=()):
    """Copy <run>/<locale>/*/NN_slide.png -> <out>/<version>/<locale>/<folder>/NN-slide.png."""
    count = 0
    screens, creative = [not assets or group in assets for group in ("screenshots", "creative")]
    for loc in locales:
        sub = Path(run_dir) / loc
        if screens:
            files = sorted(sub.glob("*/*.png")) if sub.is_dir() else []
            if not files:
                out.err("%s/%s: generator produced no images" % (dev.key, loc))
                continue
            if len(files) != dev.promo.expected_count():
                out.err("%s/%s: incomplete render, expected %d images"
                        % (dev.key, loc, dev.promo.expected_count()))
                continue
            dst = cfg.version_dir() / loc / dev.folder
            if dst.exists():
                shutil.rmtree(dst)
            dst.mkdir(parents=True)
            for f in files:
                shutil.copy2(f, dst / f.name.replace("_", "-", 1))
                count += 1
        for name in dev.promo.creative if creative else ():  # <locale>/creative/<asset>.png, shared by every device
            src = sub / ("creative_%s.png" % name)
            if not src.is_file():
                out.err("%s/%s: creative asset %s not rendered" % (dev.key, loc, name))
                continue
            target = cfg.version_dir() / loc / CREATIVE_DIR
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target / ("%s.png" % name))
            count += 1
    return count


def cmd_render(ctx):
    cfg, a, out = ctx.cfg, ctx.args, ctx.out
    devices = ctx.devices()
    locs = ctx.locales("R", "C")
    capdir = Path(a.captures).resolve() if a.captures else cfg.capture_dir
    if not devices or not locs:
        out.err("nothing to render (devices/locales filter is empty)")
        return out.summary(False)
    assets, slides = _csv(a.assets), _csv(a.slides)
    bad = [g for g in assets if g not in RENDER_GROUPS]
    if bad:
        out.err("unknown --assets %s (use %s)" % (",".join(bad), ",".join(RENDER_GROUPS)))
        return out.summary(False)
    if assets == ["creative"]:
        devices = [d for d in devices if d.promo.creative]
        if not devices:
            out.err("no device promo has creative_assets")
            return out.summary(False)
    # a slide selection is a preview: the generator numbers only what it renders
    preview = bool(slides)
    params = {"assets": ",".join(assets or (["screenshots"] if preview else [])), "slides": ",".join(slides),
              "workers": a.workers or default_workers()}
    total_images = total_warn = 0
    skipped = set()
    last_report = ""
    for dev in devices:
        r_locs = [l for l in locs if cfg.locales[l]["tier"] == "R"]
        stage = list(r_locs)
        fb = dev.promo.fallback_locale
        if any(cfg.locales[l]["tier"] == "C" for l in locs) and fb in cfg.locales \
                and cfg.locales[fb]["tier"] == "R" and fb not in stage:
            stage.append(fb)
        staged = stage_screens(cfg, dev, stage, capdir, out)
        gen_locs = [l for l in locs if cfg.locales[l]["tier"] == "C" or l in staged]
        if not gen_locs:
            continue
        work = cfg.work_dir / ("render-%s" % dev.key)
        run = run_generator(a.engine, dev.promo_path, gen_locs, work, cfg.work_dir / ("render-%s.log" % dev.key),
                            params, cfg.work_dir / "cache")
        if run is None:
            out.err("%s: generator produced no run (see %s)" % (dev.key, cfg.work_dir / ("render-%s.log" % dev.key)))
            continue
        errors, warns = qa_issues(run)
        total_warn += warns
        for loc, slide, msg in errors:
            out.err("%s %s %s %s" % (dev.key, loc, slide, msg))
        # a locale with an error keeps its previous set; the others are installed.
        # An error that names no locale of this run blocks them all.
        failed = {loc for loc, _, _ in errors}
        ready = [] if failed - set(gen_locs) else [l for l in gen_locs if l not in failed]
        skipped.update(l for l in gen_locs if l not in ready)
        if not preview:
            total_images += install_renders(cfg, dev, run, ready, out, assets)
        if (run / "qa_report.md").is_file():
            last_report = run / "qa_report.md"
    fields = OrderedDict(devices=len(devices), locales=len(locs), images=total_images, warnings=total_warn)
    if skipped:
        fields["not_installed"] = ",".join(l for l in locs if l in skipped)
    if preview:
        fields["preview"] = "not-installed"
    return out.summary(report=last_report, **fields)


# --------------------------------------------------------------------------- #
# copy-parents
# --------------------------------------------------------------------------- #

def cmd_copy_parents(ctx):
    cfg, out = ctx.cfg, ctx.out
    vdir = cfg.version_dir()
    want_dev = _csv(ctx.args.devices)
    copied = 0
    locs = ctx.locales("P")
    for loc in locs:
        parent = cfg.locales[loc]["parent"]
        src, dst = vdir / parent, vdir / loc
        if not src.is_dir():
            out.err("%s: parent folder missing: %s" % (loc, src))
            continue
        if not want_dev:
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
            copied += sum(1 for _ in dst.rglob("*") if _.is_file())
            continue
        folders = [dev.folder for dev in ctx.devices()]
        if any(dev.promo.creative for dev in ctx.devices()):
            folders.append(CREATIVE_DIR)
        for folder in folders:
            s, d = src / folder, dst / folder
            if not s.is_dir():
                out.err("%s/%s: parent folder missing: %s" % (loc, folder, s))
                continue
            if d.exists():
                shutil.rmtree(d)
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(s, d)
            copied += sum(1 for _ in d.rglob("*") if _.is_file())
    return out.summary(locales=len(locs), files=copied)


# --------------------------------------------------------------------------- #
# qa
# --------------------------------------------------------------------------- #

def check_image(path, size, label, out, kind, alpha=True):
    """Size, alpha and blank checks. Returns the opened (loaded) image or None.

    Captures are RGBA by nature (the render-view layer); only the rendered store
    images must be opaque, so callers pass alpha=False for captures."""
    try:
        im = Image.open(path)
        im.load()
    except Exception as exc:  # noqa: BLE001
        out.err("%s %s unreadable (%s)" % (kind, label, exc))
        return None
    if im.size != tuple(size):
        out.err("%s %s size %dx%d expected %dx%d" % (kind, label, im.width, im.height, size[0], size[1]))
    if alpha and has_alpha(im):
        out.err("%s %s has alpha channel" % (kind, label))
    if is_uniform(im):
        out.err("%s %s blank/near-uniform" % (kind, label))
    return im


def cmd_qa(ctx):
    cfg, a, out = ctx.cfg, ctx.args, ctx.out
    n_cap = n_ren = 0
    devices = ctx.devices()
    shots = ctx.shots()
    if a.no_captures:
        pass
    elif not cfg.capture_dir.is_dir():
        out.warn("capture dir absent: %s" % cfg.capture_dir)
    else:
        for code in cfg.app_codes(ctx.locales("R")):
            for dev in devices:
                folder = cfg.capture_dir / code / dev.key
                for sid in shots:
                    f = find_capture(folder, sid)
                    label = "%s/%s/%s" % (code, dev.key, sid)
                    if f is None:
                        out.err("capture missing %s" % label)
                        continue
                    n_cap += 1
                    im = check_image(f, dev.size, "%s/%s/%s" % (code, dev.key, f.name), out, "capture", alpha=False)
                    if im is not None and statusbar_issue(im, dev.promo.crop_top(sid)):
                        out.warn("capture %s/%s/%s statusbar: top band not uniform and promo crop top is 0"
                                 % (code, dev.key, f.name))
    for loc in ctx.locales("R", "C", "P"):
        for dev in devices:
            folder = cfg.version_dir() / loc / dev.folder
            if not folder.is_dir():
                hint = " (run copy-parents)" if cfg.locales[loc]["tier"] == "P" else ""
                out.err("missing %s/%s%s" % (loc, dev.folder, hint))
                continue
            files = pngs(folder)
            expected = dev.promo.expected_count()
            if len(files) != expected:
                out.err("render %s/%s count %d expected %d" % (loc, dev.folder, len(files), expected))
            for f in files:
                n_ren += 1
                check_image(f, dev.size, "%s/%s/%s" % (loc, dev.folder, f.name), out, "render")
        for name in sorted({n for dev in devices for n in dev.promo.creative}):
            f = cfg.version_dir() / loc / CREATIVE_DIR / ("%s.png" % name)
            if not f.is_file():
                out.err("missing %s/%s/%s.png" % (loc, CREATIVE_DIR, name))
                continue
            n_ren += 1
            check_image(f, CREATIVE_SIZES.get(name, (0, 0)), "%s/%s/%s.png" % (loc, CREATIVE_DIR, name), out, "render")
    return out.summary(captures=n_cap, renders=n_ren, errors=out.errors, warnings=out.warnings)


# --------------------------------------------------------------------------- #
# accept / diff
# --------------------------------------------------------------------------- #

def render_files(ctx):
    """{rel path: Path} of current renders for R/C locales x devices.

    Tier-P folders are byte copies of their parent (copy-parents; qa checks them),
    so the baseline, diff and sheet leave them out: a refresh review stays small."""
    cfg = ctx.cfg
    vdir = cfg.version_dir()
    files = {}
    for loc in ctx.locales("R", "C"):
        for dev in ctx.devices():
            for f in pngs(vdir / loc / dev.folder):
                files["%s/%s/%s" % (loc, dev.folder, f.name)] = f
    return files


def cmd_accept(ctx):
    cfg, out = ctx.cfg, ctx.out
    files = render_files(ctx)
    if not files:
        out.err("no renders under %s" % cfg.version_dir())
        return out.summary(False, count=0)
    target = cfg.version_dir() / "accepted.json"
    sigs = {}
    if target.is_file() and (_csv(ctx.args.devices) or _csv(ctx.args.locales)):
        sigs = json.loads(target.read_text(encoding="utf-8")).get("files", {})
    for rel, f in files.items():
        sigs[rel] = signature(f)
    data = {"version": cfg.version, "time": datetime.datetime.now().isoformat(timespec="seconds"), "files": sigs}
    target.write_text(json.dumps(data), encoding="utf-8")
    return out.summary(count=len(files), baseline=target)


def find_baseline(cfg):
    own = cfg.version_dir() / "accepted.json"
    if own.is_file():
        return own
    others = [p for p in cfg.out_dir.glob("*/accepted.json") if p.parent.name != cfg.version]
    return max(others, key=lambda p: p.stat().st_mtime) if others else None


def cmd_diff(ctx):
    cfg, a, out = ctx.cfg, ctx.args, ctx.out
    base_path = find_baseline(cfg)
    if base_path is None:
        out.err("no baseline (run accept)")
        return out.summary(False)
    base = json.loads(base_path.read_text(encoding="utf-8")).get("files", {})
    cur = render_files(ctx)
    wanted_locs = set(ctx.locales("R", "C"))
    wanted_folders = set(d.folder for d in ctx.devices())
    base = {k: v for k, v in base.items()
            if k.split("/")[0] in wanted_locs and k.split("/")[1] in wanted_folders}
    changed, new, gone, noise, same = [], [], [], [], 0
    for rel in sorted(cur):
        if rel not in base:
            new.append(rel)
            out.line("new %s" % rel)
            continue
        sig = signature(cur[rel])
        b = base[rel]
        if sig["sha"] == b["sha"]:
            same += 1
            continue
        dh = hamming(sig["dhash"], b["dhash"])
        mad = mean_abs_diff(sig["thumb"], b["thumb"])
        if dh <= a.noise_dh and mad <= a.noise_mad:
            noise.append(rel)
        else:
            changed.append({"path": rel, "dh": dh, "mad": round(mad, 2)})
            out.line("changed %s dh=%d mad=%.1f" % (rel, dh, mad))
    for rel in sorted(base):
        if rel not in cur:
            gone.append(rel)
            out.line("gone %s" % rel)
    cfg.work_dir.mkdir(parents=True, exist_ok=True)
    (cfg.work_dir / "diff.json").write_text(json.dumps({
        "baseline": str(base_path), "version": cfg.version, "base_dir": str(cfg.version_dir()),
        "time": datetime.datetime.now().isoformat(timespec="seconds"),
        "changed": changed, "new": new, "gone": gone, "noise": noise, "same": same}, indent=1), encoding="utf-8")
    return out.summary(changed=len(changed), new=len(new), gone=len(gone), noise=len(noise),
                       same=same, baseline=base_path)


# --------------------------------------------------------------------------- #
# sheet
# --------------------------------------------------------------------------- #

def _font(size=13):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # old Pillow
        return ImageFont.load_default()


def _thumb(path, height):
    with Image.open(path) as im:
        im = im.convert("RGB")
        w = max(1, round(im.width * height / im.height))
        return im.resize((w, height), LANCZOS, reducing_gap=2.0)


def _text_w(draw, text, font):
    return draw.textlength(text, font=font)


def _fit(draw, text, font, width):
    while text and _text_w(draw, text, font) > width:
        text = text[:-2] + "~" if len(text) > 2 else text[:-1]
    return text


def build_grid_sheet(items, per_row=8, thumb_h=360, max_width=1600):
    """items: [(label1, label2, path)] -> RGB image."""
    font = _font(13)
    thumbs = [_thumb(p, thumb_h) for _, _, p in items]
    # cells fit the widest thumb (iPad thumbs are wider than iPhone ones) and the
    # column count shrinks so the sheet stays within max_width
    cell_w = max(max(t.width for t in thumbs), 130) + 8
    cols = max(1, min(per_row, len(items), (max_width - 8) // cell_w))
    rows = (len(items) + cols - 1) // cols
    label_h = 38
    sheet = Image.new("RGB", (cols * cell_w + 8, rows * (thumb_h + label_h + 8) + 8), (243, 244, 246))
    d = ImageDraw.Draw(sheet)
    for i, ((l1, l2, _), t) in enumerate(zip(items, thumbs)):
        x = 8 + (i % cols) * cell_w
        y = 8 + (i // cols) * (thumb_h + label_h + 8)
        sheet.paste(t, (x, y))
        d.text((x, y + thumb_h + 4), _fit(d, l1, font, cell_w - 8), fill=(20, 20, 20), font=font)
        d.text((x, y + thumb_h + 20), _fit(d, l2, font, cell_w - 8), fill=(90, 90, 90), font=font)
    return sheet


def build_all_sheet(ctx):
    cfg = ctx.cfg
    rows = []
    for dev in ctx.devices():
        for loc in ctx.locales("R", "C"):
            files = pngs(cfg.version_dir() / loc / dev.folder)
            if files:
                rows.append(("%s %s" % (loc, dev.key), files, dev))
    if not rows:
        return None
    label_w = 118
    most = max(len(f) for _, f, _ in rows)
    ratio = max(d.size[0] / d.size[1] for _, _, d in rows)
    avail = 1600 - label_w - 8
    th = min(220, int(avail / most / ratio) - 4)
    th = max(th, 60)
    font = _font(13)
    thumb_rows = [[_thumb(f, th) for f in files] for _, files, _ in rows]
    width = label_w + 8 + max(sum(t.width + 4 for t in r) for r in thumb_rows)
    sheet = Image.new("RGB", (min(width, 1600), len(rows) * (th + 6) + 8), (243, 244, 246))
    d = ImageDraw.Draw(sheet)
    for ri, ((label, _, _), ths) in enumerate(zip(rows, thumb_rows)):
        y = 4 + ri * (th + 6)
        d.text((6, y + th // 2 - 6), _fit(d, label, font, label_w - 8), fill=(20, 20, 20), font=font)
        x = label_w
        for t in ths:
            sheet.paste(t, (x, y))
            x += t.width + 4
    return sheet


def cmd_sheet(ctx):
    cfg, a, out = ctx.cfg, ctx.args, ctx.out
    target = cfg.work_dir / "sheet.jpg"
    cfg.work_dir.mkdir(parents=True, exist_ok=True)
    omitted = 0
    if a.all:
        sheet = build_all_sheet(ctx)
        n = 0 if sheet is None else 1
        shown = "all"
    else:
        dj = cfg.work_dir / "diff.json"
        if not dj.is_file():
            out.err("no diff.json (run diff first)")
            return out.summary(False)
        data = json.loads(dj.read_text(encoding="utf-8"))
        base = Path(data.get("base_dir") or cfg.version_dir())
        rels = sorted([c["path"] for c in data.get("changed", [])] + list(data.get("new", [])))
        groups = OrderedDict()
        for rel in rels:
            f = base / rel
            if not f.is_file():
                continue
            key = hashlib.sha1(f.read_bytes()).hexdigest()
            groups.setdefault(key, []).append(rel)
        items = []
        for rels_g in groups.values():
            locs = [r.split("/")[0] for r in rels_g]
            parts = rels_g[0].split("/")
            label = locs[0] + ("(+%s)" % ",+".join(locs[1:]) if len(locs) > 1 else "")
            items.append((label, "%s %s" % (parts[1], parts[2][:-4]), base / rels_g[0]))
        omitted = max(0, len(items) - 48)
        items = items[:48]
        n = len(items)
        sheet = build_grid_sheet(items) if items else None
        shown = n
    if sheet is None:
        target.unlink(missing_ok=True)
        return out.summary(shots=0)
    sheet.save(target, "JPEG", quality=80)
    return out.summary(shots=shown, omitted=omitted, path=target, size="%dx%d" % sheet.size)


# --------------------------------------------------------------------------- #
# fonts + copy-check
# --------------------------------------------------------------------------- #

def default_font_dirs():
    env = os.environ.get("FSHOTS_FONT_DIRS")
    if env:
        return [Path(p) for p in env.split(os.pathsep) if p]
    return [Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library/Fonts",
            Path("/System/Library/AssetsV2")]


def default_font_cache():
    env = os.environ.get("FSHOTS_FONT_CACHE")
    return Path(env) if env else Path.home() / ".cache/fshots/fonts.json"


class FontIndex:
    """Installed fonts: family name -> faces, lazily read cmaps."""

    EXTS = {".ttf", ".otf", ".ttc", ".otc"}

    def __init__(self, dirs=None, cache_path=None):
        self.dirs = [Path(d) for d in (dirs if dirs is not None else default_font_dirs())]
        self.cache_path = Path(cache_path) if cache_path else default_font_cache()
        self._families = None
        self._cmaps = {}
        self._any = {}

    def _read_names(self, path):
        from fontTools.ttLib import TTCollection, TTFont
        faces = []
        try:
            if path.suffix.lower() in (".ttc", ".otc"):
                coll = TTCollection(str(path), lazy=True)
                fonts = list(coll.fonts)
            else:
                fonts = [TTFont(str(path), lazy=True)]
            for i, font in enumerate(fonts):
                names = set()
                for rec in font["name"].names:
                    if rec.nameID in (1, 16):
                        with contextlib.suppress(Exception):
                            names.add(rec.toUnicode().strip().lower())
                faces.append([i, sorted(n for n in names if n)])
        except Exception:  # noqa: BLE001
            return []
        return faces

    def _load(self):
        if self._families is not None:
            return
        cache = {}
        with contextlib.suppress(Exception):
            cache = json.loads(self.cache_path.read_text(encoding="utf-8"))
        fresh, dirty = {}, False
        for d in self.dirs:
            if not d.is_dir():
                continue
            for root, _, names in os.walk(str(d)):
                for name in names:
                    p = Path(root) / name
                    if p.suffix.lower() not in self.EXTS:
                        continue
                    try:
                        mtime = p.stat().st_mtime
                    except OSError:
                        continue
                    key = str(p)
                    hit = cache.get(key)
                    if hit and hit.get("m") == mtime:
                        fresh[key] = hit
                    else:
                        fresh[key] = {"m": mtime, "faces": self._read_names(p)}
                        dirty = True
        if dirty or set(cache) != set(fresh):
            with contextlib.suppress(Exception):
                self.cache_path.parent.mkdir(parents=True, exist_ok=True)
                merged = dict(cache)
                merged.update(fresh)
                self.cache_path.write_text(json.dumps(merged), encoding="utf-8")
        self._families = {}
        self._faces = []
        for key, entry in fresh.items():
            for idx, names in entry["faces"]:
                self._faces.append((key, idx))
                for n in names:
                    self._families.setdefault(n, []).append((key, idx))

    def cmap(self, path, idx=0):
        k = (str(path), idx)
        if k not in self._cmaps:
            from fontTools.ttLib import TTFont
            try:
                font = TTFont(str(path), fontNumber=idx, lazy=True)
                self._cmaps[k] = frozenset(font.getBestCmap().keys())
            except Exception:  # noqa: BLE001
                self._cmaps[k] = frozenset()
        return self._cmaps[k]

    def family_cmap(self, name):
        self._load()
        cps = set()
        for path, idx in self._families.get(name.strip().lower(), []):
            cps |= self.cmap(path, idx)
        return cps

    def installed_covers(self, cp):
        self._load()
        if cp not in self._any:
            self._any[cp] = any(cp in self.cmap(p, i) for p, i in self._faces)
        return self._any[cp]


def width_of(text):
    text = text.replace("*", "").replace("\\n", "").replace("\n", "")
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in text)


def _font_cfg(theme, role):
    fonts = theme.get("fonts") or {}

    def base(r):
        d = {"family": None, "files": [], "fallback": list(DEFAULT_FALLBACK), "by_locale": {}}
        d.update(fonts.get(r) or {})
        return d

    if role == "kicker":
        d = base("body")
        d.update(fonts.get("kicker") or {})
        return d
    return base(role)


def _lookup_locale(mapping, locale):
    if not mapping:
        return None
    if locale in mapping:
        return mapping[locale]
    return mapping.get(locale.split("-")[0].split("_")[0])


def font_stack(promo, role, locale, index, cache):
    """(stack cmap set, label) for the role in the locale (mirrors the generator)."""
    key = (id(promo), role, locale)
    if key in cache:
        return cache[key]
    font = _font_cfg(promo.theme, role)
    override = _lookup_locale(font.get("by_locale"), locale)
    cps = set()
    primary = set()  # glyphs of the theme's own font files
    if override:
        names = list(override)
    else:
        names = list(font.get("fallback") or [])
        src = _font_cfg(promo.theme, "body" if role == "kicker" else role)
        files = [promo.rel(f) for f in src.get("files") or []]
        files = [f for f in files if f.is_file()]
        for f in files:
            primary |= index.cmap(f, 0)
        cps |= primary
        # with files, the family name is the generator's @font-face: an installed
        # font of the same name is not what renders (a Latin subset file would pass
        # on the coverage of the full system family)
        if font.get("family") and not (files and font.get("family") == src.get("family")):
            names.insert(0, font["family"])
    for n in names:
        if n and n not in GENERIC_FAMILIES:
            cps |= index.family_cmap(n)
    cache[key] = cps
    cache[("primary",) + key] = primary
    return cps


def glyph_chars(text):
    text = text.replace("\\n", "\n")
    out = set()
    for c in text:
        if c == "*":
            continue
        cat = unicodedata.category(c)
        if cat[0] in ("C", "Z") or 0xFE00 <= ord(c) <= 0xFE0F:
            continue
        out.add(c)
    return out


def check_fonts(promo, locale, slide_id, field, role, text, index, cache, out):
    stack = font_stack(promo, role, locale, index, cache)
    tofu, mixed = [], []
    for c in sorted(glyph_chars(text)):
        cp = ord(c)
        if cp in stack:
            continue
        (mixed if index.installed_covers(cp) else tofu).append(cp)
    # a font file with only some of a text's letters (a Latin subset lacking Polish
    # ogoneks) draws the others in the next font, in the middle of a word
    primary = cache.get(("primary", id(promo), role, locale)) or set()
    letters = [c for c in glyph_chars(text) if unicodedata.category(c).startswith("L")]
    missing = sorted(ord(c) for c in letters if ord(c) not in primary)
    if primary and missing and len(missing) < len(letters):
        out.warn("%s %s.%s split-font %s" % (locale, slide_id, field, ",".join("U+%04X" % c for c in missing)))
    if tofu:
        out.err("%s %s.%s tofu %s" % (locale, slide_id, field, ",".join("U+%04X" % c for c in tofu)))
    if mixed:
        out.warn("%s %s.%s fallback-font %s" % (locale, slide_id, field, ",".join("U+%04X" % c for c in mixed)))


def load_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def entry_parts(entry):
    return entry if isinstance(entry, list) else [entry]


def cmd_copy_check(ctx, font_index=None):
    cfg, a, out = ctx.cfg, ctx.args, ctx.out
    copy_cfg = cfg.copy
    devices = ctx.devices()
    locales = ctx.locales("R", "C")
    if not devices:
        out.err("no devices")
        return out.summary(False)
    first = devices[0].promo
    sources = list(copy_cfg.get("sources") or ([first.fallback_locale] if first.fallback_locale else []))
    ratios = copy_cfg.get("budget") or {}
    by_layout = copy_cfg.get("budget_by_layout") or {}
    cjk_units = int(copy_cfg.get("cjk_line_units", 22))
    banned_extra = copy_cfg.get("banned_terms") or {}
    banned_cache = {}
    glossary_terms = []
    if cfg.glossary.is_file():
        try:
            g = yaml.safe_load(cfg.glossary.read_text(encoding="utf-8")) or {}
            glossary_terms = [str(t) for t in (g.get("do_not_translate") or [])]
        except yaml.YAMLError as exc:
            out.err("glossary unreadable: %s" % str(exc).splitlines()[0])
    index = font_index or FontIndex()
    font_cache = {}
    seen = set()
    src_data = {}

    def copy_file(promo, loc):
        d = promo.copy_dir
        return d / ("%s.json" % loc) if d else None

    def load_loc(promo, loc):
        key = (str(promo.copy_dir), loc)
        if key not in src_data:
            f = copy_file(promo, loc)
            try:
                src_data[key] = load_json(f) if f and f.is_file() else None
            except (ValueError, OSError):
                src_data[key] = "invalid"
        return src_data[key]

    def emit(kind, text):
        if text in seen:
            return
        seen.add(text)
        (out.err if kind == "err" else out.warn)(text)

    primary = sources[0] if sources else None
    for dev in devices:
        promo = dev.promo
        if promo.copy_dir is None:
            emit("err", "%s: promo has no copy_dir" % dev.promo_path.name)
            continue
        prim_data = load_loc(promo, primary) if primary else None
        slides = list(promo.slides)
        feature = promo.data.get("feature_graphic")
        if feature:
            slides.append({"id": feature.get("copy", "feature"),
                           "layout": feature.get("layout", "feature_split"),
                           "text": {**(feature.get("text") or {}), "position": "left",
                                    "max_lines": feature.get("max_lines", 3)}})
        for name, asset in promo.creative.items():
            if asset.get("copy") and asset["copy"] not in [s.get("id") for s in slides]:
                slides.append({"id": asset["copy"], "layout": "creative_%s" % name,
                               "text": {"max_lines": asset.get("max_lines", 3), **(asset.get("text") or {}),
                                        "position": "center"}})
        if primary and not isinstance(prim_data, dict):
            emit("err", "source %s: copy file missing or invalid in %s" % (primary, promo.copy_dir))
            prim_data = None
        for loc in locales:
            f = copy_file(promo, loc)
            data = load_loc(promo, loc)
            if data == "invalid":
                emit("err", "%s: invalid JSON %s" % (loc, f))
                continue
            if data is None:
                emit("err", "%s: copy file missing %s" % (loc, f))
                continue
            lang = loc.split("-")[0].lower()
            is_source = loc in sources
            if lang not in banned_cache:
                banned_cache[lang] = banned_patterns(lang, banned_extra)
            banned = banned_cache[lang]
            for slide in slides:
                sid = slide.get("id")
                layout = slide.get("layout", "hero")
                tcfg = promo.text_cfg(slide)
                if tcfg.get("position") == "none":
                    continue
                if sid not in data:
                    emit("err", "%s %s: slide missing (local copy required)" % (loc, sid))
                    continue
                entry = data[sid]
                parts = entry_parts(entry)
                span = 2 if layout == "panorama" else int(slide.get("span", 1))
                if span > 1 and not isinstance(entry, list):
                    emit("err", "%s %s: panorama needs a list of %d entries" % (loc, sid, span))
                    continue
                if span == 1 and isinstance(entry, list):
                    emit("err", "%s %s: unexpected list (slide is not a panorama)" % (loc, sid))
                    continue
                if isinstance(entry, list) and len(parts) != span:
                    emit("err", "%s %s: expected %d entries, got %d" % (loc, sid, span, len(parts)))
                    continue
                prim_parts = []
                if prim_data and sid in prim_data:
                    prim_parts = entry_parts(prim_data[sid])
                for pi, part in enumerate(parts):
                    tag = sid if len(parts) == 1 else "%s[%d]" % (sid, pi)
                    if not isinstance(part, dict):
                        emit("err", "%s %s: entry must be an object" % (loc, tag))
                        continue
                    pp = prim_parts[pi] if pi < len(prim_parts) and isinstance(prim_parts[pi], dict) else None
                    if not is_source and pp:
                        def _texts(d):
                            vals = []
                            for k in KNOWN_FIELDS:
                                v = d.get(k)
                                vals += [x for x in (v if isinstance(v, list) else [v]) if isinstance(x, str)]
                            return " ".join(vals)
                        # every number the source writes in digits must survive; extra digits
                        # are fine (a source may spell "Three" where ja writes 3)
                        got = numbers_in(_texts(part))
                        lost = []
                        for n in numbers_in(_texts(pp)):
                            if n in got:
                                got.remove(n)
                            else:
                                lost.append(n)
                        if lost:
                            emit("err", "%s %s: %s's number(s) %s missing (captions must match the app)"
                                 % (loc, tag, primary, ",".join(lost)))
                    for field in ("kicker", "headline", "sub", "labels"):
                        val = part.get(field)
                        for txt in (val if isinstance(val, list) else [val]):
                            if not isinstance(txt, str):
                                continue
                            plain = txt.replace("*", "").replace("\\n", " ")
                            for pat in banned:
                                m = pat.search(plain)
                                if m:
                                    emit("warn", "%s %s.%s: policy wording '%s' (ranking, price, promotion or call to "
                                         "action)" % (loc, tag, field, m.group(0)))
                    required = (set(pp.keys()) & set(KNOWN_FIELDS) if pp else set()) | {"headline"}
                    for field in sorted(required):
                        if field not in part:
                            emit("err", "%s %s.%s: field missing" % (loc, tag, field))
                    for field, val in part.items():
                        where = "%s %s.%s" % (loc, tag, field)
                        if field not in KNOWN_FIELDS:
                            emit("warn", "%s unknown field" % where)
                            continue
                        if field == "labels":
                            if not isinstance(val, list) or not val or not all(
                                    isinstance(v, str) and v.strip() for v in val):
                                emit("err", "%s: must be a non-empty list of non-empty strings" % where)
                                continue
                            if pp and isinstance(pp.get("labels"), list) and len(pp["labels"]) != len(val):
                                emit("err", "%s: %d labels, source has %d" % (where, len(val), len(pp["labels"])))
                            for lv in val:
                                check_fonts(promo, loc, tag, field, "body", lv, index, font_cache, _Prefix(emit))
                            continue
                        if not isinstance(val, str) or not val.strip():
                            emit("err", "%s: empty or not a string" % where)
                            continue
                        norm = val.replace("\\n", "\n")
                        if val.count("*") % 2:
                            emit("err", "%s: unbalanced *" % where)
                        if "\n" in norm:
                            if norm.startswith("\n") or norm.endswith("\n"):
                                emit("err", "%s: line break at start/end" % where)
                            if re.search(r"[ \t]\n|\n[ \t]", norm):
                                emit("err", "%s: space next to line break" % where)
                            limit = tcfg.get("sub_max_lines", 2) if field == "sub" else tcfg.get("max_lines", 3)
                            if field in ("headline", "sub") and len(norm.split("\n")) > int(limit):
                                emit("err", "%s: %d lines, max %s" % (where, len(norm.split("\n")), limit))
                        elif field == "headline" and lang in ("ja", "zh"):
                            # ja headlines use word-break:keep-all (no wrap inside a run: the
                            # generator shrinks the whole headline) and zh breaks mid-word, so a
                            # segment between break points must fit one line. 22 units (11
                            # full-width chars) fit at full size on the comic_bubble layouts.
                            seg = max(width_of(x) for x in re.split(CJK_BREAKS, val) if x) if val else 0
                            if seg > cjk_units:
                                emit("err", "%s: %s headline run w=%d needs an explicit \\n (max %d per line)"
                                     % (where, lang, seg, cjk_units))
                        # width budget
                        if not is_source:
                            mx = (by_layout.get(layout) or {}).get(field)
                            if mx is None and field in ratios:
                                widths = []
                                for sl in sources:
                                    sd = load_loc(promo, sl)
                                    if isinstance(sd, dict) and sid in sd:
                                        sp = entry_parts(sd[sid])
                                        if pi < len(sp) and isinstance(sp[pi], dict) and isinstance(
                                                sp[pi].get(field), str):
                                            widths.append(width_of(sp[pi][field]))
                                if widths:
                                    mx = max(widths) * float(ratios[field])
                            w = width_of(val)
                            if mx is not None and w > mx:
                                emit("err", "%s: over budget w=%d max=%g" % (where, w, mx))
                        # glossary
                        if not is_source and pp and isinstance(pp.get(field), str):
                            for term in glossary_terms:
                                if re.search(r"(?<!\w)%s(?!\w)" % re.escape(term), pp[field]) and term not in val:
                                    emit("err", "%s: glossary term '%s' missing" % (where, term))
                        role = {"headline": "headline", "sub": "body", "kicker": "kicker"}[field]
                        check_fonts(promo, loc, tag, field, role, val, index, font_cache, _Prefix(emit))
    return out.summary(locales=len(locales), errors=out.errors, warnings=out.warnings)


class _Prefix:
    """Adapter so check_fonts can use the deduplicating emit()."""

    def __init__(self, emit):
        self._emit = emit

    def err(self, text):
        self._emit("err", text)

    def warn(self, text):
        self._emit("warn", text)


# --------------------------------------------------------------------------- #
# kit / status / refresh
# --------------------------------------------------------------------------- #

def kit_source():
    return SCRIPT_DIR.parent / ".agents/skills/store-screenshots/kit/store_kit.dart"


def cmd_kit(ctx):
    cfg, a, out = ctx.cfg, ctx.args, ctx.out
    src = kit_source()
    dst = cfg.root / "integration_test/support/store_kit.dart"
    if not src.is_file():
        out.err("kit source missing: %s" % src)
        return out.summary(False)
    same = dst.is_file() and dst.read_bytes() == src.read_bytes()
    if a.check:
        if not same:
            out.err("drift: %s differs from kit" % dst)
        return out.summary(action="ok" if same else "drift")
    if same:
        return out.summary(action="unchanged")
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    return out.summary(action="copied", path=dst)


def _age(path):
    secs = max(0, int(time.time() - path.stat().st_mtime))
    for unit, n in (("d", 86400), ("h", 3600), ("m", 60)):
        if secs >= n:
            return "%d%s" % (secs // n, unit)
    return "%ds" % secs


def cmd_status(ctx):
    cfg, out = ctx.cfg, ctx.out
    codes = cfg.app_codes(ctx.locales("R"))
    base = find_baseline(cfg)
    bl = "none" if base is None else "%s age=%s" % ("own" if base.parent.name == cfg.version else base.parent.name,
                                                       _age(base))
    for dev in ctx.devices():
        captured = sum(1 for c in codes if marker_valid(cfg, c, dev))
        parts = ["captured=%d/%d" % (captured, len(codes))]
        for tier in TIERS:
            locs = ctx.locales(tier)
            have = sum(1 for l in locs if pngs(cfg.version_dir() / l / dev.folder))
            parts.append("%s=%d/%d" % (tier, have, len(locs)))
        out.line("status %s %s baseline=%s" % (dev.key, " ".join(parts), bl))
    return out.summary(True, version=cfg.version)


def cmd_refresh(ctx):
    cfg, out = ctx.cfg, ctx.out
    ok = True
    initial = find_baseline(cfg) is None
    stages = [("capture", cmd_capture), ("render", cmd_render), ("copy-parents", cmd_copy_parents),
              ("qa", cmd_qa)]
    if not initial:
        stages.append(("diff", cmd_diff))
    stages.append(("sheet", cmd_sheet))
    for name, fn in stages:
        if name == "sheet":
            ctx.args.all = initial
        sub = Ctx(cfg, ctx.args, Out(name, ctx.args.verbose))
        rc = fn(sub)
        if rc != 0:
            ok = False
            if name in ("capture", "render"):
                break
    sheet = cfg.work_dir / "sheet.jpg"
    return out.summary(ok, baseline="initial" if initial else "existing",
                       sheet=sheet if sheet.is_file() else "none")


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

COMMANDS = {
    "capture": cmd_capture, "render": cmd_render, "copy-parents": cmd_copy_parents, "qa": cmd_qa,
    "accept": cmd_accept, "diff": cmd_diff, "sheet": cmd_sheet, "copy-check": cmd_copy_check,
    "kit": cmd_kit, "refresh": cmd_refresh, "status": cmd_status,
}


def extract_opt(argv, name):
    """Remove `--name VALUE` / `--name=VALUE` from argv; return (value, rest)."""
    rest, value, i = [], None, 0
    while i < len(argv):
        a = argv[i]
        if a == name and i + 1 < len(argv):
            value = argv[i + 1]
            i += 2
            continue
        if a.startswith(name + "="):
            value = a[len(name) + 1:]
            i += 1
            continue
        rest.append(a)
        i += 1
    return value, rest


def build_parser():
    p = argparse.ArgumentParser(prog="fshots", description="Scripted store screenshot pipeline.")
    sub = p.add_subparsers(dest="cmd", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--devices", default="")
    common.add_argument("--locales", default="")
    common.add_argument("--shots", default="")
    common.add_argument("-v", "--verbose", action="store_true")
    common.add_argument("--fresh", action="store_true")
    common.add_argument("--shutdown-others", action="store_true")
    common.add_argument("--idle-timeout", type=float, default=12.0)
    common.add_argument("--retries", type=int, default=1)
    common.add_argument("--captures", default=None)
    common.add_argument("--assets", default="")
    common.add_argument("--slides", default="")
    common.add_argument("--workers", type=int, default=0)
    common.add_argument("--engine", choices=("s4m", "uv", "auto"), default="auto")
    common.add_argument("--no-captures", action="store_true")
    common.add_argument("--noise-dh", type=int, default=3)
    common.add_argument("--noise-mad", type=float, default=1.0)
    common.add_argument("--all", action="store_true")
    common.add_argument("--check", action="store_true")
    for name in COMMANDS:
        sub.add_parser(name, parents=[common])
    return p


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    root_opt, argv = extract_opt(argv, "--root")
    config_opt, argv = extract_opt(argv, "--config")
    args = build_parser().parse_args(argv)
    root = Path(root_opt or os.getcwd()).resolve()
    cfg_path = Path(config_opt) if config_opt else root / "store_shots.yaml"
    out = Out(args.cmd, args.verbose)
    try:
        cfg = Cfg(root, cfg_path)
    except ConfigError as exc:
        for pr in exc.problems:
            print("ERR " + (pr if pr.startswith("config") else "config " + pr), flush=True)
        print("FSHOTS %s fail config-errors=%d" % (args.cmd, len(exc.problems)), flush=True)
        return 2
    for key, known, what in ((args.devices, cfg.devices, "device"), (args.locales, cfg.locales, "locale"),
                             (args.shots, cfg.shots, "shot")):
        bad = [v for v in _csv(key) if v not in known]
        if bad:
            print("ERR config unknown %s: %s" % (what, ",".join(bad)), flush=True)
            print("FSHOTS %s fail" % args.cmd, flush=True)
            return 2
    return COMMANDS[args.cmd](Ctx(cfg, args, out))


if __name__ == "__main__":
    sys.exit(main())
