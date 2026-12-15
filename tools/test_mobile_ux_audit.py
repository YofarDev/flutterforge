"""Unit tests for the mobile-ux-audit skill scripts (no device needed)."""

import importlib.util
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(
        name, ROOT / ".agents/skills/mobile-ux-audit/scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


contrast, a11y = load("contrast"), load("a11y_report")

WHITE, BLACK, TEXT = (255, 255, 255), (0, 0, 0), (0x5F, 0x63, 0x68)


# -- contrast.py -----------------------------------------------------------------

def test_contrast_matches_the_wcag_reference_values():
    assert round(contrast.contrast(BLACK, WHITE), 2) == 21.0
    assert round(contrast.contrast((0x76, 0x76, 0x76), WHITE), 2) == 4.54  # the lightest grey that passes AA
    assert round(contrast.contrast((0x80, 0x80, 0x80), WHITE), 2) == 3.95
    assert contrast.contrast(WHITE, BLACK) == contrast.contrast(BLACK, WHITE)


def test_dominant_colour_and_share():
    image = Image.new("RGB", (10, 10), WHITE)
    ImageDraw.Draw(image).rectangle([0, 0, 3, 3], fill=TEXT)  # 16 of the 100 px
    colours = contrast.histogram(image, (0, 0, 10, 10))
    assert colours == {WHITE: 84, TEXT: 16}
    assert contrast.dominant(colours) == (WHITE, 0.84)


def test_most_contrasting_ignores_a_stray_pixel():
    # One black pixel (21:1) must not hide the text colour (6:1) that 19 px carry: the top 2% is the cut-off.
    assert contrast.most_contrasting({WHITE: 980, TEXT: 19, BLACK: 1}, WHITE) == TEXT
    assert contrast.most_contrasting({WHITE: 1000}, WHITE) == WHITE


def test_parse_area_accepts_both_notations_and_rejects_the_impossible():
    image = Image.new("RGB", (800, 420), WHITE)
    assert contrast.parse_area("10,20,100,50", image) == (10, 20, 100, 50)
    assert contrast.parse_area("[10,20][110,70]", image) == (10, 20, 100, 50)
    for bad in ("0,0,900,10", "5,5,0,10", "abc"):
        with pytest.raises(SystemExit):
            contrast.parse_area(bad, image)


def run_contrast(monkeypatch, capsys, *argv):
    monkeypatch.setattr("sys.argv", ["contrast.py", *argv])
    contrast.main()
    return capsys.readouterr().out


def test_contrast_main_reports_ratio_and_thresholds(tmp_path, monkeypatch, capsys):
    shot = tmp_path / "shot.png"
    image = Image.new("RGB", (300, 100), WHITE)
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, 99, 99], fill=(0x76, 0x76, 0x76))
    draw.rectangle([100, 0, 199, 99], fill=(0x80, 0x80, 0x80))
    image.save(shot)
    out = run_contrast(monkeypatch, capsys, str(shot), "ok=[0,0][100,100]", "low=100,0,100,100", "--bg", "200,0,100,100")
    ok_line, low_line = (line for line in out.splitlines() if line.startswith(("ok", "low")))
    assert "#767676" in ok_line and "4.54:1" in ok_line and "AA text pass" in ok_line
    assert "#808080" in low_line and "3.95:1" in low_line and "AA text FAIL" in low_line
    assert "AA large text & UI pass" in low_line


def test_contrast_says_so_instead_of_reporting_a_wrong_pair(tmp_path, monkeypatch, capsys):
    shot = tmp_path / "shot.png"
    image = Image.new("RGB", (200, 20), WHITE)
    draw = ImageDraw.Draw(image)
    for x in range(100, 200):
        level = round(255 - (x - 100) * 1.2)  # white down to near-black
        draw.line([(x, 0), (x, 19)], fill=(level,) * 3)
    image.save(shot)
    out = run_contrast(monkeypatch, capsys, str(shot), "flat=0,0,100,20", "gradient=100,0,100,20")
    assert "note: one colour only in this patch" in out
    assert "warning: no single background colour" in out


# -- a11y_report.py --------------------------------------------------------------

def node(bounds, text="", desc="", *, clickable=False, scrollable=False, children=(), enabled=True,
         checkable=False, checked=False):
    yes = {True: "true", False: "false"}
    attrs = (
        f'text="{text}" resource-id="" class="android.view.View" package="com.example.probe" content-desc="{desc}" '
        f'checkable="{yes[checkable]}" checked="{yes[checked]}" clickable="{yes[clickable]}" enabled="{yes[enabled]}" '
        f'focusable="false" focused="false" scrollable="{yes[scrollable]}" long-clickable="false" '
        f'password="false" selected="false" bounds="{bounds}"'
    )
    if not children:
        return f"<node {attrs} />"
    return f"<node {attrs}>" + "".join(children) + "</node>"


