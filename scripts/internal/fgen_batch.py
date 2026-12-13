"""fgen's batch machinery: the features file, and staged wiring + controlled
publication (used by fgen.sh; one pipeline for one feature or several).

  fgen_batch.py parse FILE
      Reads a features file (needs PyYAML: run with
      `uv run --no-project --with 'pyyaml>=6'`):

          features:
            - name: onboarding
              screen_only: true
            - name: authentication
              service: true
              dto: true

      Allowed keys: name, screen_only, service, dto. Prints one line per
      feature, "<screen_only> <service> <dto> <name>" (flags 0 or 1). An unknown
      key, a non-boolean flag, `screen_only` together with `service` or `dto`,
      or an empty list is an error: every error is listed on stderr, exit 64.

  fgen_batch.py publish --app APP --stage STAGE --project NAME --log LOG
                        --feature SNAKE,PASCAL,CAMEL,SCREEN_ONLY ...
      The features are already rendered in STAGE/f<N>/{lib,test}/features/
      <snake> (N = 0, 1, ... in --feature order). Then:
        1. every wiring file the features need is copied to STAGE/wiring and
           its content hash recorded; ALL wiring is applied to those copies
           (fwire.apply_feature with a target directory). A wiring failure
           stops here: nothing is published.
        2. the hashes are compared again. A wiring file that changed during
           the run (a concurrent edit) stops the run: nothing is published and
           the file is named.
        3. each feature's directories are moved into place, then each wiring
           file is replaced (os.replace, one at a time). On an I/O error the
           report states, per feature, exactly what is in place. Nothing is
           rolled back: a rollback could itself fail halfway. If a feature
           directory cannot be published, no wiring file is replaced (it would
           reference features that are not there).
      Success: one line per feature on stdout, and STAGE/result.txt with
      `files=N` and one `wired: <path>` line per wiring file replaced.
      Failure: a bounded block on stderr (FGEN failed step=publish ..., Next:,
      Log:), exit 1.

Test seam, inert unless set: FGEN_BATCH_HOOK is an executable run with
(phase, argument) at these points, with FGEN_BATCH_APP and
FGEN_BATCH_STAGE_WIRING in its environment; a non-zero exit fails the run:
  before-wire <snake>        before that feature's wiring is staged
  after-stage                after staging, before the hash comparison
  before-move <snake>        right before that feature's directories are moved
  before-replace <rel path>  right before that wiring file is replaced
(precedent: FSTR_RENAME_HOOK_BEFORE_WRITE in internal/rename.py).
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ALLOWED_KEYS = ("name", "screen_only", "service", "dto")


# --- parse -----------------------------------------------------------------


def parse(path: str) -> int:
    import yaml

    errors: list[str] = []
    try:
        with open(path, encoding="utf-8") as handle:
            data = yaml.safe_load(handle)
    except OSError as error:
        print(f"Error: cannot read the features file: {error}", file=sys.stderr)
        return 64
    except yaml.YAMLError as error:
        print(f"Error: {path} is not valid YAML: {error}", file=sys.stderr)
        return 64
    if not isinstance(data, dict):
        print(f"Error: {path}: the root must be a mapping with a 'features' list.", file=sys.stderr)
        return 64
    for key in data:
        if key != "features":
            errors.append(f"unknown top-level key {key!r} (only 'features' is allowed)")
    entries = data.get("features")
    if not isinstance(entries, list) or not entries:
        errors.append("'features' must be a non-empty list")
        entries = []
    rows: list[str] = []
    for index, entry in enumerate(entries, start=1):
        label = f"features[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{label}: must be a mapping with at least 'name'")
            continue
        for key in entry:
            if key not in ALLOWED_KEYS:
                errors.append(f"{label}: unknown key {key!r} (allowed: {', '.join(ALLOWED_KEYS)})")
        name = entry.get("name")
        if not isinstance(name, str):
            errors.append(f"{label}: 'name' is required and must be a string")
            name = ""
        elif any(ord(ch) < 32 for ch in name) or name != name.strip():
            errors.append(f"{label}: 'name' has a control character or a leading/trailing space: {name!r}")
            name = ""
        flags: dict[str, bool] = {}
        for key in ("screen_only", "service", "dto"):
            value = entry.get(key, False)
            if not isinstance(value, bool):
                errors.append(f"{label}: '{key}' must be true or false, not {value!r}")
                value = False
            flags[key] = value
        if flags["screen_only"] and (flags["service"] or flags["dto"]):
            errors.append(
                f"{label} ({name}): screen_only cannot be combined with service or dto: "
                "a screen-only page has no repository, data source or cubit"
            )
        rows.append(" ".join([*("1" if flags[k] else "0" for k in ("screen_only", "service", "dto")), name]))
    if errors:
        print(f"Error: {path} is not a valid features file:", file=sys.stderr)
        for line in errors:
            print(f"  {line}", file=sys.stderr)
        return 64
    print("\n".join(rows))
    return 0


# --- publish ---------------------------------------------------------------


class Report:
    """Lines shown to the user, and the failure block around them."""

    def __init__(self, log: Path) -> None:
        self.log = log

    def fail(self, lines: list[str], nxt: str) -> int:
        block = ["FGEN failed step=publish", *lines, f"Next: {nxt}", f"Log: {self.log}"]
        text = "\n".join(block) + "\n"
        sys.stderr.write(text)
        try:
            with self.log.open("a", encoding="utf-8") as handle:
                handle.write(text)
        except OSError:
            pass
        return 1


def digest(path: Path) -> str:
    if not path.exists():
        return "missing"
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_hook(phase: str, argument: str, app: Path, wiring: Path) -> None:
    hook = os.environ.get("FGEN_BATCH_HOOK")
    if not hook:
        return
    env = dict(os.environ, FGEN_BATCH_APP=str(app), FGEN_BATCH_STAGE_WIRING=str(wiring))
    subprocess.run([hook, phase, argument], env=env, check=True)


def count_files(root: Path) -> int:
    return sum(1 for p in root.rglob("*") if p.is_file())


def publish(argv: list[str]) -> int:
    import fwire

    options: dict[str, str] = {}
    features: list[tuple[str, str, str, bool]] = []
    index = 0
    while index < len(argv):
        flag = argv[index]
        if flag == "--feature":
            snake, pascal, camel, screen = argv[index + 1].split(",")
            features.append((snake, pascal, camel, screen == "1"))
        elif flag in {"--app", "--stage", "--project", "--log"}:
            options[flag] = argv[index + 1]
        else:
            print(__doc__, file=sys.stderr)
            return 64
        index += 2
    if len(options) != 4 or not features:
        print(__doc__, file=sys.stderr)
        return 64
    app = Path(options["--app"])
    stage = Path(options["--stage"])
    project = options["--project"]
    report = Report(Path(options["--log"]))
    wiring = stage / "wiring"
    wiring.mkdir(parents=True, exist_ok=True)

    # 1. Stage: copy each needed wiring file once (recording its hash), then
    #    apply every feature's wiring to the copies.
    recorded: dict[str, str] = {}
    for snake, pascal, camel, screen_only in features:
        for step in fwire.plan(snake, pascal, camel, project, screen_only):
            relative = step["path"]
            if relative in recorded:
                continue
            source = app / relative
            if source.exists():
                data = source.read_bytes()
                recorded[relative] = hashlib.sha256(data).hexdigest()
                (wiring / relative).parent.mkdir(parents=True, exist_ok=True)
                (wiring / relative).write_bytes(data)
            else:
                recorded[relative] = "missing"
    feature_files: dict[str, list[str]] = {}
    for snake, pascal, camel, screen_only in features:
        try:
            run_hook("before-wire", snake, app, wiring)
        except (OSError, subprocess.CalledProcessError) as error:
            return report.fail([f"hook failed before wiring {snake}: {error}", "Nothing was published."],
                               "re-run the same command")
        if fwire.route_constant_exists(wiring / "lib/core/router/route_constants.dart", camel):
            return report.fail(
                [f"Route constant 'Routes.{camel}' already exists ({snake}).", "Nothing was published."],
                "choose another feature name",
            )
        wired, _notes, manual = fwire.apply_feature(app, snake, pascal, camel, project, screen_only, wiring)
        if manual:
            return report.fail(
                [f"Wiring {snake} failed (markers missing):", *manual, "Nothing was published."],
                "restore the // fgen: markers, then re-run the same command",
            )
        feature_files[snake] = list(dict.fromkeys(wired))

    try:
        run_hook("after-stage", "-", app, wiring)
    except (OSError, subprocess.CalledProcessError) as error:
        return report.fail([f"hook failed after staging: {error}", "Nothing was published."],
                           "re-run the same command")

    # 2. A wiring file that changed since it was read: publish nothing.
    changed = [relative for relative, before in recorded.items() if digest(app / relative) != before]
    if changed:
        return report.fail(
            [*(f"{relative} changed during the run (edited by someone else)." for relative in changed),
             "Nothing was published; the app is unchanged."],
            "re-run the same command",
        )

    # 3. Publish: feature directories first, then the wiring files. A target
    #    that appeared since validation publishes nothing.
    for snake, *_rest in features:
        for kind in ("lib", "test"):
            target = app / kind / "features" / snake
            if os.path.lexists(target):
                return report.fail(
                    [f"{kind}/features/{snake} appeared during the run.", "Nothing was published."],
                    "remove it or choose another name, then re-run the same command",
                )
    state: dict[str, str] = {snake: "not published" for snake, *_ in features}
    detail: dict[str, str] = {}
    total_files = 0
    problem: str | None = None
    for position, (snake, *_rest) in enumerate(features):
        stage_lib = stage / f"f{position}" / "lib" / "features" / snake
        stage_test = stage / f"f{position}" / "test" / "features" / snake
        lib_target = app / "lib" / "features" / snake
        test_target = app / "test" / "features" / snake
        count = count_files(stage_lib) + count_files(stage_test)
        done: list[str] = []
        try:
            run_hook("before-move", snake, app, wiring)
            for source, target in ((stage_lib, lib_target), (stage_test, test_target)):
                if os.path.lexists(target):
                    raise FileExistsError(f"{target} appeared during the run")
                target.parent.mkdir(parents=True, exist_ok=True)
                os.rename(source, target)
                done.append(str(target.relative_to(app)))
        except (OSError, subprocess.CalledProcessError) as error:
            if done:
                state[snake] = "partly published"
                detail[snake] = f"{done[0]} in place; the rest failed: {error}"
            else:
                state[snake] = "failed"
                detail[snake] = str(error)
            problem = f"{snake}: {error}"
            break
        state[snake] = "published"
        total_files += count

    replaced: list[str] = []
    replace_error: tuple[str, str] | None = None
    if problem is None:
        # Fixed order (DI, router, route constants, DI test): the same files
        # are replaced first whatever the features are.
        canonical = list(dict.fromkeys(step["path"] for step in fwire.plan("x", "X", "x", project)))
        needed = {relative for snake, *_rest in features for relative in feature_files[snake]}
        order = [relative for relative in canonical if relative in needed]
        for relative in order:
            try:
                run_hook("before-replace", relative, app, wiring)
                os.replace(wiring / relative, app / relative)
            except (OSError, subprocess.CalledProcessError) as error:
                replace_error = (relative, str(error))
                break
            replaced.append(relative)

    lines: list[str] = []
    failing: list[str] = []
    width = max(len(snake) for snake, *_ in features)
    for snake, *_rest in features:
        name = snake.ljust(width)
        if state[snake] == "not published":
            lines.append(f"○ {name}  not published")
            failing.append(snake)
            continue
        if state[snake] == "failed":
            lines.append(f"✗ {name}  not published ({detail[snake]})")
            failing.append(snake)
            continue
        if state[snake] == "partly published":
            lines.append(f"✗ {name}  partly published, NOT wired ({detail[snake]})")
            failing.append(snake)
            continue
        missing = [r for r in feature_files[snake] if r not in replaced]
        if not missing:
            lines.append(f"✓ {name}  published, wired")
            continue
        failing.append(snake)
        if replace_error is None:
            lines.append(f"✗ {name}  published, NOT wired (a feature directory failed to publish: "
                         "no wiring file was replaced)")
            continue
        reasons = [
            f"{r}: replace failed: {replace_error[1]}" if r == replace_error[0] else f"{r}: not replaced"
            for r in missing
        ]
        kind = "only partly wired" if len(missing) < len(feature_files[snake]) else "NOT wired"
        lines.append(f"✗ {name}  published, {kind} ({'; '.join(reasons)})")
    if failing:
        nxt = (f"./scripts/fgen.sh {failing[0]} --check  (prints the lines to add)"
               if len(failing) == 1 else "./scripts/fgen.sh --check  (prints the lines to add)")
        return report.fail(lines, nxt)

    (stage / "result.txt").write_text(
        f"files={total_files}\n" + "".join(f"wired: {relative}\n" for relative in replaced),
        encoding="utf-8",
    )
    print("\n".join(lines))
    return 0


def main(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "parse" and len(argv) == 2:
        return parse(argv[1])
    if argv and argv[0] == "publish":
        return publish(argv[1:])
    print(__doc__, file=sys.stderr)
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
