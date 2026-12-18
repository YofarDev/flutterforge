"""Google Play listing conventions shared by the standalone inventory and FlutterForge's fplay."""

import re

LOCALE_RE = r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*"
SCREENSHOT_TYPES = ("phoneScreenshots", "sevenInchScreenshots", "tenInchScreenshots",
                    "tvScreenshots", "wearScreenshots")
DEFAULT_IMAGE_DIRS = {"phone": "phoneScreenshots", "tablet7": "sevenInchScreenshots",
                      "tablet10": "tenInchScreenshots"}
LABEL = {"phoneScreenshots": "phone", "sevenInchScreenshots": "tablet7",
         "tenInchScreenshots": "tablet10", "tvScreenshots": "tv", "wearScreenshots": "wear",
         "featureGraphic": "feature", "icon": "icon"}


class ConfigError(Exception):
    def __init__(self, problems):
        super().__init__("; ".join(problems))
        self.problems = problems


def image_dirs(dirs):
    """Resolve the folder -> Play image type mapping shared with listing_status."""
    if dirs is None:
        return dict(DEFAULT_IMAGE_DIRS)
    if not isinstance(dirs, dict):
        raise ConfigError(["config image_dirs: expected a mapping folder -> image type"])
    problems = []
    result = {}
    for folder, kind in dirs.items():
        if kind not in SCREENSHOT_TYPES:
            problems.append("config image_dirs.%s: %s is not one of %s"
                            % (folder, kind, ", ".join(SCREENSHOT_TYPES)))
        else:
            result[str(folder)] = kind
    if len(set(result.values())) != len(result):
        problems.append("config image_dirs: two folders map to the same image type")
    if problems:
        raise ConfigError(problems)
    return result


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


DIR_FILES = {"title": "title.txt", "shortDescription": "short_description.txt",
             "fullDescription": "full_description.txt", "video": "video.txt"}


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
