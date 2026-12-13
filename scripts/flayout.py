#!/usr/bin/env python3
"""Summarise a `flutter test --file-reporter json:` report of layout tests.

Usage: flayout.py REPORT.json [--log PATH]

Test names are `<subject> [<size> <lang> x<scale>[ rtl|rtl*]]` (testLayout in
test/support/layout_matrix.dart). Prints the counts and one block per failure;
exits 1 when anything failed, 0 otherwise. Standard library only.
"""

from __future__ import annotations

import json
import re
import sys

NAME_RE = re.compile(r"^(?P<subject>.*) \[(?P<profile>\d+x\d+ \S+ x[\d.]+(?: rtl\*?)?)\]$")
OVERFLOW_RE = re.compile(r"(\w+ overflowed by [0-9.]+ pixels[^\n]*?)\.?(?:\n|$)")
MAX_SHOWN = 20


def parse_report(path: str):
    """Returns (passed, failures, load_errors); failures are dicts."""
    names: dict[int, str] = {}
    suites: dict[int, str] = {}
    test_suite: dict[int, int] = {}
    errors: dict[int, list[str]] = {}
    prints: dict[int, list[str]] = {}
    results: dict[int, str] = {}
    hidden: set[int] = set()
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            kind = event.get("type")
            if kind == "suite":
                suites[event["suite"]["id"]] = event["suite"].get("path") or "?"
            elif kind == "testStart":
                test = event["test"]
                names[test["id"]] = test.get("name", "")
                test_suite[test["id"]] = test.get("suiteID", -1)
            elif kind == "print":
                prints.setdefault(event["testID"], []).append(str(event.get("message", "")))
            elif kind == "error":
                errors.setdefault(event["testID"], []).append(str(event.get("error", "")))
            elif kind == "testDone":
                results[event["testID"]] = event.get("result", "")
                if event.get("hidden") or event.get("skipped"):
                    hidden.add(event["testID"])

    passed = 0
    failures: list[dict] = []
    load_errors: list[dict] = []
    for test_id, name in names.items():
        if test_id not in results:
            continue
        if name.startswith("loading "):
            if errors.get(test_id):
                load_errors.append(
                    {"file": name[len("loading "):], "text": "\n".join(errors[test_id])}
                )
            continue
        if test_id in hidden:
            continue
        if results[test_id] == "success" and not errors.get(test_id):
            passed += 1
            continue
        match = NAME_RE.match(name)
        failures.append(
            {
                "subject": match.group("subject") if match else name,
                "profile": describe_profile(match.group("profile")) if match else "",
                "text": failure_text(prints.get(test_id, []), errors.get(test_id, [])),
            }
        )
    return passed, failures, load_errors


def relative(path: str) -> str:
    marker = "/test/"
    return path[path.index(marker) + 1 :] if marker in path else path


def failure_text(printed: list[str], errors: list[str]) -> str:
    """Flutter prints the exception report (overflow...) before the generic
    'Test failed. See exception logs above.' error: keep the report first."""
    reports = [m for m in printed if "EXCEPTION CAUGHT" in m]
    return "\n".join(reports + errors) or "failed"


def describe_profile(profile: str) -> str:
    parts = profile.split(" ")
    # `390x844 en x1.0 rtl*` -> `390x844 / en / x1.0 / rtl*`
    return " / ".join(parts)


def short_error(text: str) -> str:
    match = OVERFLOW_RE.search(text)
    if match:
        return match.group(1)
    raw = text.splitlines()
    for index, line in enumerate(raw):
        if "EXCEPTION CAUGHT" in line:
            # `The following ... was thrown ...:` then the message, which
            # Flutter wraps at 100 columns, up to the next blank line.
            message: list[str] = []
            for follow in raw[index + 2 :]:
                if not follow.strip():
                    break
                message.append(follow.strip())
            if message:
                return " ".join(message)
    lines = [line.strip() for line in raw if line.strip()]
    return lines[0] if lines else "failed"


def compile_summary(text: str) -> str:
    text = re.sub(r"Compilation failed for testPath=\S+?: ", "", text)
    for line in text.splitlines():
        if "Error:" in line or "error:" in line:
            return line.strip()
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return "failed to load"


def main(argv: list[str]) -> int:
    log = ""
    args = argv[1:]
    if "--log" in args:
        index = args.index("--log")
        log = args[index + 1] if index + 1 < len(args) else ""
        del args[index : index + 2]
    if len(args) != 1:
        print("Usage: flayout.py REPORT.json [--log PATH]", file=sys.stderr)
        return 2
    try:
        passed, failures, load_errors = parse_report(args[0])
    except OSError as error:
        print(f"Layout checks: no report ({error})", file=sys.stderr)
        return 1

    if load_errors:
        print("Layout checks: a test file did not compile")
        seen: set[str] = set()
        for item in load_errors:
            message = compile_summary(item["text"])
            if message in seen:
                continue
            seen.add(message)
            print(f"\nFAIL {relative(item['file'])}\n  {message}")
        print("\nNext: fix the compile error, then ./scripts/flayout.sh")
        if log:
            print(f"Log: {log}")
        return 1

    if not failures:
        print(f"Layout checks: {passed} passed")
        if log:
            print(f"Log: {log}")
        return 0

    print(f"Layout checks: {passed} passed, {len(failures)} failed")
    for item in failures[:MAX_SHOWN]:
        print(f"\nFAIL {item['subject']}")
        if item["profile"]:
            print(f"  {item['profile']}")
        print(f"  {short_error(item['text'])}")
    if len(failures) > MAX_SHOWN:
        print(f"\n... and {len(failures) - MAX_SHOWN} more")
    if log:
        print(f"\nLog: {log}")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