def dump(*nodes):
    """A uiautomator dump as `uiautomator dump /dev/tty` prints it, trailing message included."""
    return (
        "<?xml version='1.0' encoding='UTF-8' standalone='yes' ?><hierarchy rotation=\"0\">"
        + node("[0,0][720,1600]", children=nodes)
        + "</hierarchy>UI hierchary dumped to: /dev/tty\n"
    )


def rows_for(*nodes, dpi=320):
    text = dump(*nodes)
    root = ET.fromstring(text[: text.index("</hierarchy>") + len("</hierarchy>")])
    return a11y.report(root, dpi, 48, False)


def test_a11y_sizes_in_dp_and_the_flags_on_tappable_nodes():
    rows = rows_for(
        node("[48,160][144,256]", text="Search", clickable=True),  # 96x96 px = 48x48 dp: fine
        node("[640,168][720,256]", clickable=True),  # 40x44 dp, and no label anywhere below it
        node("[32,320][688,448]", clickable=True, children=[node("[48,336][300,376]", text="Item one")]),
    )
    assert "48x48dp" in rows[0].line and rows[0].flags == []
    assert "40x44dp" in rows[1].line and rows[1].flags == ["SMALL", "UNLABELED"]
    assert rows[2].flags == [] and '>\"Item one\"' in rows[2].line  # the labelled child speaks for the card
    assert rows[3].flags == [] and rows[3].tappable is False


def test_a11y_leaves_out_scroll_containers_and_what_scrolling_clipped():
    scroll = node("[0,0][720,1516]", scrollable=True, children=[
        node("[0,1480][720,1516]", text="cut", clickable=True),  # full width, clipped at the bottom edge
        node("[0,700][720,764]", text="mid", clickable=True),  # full width, 36 dp tall: small
        node("[16,0][80,64]", text="top", clickable=True),  # narrow, flush with the top: small
        node("[0,0][0,0]", text="gone", clickable=True),  # not laid out yet
    ])
    rows = rows_for(scroll)
    assert [row.flags for row in rows] == [[], ["SMALL"], ["SMALL"]]


def test_a11y_label_and_state_columns():
    rows = rows_for(
        node("[0,0][10,10]", text="13°C", desc="Mostly cloudy"),
        node("[0,0][10,10]", desc="Close", clickable=True),
        node("[0,0][10,10]", text="Send", clickable=True, enabled=False),
        node("[0,0][10,10]", desc="Agree", clickable=True, checkable=True, checked=True),
    )
    assert rows[0].line.endswith('"13°C" [Mostly cloudy]')
    assert rows[1].line.endswith("[Close]") and "UNLABELED" not in rows[1].flags
    assert rows[2].line.endswith('"Send"') and " CD " in f" {rows[2].line} "
    assert rows[3].line.endswith("[Agree]") and " CKx " in f" {rows[3].line} "
    assert rows[3].flags == ["SMALL"]  # 10x10 px is 5x5 dp: labelled, but far too small


def test_a11y_profile_prefers_an_override_over_the_physical_value():
    assert a11y.parse_profile("Physical density: 280\n", "Physical size: 720x1600\n") == (280, (720, 1600))
    assert a11y.parse_profile("Physical density: 280\nOverride density: 400\n",
                              "Physical size: 720x1600\nOverride size: 720x1280\n") == (400, (720, 1280))
    assert a11y.parse_profile("", "") == (None, (None, None))


def test_a11y_main_reads_a_saved_dump_and_explains_a_failed_one(tmp_path, monkeypatch, capsys):
    good, idle, broken = (tmp_path / name for name in ("good.xml", "idle.txt", "broken.xml"))
    good.write_text(dump(node("[0,0][96,96]", text="Hi", clickable=True)), encoding="utf-8")
    idle.write_text("ERROR: could not get idle state.\n", encoding="utf-8")
    broken.write_text("<hierarchy><node bounds='[0,0][1,1]'></hierarchy>", encoding="utf-8")
    monkeypatch.setattr("sys.argv", ["a11y_report.py", str(good), "--dpi", "320"])
    a11y.main()
    assert "48x48dp" in capsys.readouterr().out
    for path, message in ((idle, "no accessibility tree"), (broken, "not well-formed")):
        monkeypatch.setattr("sys.argv", ["a11y_report.py", str(path)])
        with pytest.raises(SystemExit, match=message):
            a11y.main()
