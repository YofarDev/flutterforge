"""fstr --rename: rename a localization key everywhere, resolved before writing.

Run by fstr.sh as
    python rename.py <projectRoot> <oldKey> <newKey> [--apply]

The plan (ARB edits for every locale, plus the Dart references resolved by
`scripts/fdart.dart l10n-refs`) is computed by one function, `build_plan`, for
the preview and for --apply alike. --apply then verifies that nothing changed
since planning, backs up the touched files, writes, runs `flutter gen-l10n` and
`dart analyze`, and on failure restores only the files that still hold exactly
what the rename wrote.

Test seam: FSTR_RENAME_HOOK_BEFORE_WRITE is a shell command run between the
final hash check and the first write (tests use it to simulate a concurrent
edit).
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/..")
from internal import arb as arbio  # noqa: E402

FDART = "scripts/fdart.dart"
SNAPSHOT = ".dart_tool/flutterforge/fdart.dill"


class RenameError(Exception):
    """A refusal or failure with a message for the user; nothing was changed."""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


# --- ARB edits ----------------------------------------------------------------


def top_level_keys(text):
    """[(key, start, end)] of every top-level key literal of a JSON object.

    The text is already known to be strict JSON, so a plain scan is enough.
    """
    depth = 0
    out = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c == '"':
            j = i + 1
            while text[j] != '"':
                if text[j] == "\\":
                    j += 1
                j += 1
            k = j + 1
            while k < n and text[k] in " \t\r\n":
                k += 1
            if depth == 1 and k < n and text[k] == ":":
                out.append((json.loads(text[i:j + 1]), i, j + 1))
            i = j + 1
            continue
        if c in "{[":
            depth += 1
        elif c in "}]":
            depth -= 1
        i += 1
    return out


def plan_arb(root, settings, old, new):
    """{path: (original bytes, [(start, end, replacement)])} for the ARB files
    that hold `old`. Refuses when `new` exists in any ARB file."""
    arb_dir = os.path.join(root, settings["arb_dir"])
    if not os.path.isdir(arb_dir):
        raise RenameError("The ARB directory %s does not exist." % settings["arb_dir"])
    files = sorted(
        os.path.join(arb_dir, name) for name in os.listdir(arb_dir) if name.endswith(".arb")
    )
    template = os.path.join(arb_dir, settings["template"])
    if template not in files:
        raise RenameError("The template ARB file %s does not exist." % settings["template"])
    edits = {}
    collisions = []
    for path in files:
        data, err = arbio.load_strict(path)
        label = os.path.relpath(path, root)
        if err is not None:
            raise RenameError("%s (in %s)\n    Fix the file manually, then retry." % (err, label))
        for candidate in (new, "@" + new):
            if candidate in data:
                collisions.append("%s already has '%s'" % (label, candidate))
        if old not in data and "@" + old not in data:
            continue
        raw = read_bytes(path)
        text = raw.decode("utf-8")
        spans = []
        for key, start, end in top_level_keys(text):
            if key == old:
                spans.append((start, end, json.dumps(new)))
            elif key == "@" + old:
                spans.append((start, end, json.dumps("@" + new)))
        edits[path] = (raw, spans)
    if collisions:
        raise RenameError(
            "'%s' already exists, rename refused:\n    %s" % (new, "\n    ".join(collisions))
        )
    template_data, _ = arbio.load_strict(template)
    if old not in template_data:
        raise RenameError(
            "Key '%s' does not exist in the template %s." % (old, settings["template"])
        )
    return edits


# --- The analyzer ---------------------------------------------------------------


def _stamp(root):
    digest = hashlib.sha256()
    for name in (FDART, "pubspec.lock"):
        path = os.path.join(root, name)
        digest.update(read_bytes(path) if os.path.isfile(path) else b"")
    return digest.hexdigest()


def fdart_command(root):
    """`dart <kernel snapshot>` when a current snapshot can be had, else
    `dart run scripts/fdart.dart`. A cold `dart run` compiles the analyzer for
    about 5 s; the snapshot starts in 0.2 s and is rebuilt when fdart.dart or
    pubspec.lock changes."""
    snapshot = os.path.join(root, SNAPSHOT)
    stamp_file = snapshot + ".stamp"
    stamp = _stamp(root)
    current = False
    if os.path.isfile(snapshot) and os.path.isfile(stamp_file):
        with open(stamp_file, "r", encoding="utf-8") as f:
            current = f.read().strip() == stamp
    if not current:
        os.makedirs(os.path.dirname(snapshot), exist_ok=True)
        if os.path.isfile(snapshot):
            os.unlink(snapshot)
        result = subprocess.run(
            ["dart", "compile", "kernel", FDART, "-o", snapshot],
            cwd=root, capture_output=True, text=True,
        )
        if result.returncode == 0 and os.path.isfile(snapshot):
            with open(stamp_file, "w", encoding="utf-8") as f:
                f.write(stamp + "\n")
            current = True
    if current:
        return ["dart", snapshot]
    return ["dart", "run", FDART]


def dart_refs(root, key):
    if not os.path.isfile(os.path.join(root, FDART)):
        raise RenameError("%s is missing." % FDART)
    result = subprocess.run(
        fdart_command(root) + ["l10n-refs", key, "--json"],
        cwd=root, capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RenameError(
            "fdart l10n-refs failed (exit %d):\n%s"
            % (result.returncode, (result.stderr or result.stdout).rstrip())
        )
    try:
        refs = json.loads(result.stdout)
    except ValueError as e:
        raise RenameError("fdart l10n-refs printed invalid JSON: %s" % e)
    if not isinstance(refs, dict) or not isinstance(refs.get("edits"), list):
        raise RenameError("fdart l10n-refs printed an unexpected JSON shape.")
    return refs


# --- Planning -------------------------------------------------------------------


def tree_hashes(root, settings):
    """Content hash of every ARB file and every Dart file of lib/ and test/
    (the generated folder excluded: it is rewritten by gen-l10n)."""
    skip = None
    if settings["output_dir"]:
        skip = os.path.normpath(os.path.join(root, settings["output_dir"]))
    hashes = {}
    arb_dir = os.path.join(root, settings["arb_dir"])
    for folder in (arb_dir, os.path.join(root, "lib"), os.path.join(root, "test")):
        for base, dirs, names in os.walk(folder):
            if os.path.normpath(base) == skip:
                dirs[:] = []
                continue
            for name in names:
                if name.endswith((".dart", ".arb")):
                    path = os.path.join(base, name)
                    hashes[path] = sha(read_bytes(path))
    return hashes


def u16(text):
    return text.encode("utf-16-le")


def plan_dart(root, refs, old):
    """{path: (original bytes, [(offset, length)])}, offsets in UTF-16 units."""
    edits = {}
    for e in refs["edits"]:
        path = os.path.normpath(os.path.join(root, e["file"]))
        if os.path.commonpath([root, path]) != root:
            raise RenameError("fdart returned a file outside the project: %s" % e["file"])
        edits.setdefault(path, []).append((int(e["offset"]), int(e["length"])))
    out = {}
    for path, spans in edits.items():
        raw = read_bytes(path)
        data = u16(raw.decode("utf-8"))
        want = u16(old)
        seen = set()
        for offset, length in spans:
            if offset in seen:
                raise RenameError("fdart returned %s:%d twice." % (path, offset))
            seen.add(offset)
            if length != len(old) or data[2 * offset:2 * (offset + length)] != want:
                raise RenameError(
                    "%s offset %d does not hold '%s' (the file changed or fdart is wrong); "
                    "re-run the preview." % (os.path.relpath(path, root), offset, old)
                )
        out[path] = (raw, sorted(spans))
    return out


def line_col(root, refs_edits):
    return {(e["file"], e["offset"]): (e["line"], e["col"]) for e in refs_edits}


def build_plan(root, old, new):
    """The one planning code path, shared by the preview and --apply."""
    settings = arbio.l10n_settings(root)
    before = tree_hashes(root, settings)
    arb = plan_arb(root, settings, old, new)
    refs = dart_refs(root, old)
    if tree_hashes(root, settings) != before:
        raise RenameError("Files changed while the plan was computed; re-run the preview.")
    dart = plan_dart(root, refs, old)
    touched = dict.fromkeys(list(arb) + list(dart))
    for path in touched:
        touched[path] = before.get(path) or sha(read_bytes(path))
    return {
        "settings": settings,
        "arb": arb,
        "dart": dart,
        "refs": refs,
        "hashes": touched,
        "analyze_before": None,
    }


def render_preview(root, plan, old, new):
    rel = lambda p: os.path.relpath(p, root)  # noqa: E731
    lines = ["FSTR preview rename %s -> %s (nothing written; add --apply)" % (old, new)]
    lines.append("ARB files (%d):" % len(plan["arb"]))
    for path, (_, spans) in sorted(plan["arb"].items()):
        lines.append("  %s: %d key(s) renamed" % (rel(path), len(spans)))
    where = line_col(root, plan["refs"]["edits"])
    lines.append("Dart edits (%d in %d file(s)):" % (
        sum(len(s) for _, s in plan["dart"].values()), len(plan["dart"])))
    for path, (_, spans) in sorted(plan["dart"].items()):
        for offset, _length in spans:
            line, col = where.get((rel(path).replace(os.sep, "/"), offset), ("?", "?"))
            lines.append("  %s:%s:%s" % (rel(path), line, col))
    lines.extend(manual_lines(plan))
    return "\n".join(lines)


def manual_lines(plan):
    manual = plan["refs"].get("manual") or []
    if not manual:
        return []
    out = ["To check by hand (listed, never edited):"]
    for m in manual:
        out.append("  %s:%s:%s [%s] %s" % (m["file"], m["line"], m["col"], m["kind"], m.get("text", "")))
    return out


# --- Writing --------------------------------------------------------------------


def apply_arb(raw, spans):
    text = raw.decode("utf-8")
    for start, end, replacement in sorted(spans, reverse=True):
        text = text[:start] + replacement + text[end:]
    return text.encode("utf-8")


def apply_dart(raw, spans, old, new):
    data = u16(raw.decode("utf-8"))
    for offset, length in sorted(spans, reverse=True):
        data = data[:2 * offset] + u16(new) + data[2 * (offset + length):]
    return data.decode("utf-16-le").encode("utf-8")


def write_atomic(path, data):
    directory = os.path.dirname(path)
    fd, temp = tempfile.mkstemp(prefix=os.path.basename(path) + ".tmp-", dir=directory)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        shutil.copymode(path, temp)
        os.replace(temp, path)
    except Exception:
        if os.path.exists(temp):
            os.unlink(temp)
        raise


def analyze_errors(root):
    """ERROR lines of `dart analyze` over lib/ and test/, or None if it could
    not run at all."""
    folders = [f for f in ("lib", "test") if os.path.isdir(os.path.join(root, f))]
    result = subprocess.run(
        ["dart", "analyze", "--format=machine"] + folders,
        cwd=root, capture_output=True, text=True,
    )
    if result.returncode not in (0, 1, 2, 3):
        return None
    return [l for l in (result.stdout + result.stderr).splitlines() if l.startswith("ERROR|")]


def run_gen_l10n(root):
    return subprocess.run(["flutter", "gen-l10n"], cwd=root).returncode == 0


def restore(root, backups, written, plan):
    """Restore the files that still hold exactly what the rename wrote."""
    restored, left = [], []
    for path in written:
        original = backups[path]
        rel = os.path.relpath(path, root)
        try:
            current = sha(read_bytes(path))
        except OSError:
            left.append(rel)
            continue
        if current == written[path]:
            write_atomic(path, original)
            restored.append(rel)
        else:
            left.append(rel)
    return restored, left


def apply_plan(root, old, new, plan):
    settings = plan["settings"]
    # Baseline analyzer errors, so only NEW errors fail the rename.
    baseline = analyze_errors(root)
    # Final check, right before writing: nothing touched may have changed.
    hook = os.environ.get("FSTR_RENAME_HOOK_BEFORE_WRITE")
    if hook:
        subprocess.run(hook, shell=True, cwd=root)
    for path, digest in plan["hashes"].items():
        if not os.path.isfile(path) or sha(read_bytes(path)) != digest:
            raise RenameError(
                "%s changed since the plan was computed; nothing was written. "
                "Re-run the preview." % os.path.relpath(path, root)
            )
    outputs = {}
    for path, (raw, spans) in plan["arb"].items():
        outputs[path] = (raw, apply_arb(raw, spans))
    for path, (raw, spans) in plan["dart"].items():
        outputs[path] = (raw, apply_dart(raw, spans, old, new))

    backup_dir = tempfile.mkdtemp(prefix="fstr-rename-")
    backups, written = {}, {}
    try:
        for path, (raw, _) in outputs.items():
            backups[path] = raw
            with open(os.path.join(backup_dir, sha(path.encode())), "wb") as f:
                f.write(raw)
        # ARB first, then Dart; each file's edits already run last offset to first.
        for path in list(plan["arb"]) + list(plan["dart"]):
            try:
                write_atomic(path, outputs[path][1])
                written[path] = sha(outputs[path][1])
            except OSError as e:
                restored, left = restore(root, backups, written, plan)
                raise RenameError(
                    "Writing %s failed (%s). Restored: %s. Left alone: %s."
                    % (os.path.relpath(path, root), e, ", ".join(restored) or "none",
                       ", ".join(left) or "none")
                )

        problem = None
        gen_ok = run_gen_l10n(root)
        if not gen_ok:
            problem = "'flutter gen-l10n' FAILED (check the message syntax, e.g. ICU plural/select)."
        else:
            errors = analyze_errors(root)
            if errors is None:
                problem = "'dart analyze' could not run."
            elif len(errors) > len(baseline or []):
                problem = "the analyzer reports %d new error(s):\n    %s" % (
                    len(errors) - len(baseline or []), "\n    ".join(errors[:10]))
        if problem:
            restored, left = restore(root, backups, written, plan)
            msg = "Rename failed: %s\n    Restored: %s." % (problem, ", ".join(restored) or "none")
            if left:
                msg += (
                    "\n    Left alone (edited by someone else since the rename wrote them, "
                    "still holding the new key or their own edits): %s" % ", ".join(left)
                )
            elif gen_ok:
                run_gen_l10n(root)  # the generated files follow the restored ARB files
            raise RenameError(msg)
    finally:
        shutil.rmtree(backup_dir, ignore_errors=True)

    print("FSTR ok renamed=%s->%s arb_files=%d dart_edits=%d" % (
        old, new, len(plan["arb"]), sum(len(s) for _, s in plan["dart"].values())))
    for line in manual_lines(plan):
        print(line)


def main(argv):
    apply = "--apply" in argv
    args = [a for a in argv if a != "--apply"]
    if len(args) != 3:
        print("usage: rename.py <projectRoot> <oldKey> <newKey> [--apply]", file=sys.stderr)
        return 64
    root, old, new = os.path.realpath(args[0]), args[1], args[2]
    try:
        problem = arbio.key_error(new)
        if problem:
            raise RenameError(problem)
        if old == new:
            raise RenameError("The old and the new key are the same.")
        if not old or not arbio.KEY_RE.fullmatch(old):
            raise RenameError("Key '%s' must be lowerCamelCase." % old)
        plan = build_plan(root, old, new)
        if apply:
            apply_plan(root, old, new, plan)
        else:
            print(render_preview(root, plan, old, new))
    except (RenameError, arbio.SettingsError) as e:
        print("\n[!] %s" % e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
