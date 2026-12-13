"""ARB file helpers shared by farb.py and fstr.sh.

Strict JSON loading (duplicate keys, non-JSON constants, non-object root) and
the l10n.yaml settings that matter to message parsing. Stdlib only, except
l10n_settings, which imports PyYAML lazily.
"""

import json
import os


class SettingsError(Exception):
    """l10n.yaml is unreadable or malformed."""


class DuplicateKeyError(Exception):
    pass


def _reject_constant(value):
    raise ValueError("non-JSON numeric constant %s" % value)


def _pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise DuplicateKeyError(k)
        out[k] = v
    return out


def load_strict(path):
    """Return (dict, None) or (None, error message)."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
        data = json.loads(text, object_pairs_hook=_pairs, parse_constant=_reject_constant)
    except DuplicateKeyError as e:
        return None, "duplicate key %s" % json.dumps(str(e.args[0]), ensure_ascii=False)
    except (ValueError, UnicodeDecodeError, OSError) as e:
        return None, "invalid JSON: %s" % e
    if not isinstance(data, dict):
        return None, "root is not a JSON object"
    return data, None


def l10n_settings(root):
    """Settings from <root>/l10n.yaml with gen-l10n defaults.

    Returns {"arb_dir", "template", "relax", "escaping"}; raises SettingsError.
    """
    import yaml

    settings = {}
    l10n_path = os.path.join(root, "l10n.yaml")
    if os.path.isfile(l10n_path):
        try:
            with open(l10n_path, "r", encoding="utf-8") as f:
                settings = yaml.safe_load(f) or {}
        except (yaml.YAMLError, OSError) as e:
            raise SettingsError("invalid l10n.yaml: %s" % e)
        if not isinstance(settings, dict):
            raise SettingsError("invalid l10n.yaml: root must be a mapping")
    arb_dir = settings.get("arb-dir", "lib/l10n")
    template = settings.get("template-arb-file", "app_en.arb")
    if not isinstance(arb_dir, str) or not isinstance(template, str):
        raise SettingsError("invalid l10n.yaml: arb-dir and template-arb-file must be strings")
    return {
        "arb_dir": arb_dir,
        "template": template,
        "relax": settings.get("relax-syntax", False) is True,
        "escaping": settings.get("use-escaping", False) is True,
    }
