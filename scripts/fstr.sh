#!/usr/bin/env bash

# Add localized strings to Flutter .arb files and regenerate localization files
# Usage: fstr.sh [--update] <keyName> <frString> <enString> [<keyName> <fr> <en>]... [projectPath]
#
# Any number of key/FR/EN triples is validated together, written in one pass,
# and followed by a single `flutter gen-l10n`.
#
# Validates that the FR and EN strings parse as ICU messages and use the same
# arguments (name and kind) before touching either file (gen-l10n rejects
# mismatches), writes both arb files, then regenerates. Requires: uv, flutter.
#
# --update changes the text of keys that already exist in both files, keeping
# their position and @key metadata. It is a flag, not a word: a key may be
# named "update".
#
# --rename <old> <new> [--apply] [projectPath] renames a key in EVERY ARB file
# and in the Dart code (references resolved by the analyzer through
# scripts/fdart.dart). Without --apply it prints the exact edit list and writes
# nothing; see scripts/internal/rename.py.

set -e

# Colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color
# Colours only on an interactive terminal: agents, pipes and CI get plain text
# (ANSI escapes are pure noise in a captured log). NO_COLOR is honoured too.
if [ ! -t 1 ] || [ -n "${NO_COLOR:-}" ]; then
  GREEN=''; BLUE=''; RED=''; YELLOW=''; NC=''
fi

