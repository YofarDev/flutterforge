"""Merge translator batch files into one ARB file, in template key order.

Usage (from the app root):
  uv run --no-project python -I .agents/skills/app-localization/merge_batches.py \
      <arb-dir>/<template>.arb <arb-dir>/<prefix>_<locale>.arb <locale> [batch-dir]

batch-dir defaults to .dart_tool/farb/<locale>/ and holds batch_*.json files, each a flat
JSON object {"key": "translation"}. Later batches override earlier ones and the existing
target file. Output: "@@locale" first, then every translated message key in template order.
Keys unknown to the template, non-string values and target "@key" metadata are dropped
and listed. Run ./scripts/farb.sh check --lang <locale> afterwards.
"""

import glob
import json
import os
import sys
import tempfile


def die(message: str) -> None:
    print(f"merge_batches: {message}", file=sys.stderr)
    sys.exit(2)


def strict_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def load(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle, object_pairs_hook=strict_pairs)
    except (OSError, ValueError) as error:
        die(f"{path}: {error}")
    if not isinstance(data, dict):
        die(f"{path}: root is not a JSON object")
    return data


def main() -> None:
    if len(sys.argv) not in (4, 5):
        die("usage: merge_batches.py <template.arb> <target.arb> <locale> [batch-dir]")
    template_path, target_path, locale = sys.argv[1:4]
    batch_dir = sys.argv[4] if len(sys.argv) == 5 else os.path.join(".dart_tool", "farb", locale)

    template = load(template_path)
    message_keys = [key for key in template if not key.startswith("@")]
    known = set(message_keys)

    merged = {}
    dropped = []
    sources = []
    if os.path.exists(target_path):
        sources.append(target_path)
    batches = sorted(glob.glob(os.path.join(batch_dir, "batch_*.json")))
    if not batches:
        die(f"no batch_*.json files in {batch_dir}")
    sources.extend(batches)

    for path in sources:
        for key, value in load(path).items():
            if key.startswith("@"):
                continue
            if key not in known:
                dropped.append(f"{os.path.basename(path)}:{key} (not in template)")
            elif not isinstance(value, str):
                dropped.append(f"{os.path.basename(path)}:{key} (value is not a string)")
            else:
                merged[key] = value

    output = {"@@locale": locale}
    for key in message_keys:
        if key in merged:
            output[key] = merged[key]

    directory = os.path.dirname(os.path.abspath(target_path))
    handle, temp_path = tempfile.mkstemp(prefix=".merge-", suffix=".arb", dir=directory)
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        json.dump(output, out, ensure_ascii=False, indent=2)
        out.write("\n")
    os.replace(temp_path, target_path)

    missing = len(message_keys) - (len(output) - 1)
    print(f"merge_batches: wrote {len(output) - 1}/{len(message_keys)} keys to {target_path} "
          f"from {len(batches)} batch file(s); {missing} still missing")
    for line in dropped:
        print(f"merge_batches: dropped {line}")


if __name__ == "__main__":
    main()
