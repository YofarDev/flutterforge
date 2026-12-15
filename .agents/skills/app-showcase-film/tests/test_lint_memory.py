from pathlib import Path

import lint_memory

ROOT = Path(__file__).resolve().parents[1]

GOOD = """# Lessons

### Display slept
- platform: macos
- phase: capture
- symptom: capture device vanished
- cause: display idle sleep
- fix: caffeinate -d -u
- seen: app film, 2026-11-07
- promoted: no
"""

TOOLS = """# Tools

| step | tool | version | verdict | why | alternatives |
|---|---|---|---|---|---|
| capture | ffmpeg | 8 | keep | works | none |
"""


def files(tmp_path, lessons, tools=TOOLS):
    a, b = tmp_path / "L.md", tmp_path / "T.md"
    a.write_text(lessons)
    b.write_text(tools)
    return a, b


def test_lint_ok_on_seed():
    assert lint_memory.lint(ROOT / "LESSONS.md", ROOT / "TOOLS.md", ROOT / "LESSONS-archive.md") == []


def test_lint_ok_minimal(tmp_path):
    assert lint_memory.lint(*files(tmp_path, GOOD)) == []


def test_lint_flags_bad_platform(tmp_path):
    errs = lint_memory.lint(*files(tmp_path, GOOD.replace("platform: macos", "platform: amiga")))
    assert any("platform" in e for e in errs)


def test_lint_flags_missing_field(tmp_path):
    errs = lint_memory.lint(*files(tmp_path, GOOD.replace("- cause: display idle sleep\n", "")))
    assert any("cause" in e for e in errs)


def test_lint_flags_unpromoted_repeat(tmp_path):
    twice = GOOD.replace("- seen: app film, 2026-11-07\n", "- seen: app film, 2026-11-07\n- seen: other film, 2026-12-01\n")
    errs = lint_memory.lint(*files(tmp_path, twice))
    assert any("promote" in e for e in errs)


def test_lint_flags_bad_verdict(tmp_path):
    errs = lint_memory.lint(*files(tmp_path, GOOD, TOOLS.replace("| keep |", "| maybe |")))
    assert any("verdict" in e for e in errs)


def test_lint_flags_promoted_lesson_left_open(tmp_path):
    errs = lint_memory.lint(*files(tmp_path, GOOD.replace("promoted: no", "promoted: qa/check_take.py")))
    assert any("move it to LESSONS-archive.md" in e for e in errs)


def test_lint_archive_rules(tmp_path):
    a, b = files(tmp_path, GOOD)
    arch = tmp_path / "A.md"
    arch.write_text(GOOD.replace("promoted: no", "promoted: capture/macos.py"))
    assert lint_memory.lint(a, b, arch) == []
    arch.write_text(GOOD)
    assert any("belongs in LESSONS.md" in e for e in lint_memory.lint(a, b, arch))