# Check arguments: triples, optionally followed by the project path.
usage() {
    echo "Usage: fstr.sh [--update] <keyName> <frString> <enString> [<keyName> <fr> <en>]... [projectPath]"
    echo ""
    echo "  keyName     - lowerCamelCase localization key (e.g. dashboardWelcome)"
    echo "  frString    - French translation (source of truth)"
    echo "  enString    - English translation"
    echo "  projectPath - Flutter project (defaults to the current directory)"
    echo "  --update    - change existing keys (FR and EN) instead of adding new ones"
    echo "  --rename old new [--apply] [projectPath]"
    echo "              - rename a key everywhere (preview by default; --apply writes)"
    echo ""
    echo "Example:"
    echo "  fstr.sh myNewKey \"Bonjour\" \"Hello\""
    echo "  fstr.sh titleKey \"Titre\" \"Title\" bodyKey \"Corps\" \"Body\""
}
if [ "${1:-}" = "--rename" ]; then
    shift
    RENAME_APPLY=""
    RENAME_ARGS=()
    for arg in "$@"; do
        if [ "$arg" = "--apply" ]; then
            RENAME_APPLY="--apply"
        else
            RENAME_ARGS+=("$arg")
        fi
    done
    if [ ${#RENAME_ARGS[@]} -lt 2 ] || [ ${#RENAME_ARGS[@]} -gt 3 ]; then
        usage
        exit 1
    fi
    RENAME_ROOT="${RENAME_ARGS[2]:-.}"
    RENAME_ROOT=$(cd "$RENAME_ROOT" 2>/dev/null && pwd) || {
        echo -e "${RED}Error: Project path '${RENAME_ARGS[2]:-.}' does not exist${NC}"
        exit 1
    }
    RENAME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    exec uv run --no-project --with 'pyyaml>=6' python "$RENAME_DIR/internal/rename.py" \
        "$RENAME_ROOT" "${RENAME_ARGS[0]}" "${RENAME_ARGS[1]}" $RENAME_APPLY
fi
MODE=add
if [ "${1:-}" = "--update" ]; then
    MODE=update
    shift
fi
if [ $# -lt 3 ] || [ $(( $# % 3 )) -eq 2 ]; then
    usage
    exit 1
fi
PROJECT_PATH="."
if [ $(( $# % 3 )) -eq 1 ]; then
    PROJECT_PATH="${!#}"
fi
TRIPLES=()
while [ $# -ge 3 ]; do
    TRIPLES+=("$1" "$2" "$3")
    shift 3
done

# Resolve to absolute path
PROJECT_PATH=$(cd "$PROJECT_PATH" 2>/dev/null && pwd) || {
    echo -e "${RED}Error: Project path '$PROJECT_PATH' does not exist${NC}"
    exit 1
}

L10N_DIR="$PROJECT_PATH/lib/core/l10n"
FR_FILE="$L10N_DIR/app_localizations_fr.arb"
EN_FILE="$L10N_DIR/app_localizations_en.arb"

# Check if files exist
if [ ! -f "$FR_FILE" ]; then
    echo -e "${RED}Error: French ARB file not found at $FR_FILE${NC}"
    exit 1
fi

if [ ! -f "$EN_FILE" ]; then
    echo -e "${RED}Error: English ARB file not found at $EN_FILE${NC}"
    exit 1
fi

# Validate + add (or update) the keys in both files. Nothing is written unless
# both files parse as strict JSON (no trailing commas, no duplicate keys), both
# roots are JSON objects, the keys are absent from BOTH files (present in both
# for --update), and the FR/EN messages parse with the same (argument, kind)
# set. Each destination is then replaced from a staged temp file beside it:
# the two replacements are not a single atomic transaction, but a failure
# during preparation leaves both files untouched.
if [ "$MODE" = "update" ]; then
    echo -e "${BLUE}Validating and updating $(( ${#TRIPLES[@]} / 3 )) key(s)...${NC}"
else
    echo -e "${BLUE}Validating and adding $(( ${#TRIPLES[@]} / 3 )) key(s)...${NC}"
fi
# Exact previous bytes, so a failing gen-l10n can be rolled back.
BACKUP_DIR="$(mktemp -d)"
trap 'rm -rf "$BACKUP_DIR"' EXIT
cp -p "$FR_FILE" "$BACKUP_DIR/fr.arb"
cp -p "$EN_FILE" "$BACKUP_DIR/en.arb"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FSTR_SCRIPTS="$SCRIPT_DIR" FSTR_MODE="$MODE" FSTR_ROOT="$PROJECT_PATH" \
uv run --no-project --with 'pyyaml>=6' python - "$FR_FILE" "$EN_FILE" "${TRIPLES[@]}" <<'EOF'
import json
import os
import re
import sys
import tempfile

sys.path.insert(0, os.environ["FSTR_SCRIPTS"])
from internal import arb as arbio  # noqa: E402
from internal import icu  # noqa: E402

update = os.environ["FSTR_MODE"] == "update"
fr_file, en_file = sys.argv[1], sys.argv[2]
triples = [tuple(sys.argv[i:i + 3]) for i in range(3, len(sys.argv), 3)]

def fail(msg):
    print(f"\n[!] {msg}", file=sys.stderr)
    sys.exit(1)

try:
    settings = arbio.l10n_settings(os.environ["FSTR_ROOT"])
except arbio.SettingsError as e:
    fail(str(e))

def kinds_of(key, label, value):
    nodes, err = icu.parse_icu(value, settings["relax"], settings["escaping"])
    if err is not None:
        fail(f"The {label} message for '{key}' is not a valid ICU message: {err}\n"
             f"    {label}: {value!r}")
    return icu.arg_kinds(nodes)

def describe(kinds):
    return ", ".join(f"{n} ({k})" for n, k in sorted(kinds.items())) or "none"

seen = set()
new_kinds = {}
for key, fr_value, en_value in triples:
    # Key must be a valid Dart identifier (gen-l10n generates a getter from it)
    problem = arbio.key_error(key)
    if problem:
        fail(problem)
    if key in seen:
        fail(f"Key '{key}' is given twice.")
    seen.add(key)
    # FR and EN must parse and use identical arguments (name and kind), or
    # gen-l10n will fail later
    fr_kinds = kinds_of(key, "FR", fr_value)
    en_kinds = kinds_of(key, "EN", en_value)
    if fr_kinds != en_kinds:
        fail(
            f"Argument mismatch between FR and EN strings for '{key}':\n"
            f"    FR: {describe(fr_kinds)}\n"
            f"    EN: {describe(en_kinds)}"
        )
    new_kinds[key] = en_kinds

def load(path):
    """Strict JSON parse: values preserved verbatim, duplicate keys rejected
    so reserialization can never silently discard a translation."""
    data, err = arbio.load_strict(path)
    if err is not None:
        if err.startswith("duplicate key"):
            name = err[len("duplicate key "):].strip('"')
            fail(f"Duplicate JSON key '{name}' in {path}.\n"
                 f"Fix the file manually, then retry.")
        if err == "root is not a JSON object":
            fail(f"Root of {path} is not a JSON object.")
        fail(f"{err} (in {path})\nFix the file manually, then retry.")
    return data

def serialize(path, data):
    """Serialize to a staged temp file beside the destination; returns its path."""
    directory = os.path.dirname(path)
    fd, temp_path = tempfile.mkstemp(
        prefix=os.path.basename(path) + '.tmp-', dir=directory
    )
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write('\n')
    except Exception:
        os.unlink(temp_path)
        raise
    return temp_path

# Validate BOTH files before writing either.
fr_data = load(fr_file)
en_data = load(en_file)

for key, fr_value, en_value in triples:
    if update:
        if key not in fr_data or key not in en_data:
            fail(f"Key '{key}' does not exist in both ARB files; "
                 f"add it with ./scripts/fstr.sh {key} \"...\" \"...\"")
        for path, data in ((fr_file, fr_data), (en_file, en_data)):
            meta = data.get("@" + key)
            if isinstance(meta, dict) and isinstance(meta.get("placeholders"), dict):
                declared = set(meta["placeholders"])
                used = set(new_kinds[key])
                if declared != used:
                    fail(
                        f"The new text of '{key}' uses arguments "
                        f"{sorted(used) or 'none'} but '@{key}.placeholders' in "
                        f"{os.path.basename(path)} declares {sorted(declared) or 'none'}.\n"
                        f"    Edit '@{key}.placeholders' in the ARB files first, then retry."
                    )
    else:
        if key in fr_data:
            fail(f"Key '{key}' already exists in {os.path.basename(fr_file)}.")
        if key in en_data:
            fail(f"Key '{key}' already exists in {os.path.basename(en_file)}.")

# Insertion order: keep every existing entry (values and @key metadata). New
# keys are appended; updated keys keep their position.
for key, fr_value, en_value in triples:
    fr_data[key] = fr_value
    en_data[key] = en_value

fr_tmp = serialize(fr_file, fr_data)
try:
    en_tmp = serialize(en_file, en_data)
except Exception:
    os.unlink(fr_tmp)
    raise

# Both serializations succeeded — replace the destinations.
os.replace(fr_tmp, fr_file)
os.replace(en_tmp, en_file)

for key, fr_value, en_value in triples:
    print(f"    {key}: FR {fr_value!r} / EN {en_value!r}")
EOF

# Regenerate localization files
echo -e "${BLUE}Regenerating localization files...${NC}"
cd "$PROJECT_PATH"
if ! flutter gen-l10n; then
    echo ""
    cp -p "$BACKUP_DIR/fr.arb" "$FR_FILE"
    cp -p "$BACKUP_DIR/en.arb" "$EN_FILE"
    echo -e "${RED}Error: 'flutter gen-l10n' FAILED (check the message syntax, e.g. ICU plural/select).${NC}"
    echo -e "${YELLOW}    Both ARB files were restored to their previous content; nothing was changed.${NC}"
    exit 1
fi

if [ "$MODE" = "update" ]; then
    TOTAL_ARB=$(ls "$L10N_DIR"/*.arb | wc -l | tr -d ' ')
    echo "FSTR ok updated=$(( ${#TRIPLES[@]} / 3 )) other_locales_unchanged=$(( TOTAL_ARB - 2 ))"
    echo "Other locales keep their old text: ./scripts/farb.sh diff --lang <xx> --json lists what to retranslate."
else
    echo -e "${GREEN}✓ Added $(( ${#TRIPLES[@]} / 3 )) localization key(s).${NC}"
fi
