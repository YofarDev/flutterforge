"""Checks the skill's memory files.

    uv run python -I scripts/lint_memory.py [LESSONS.md TOOLS.md [LESSONS-archive.md]]

LESSONS.md: one `### title` block per open lesson with the fields platform,
phase, symptom, cause, fix, seen (one or more lines) and promoted. A lesson
seen twice or more must be promoted (into SKILL.md, a check, a template or a
guide); once promoted it moves to LESSONS-archive.md, so every lesson left in
LESSONS.md says `promoted: no` and every archived one names where it went.
TOOLS.md: a markdown table whose verdict column is keep / replace / avoid.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PLATFORMS = {"macos", "android", "ios-sim", "web", "any"}
PHASES = {"capture", "harness", "sync", "edit", "music", "mix", "render"}
FIELDS = ("platform", "phase", "symptom", "cause", "fix", "seen", "promoted")
VERDICTS = {"keep", "replace", "avoid"}


def _lessons(text: str, archive: bool = False) -> list[str]:
    errs: list[str] = []
    name = "LESSONS-archive.md" if archive else "LESSONS.md"
    blocks = re.split(r"^### ", text, flags=re.M)[1:]
    if not blocks and not archive:
        errs.append("LESSONS.md: no lessons (### blocks)")
    for b in blocks:
        title = b.splitlines()[0].strip()
        fields: dict[str, list[str]] = {}
        for line in b.splitlines()[1:]:
            m = re.match(r"^- (\w+):\s*(.*)$", line)
            if m:
                fields.setdefault(m.group(1), []).append(m.group(2).strip())
        for f in FIELDS:
            if not fields.get(f) or not any(fields[f]):
                errs.append(f"{title}: missing field {f}")
        plat = (fields.get("platform") or [""])[0]
        if plat and plat not in PLATFORMS:
            errs.append(f"{title}: platform {plat!r} not in {sorted(PLATFORMS)}")
        phase = (fields.get("phase") or [""])[0]
        if phase and phase not in PHASES:
            errs.append(f"{title}: phase {phase!r} not in {sorted(PHASES)}")
        promoted = (fields.get("promoted") or [""])[0]
        if len(fields.get("seen", [])) >= 2 and promoted == "no":
            errs.append(f"{title}: seen {len(fields['seen'])} times; promote it (SKILL.md, a check or a template)")
        if promoted and promoted != "no" and not archive:
            errs.append(f"{title}: promoted; move it to LESSONS-archive.md")
        if promoted == "no" and archive:
            errs.append(f"{name}: {title}: not promoted; it belongs in LESSONS.md")
    return errs


def _tools(text: str) -> list[str]:
    errs: list[str] = []
    rows = [r for r in text.splitlines() if r.startswith("|")]
    if len(rows) < 3:
        return ["TOOLS.md: no table rows"]
    head = [c.strip().lower() for c in rows[0].strip("|").split("|")]
    if "verdict" not in head:
        return ["TOOLS.md: no verdict column"]
    vi = head.index("verdict")
    for r in rows[2:]:
        cells = [c.strip() for c in r.strip("|").split("|")]
        if len(cells) != len(head):
            errs.append(f"TOOLS.md: row has {len(cells)} cells, header has {len(head)}: {r}")
            continue
        if cells[vi].lower() not in VERDICTS:
            errs.append(f"TOOLS.md: verdict {cells[vi]!r} not in {sorted(VERDICTS)}: {r}")
    return errs


def lint(lessons: Path, tools: Path, archive: Path | None = None) -> list[str]:
    errs = _lessons(Path(lessons).read_text()) + _tools(Path(tools).read_text())
    if archive is not None and Path(archive).is_file():
        errs += _lessons(Path(archive).read_text(), archive=True)
    return errs


if __name__ == "__main__":
    import argparse

    root = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("lessons", nargs="?", type=Path, default=root / "LESSONS.md")
    ap.add_argument("tools", nargs="?", type=Path, default=root / "TOOLS.md")
    ap.add_argument("archive", nargs="?", type=Path, default=root / "LESSONS-archive.md")
    ns = ap.parse_args()
    problems = lint(ns.lessons, ns.tools, ns.archive)
    for p in problems:
        print(p)
    print("ok" if not problems else f"{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)
