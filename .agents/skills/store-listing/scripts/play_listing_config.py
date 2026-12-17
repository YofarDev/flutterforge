"""Google Play folder conventions shared by the standalone inventory and FlutterForge's fplay."""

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
