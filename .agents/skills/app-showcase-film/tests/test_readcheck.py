import readcheck


def log(text, frames):
    return "".join(f'Tab 0, console.log: READ {{"f":{f},"text":"{text}"}} (bundle.js:1)\n' for f in frames)


def test_required_has_a_floor_and_grows_with_length():
    assert readcheck.required("Hi") > 1.5
    assert readcheck.required("x" * 30) == 3.5
    assert readcheck.required("리" * 9) == 3.5


def test_short_hold_fails_and_long_hold_passes():
    seen = readcheck.parse(log("Short one", range(0, 60, 12)) + log("Long one", range(0, 300, 12)))
    bad = readcheck.failures(seen, 12, 60)
    assert len(bad) == 1 and "Short one" in bad[0]


def test_gaps_split_a_hold():
    frames = set(range(0, 60, 12)) | set(range(600, 660, 12))
    assert [round(s, 2) for _, s in readcheck.holds(frames, 12, 60)] == [1.0, 1.0]


def test_escaped_quotes_are_parsed():
    assert 'say "hi"' in readcheck.parse(log('say \\"hi\\"', [0]))


def test_layout_coverage_and_placeholders(capsys):
    log = 'LAYOUT {"frame":0,"issue":"sampled"}\nLAYOUT {"frame":0,"issue":"low contrast"}'
    assert readcheck.layout_errors(log, 12) == []
    assert "low contrast" in capsys.readouterr().out
    assert readcheck.layout_errors(log, 24)
    assert readcheck.layout_errors(log+'\nLAYOUT {"frame":0,"issue":"placeholder"}', 12)
