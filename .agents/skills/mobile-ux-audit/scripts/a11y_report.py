#!/usr/bin/env python3
"""Turn an Android accessibility dump (uiautomator) into a short, dp-aware table.

The dump is the source for facts a screenshot cannot give reliably: the real
touch target (padding included), whether an icon-only control carries a
label, and the order a screen reader walks the elements. Look and feel still
come from the screenshot.

Usage:
  a11y_report.py [--serial S] [--dpi N] [--min-dp 48] [--all] [dump.xml | -]

Without a file the dump is taken from the device through adb. Without --dpi
the density is read from the device as well (an override counts, else the
physical density); with neither, sizes stay in pixels.

Rows follow traversal order, indented under the nearest listed ancestor. Only
nodes with their own text or description, or something to tap, are listed;
--all lists every node. A label starting with > belongs to a descendant.
Tappable means clickable, long-clickable, or focusable without children (an
input); a focusable node with children is a scroll container and is skipped.
State: C clickable, L long-clickable, F focusable, K checkable (Kx checked),
S selected, P password, D disabled. Flags:
  UNLABELED  tappable, but neither it nor a descendant has text or a
             description, so a screen reader has nothing to announce.
  SMALL      tappable and narrower or shorter than --min-dp, unless it is a
             full-width row cut by the edge of a scroll area. A lead, not a
             verdict: Compose and some widgets enlarge the touch area beyond
             their bounds, so confirm on the device before reporting it.
"""
import argparse
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from collections import namedtuple

LABEL_MAX = 48
BOUNDS = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
STATE = (
    ("clickable", "C"),
    ("long-clickable", "L"),
    ("focusable", "F"),
    ("checkable", "K"),
    ("selected", "S"),
    ("password", "P"),
)
Row = namedtuple("Row", "line idx tappable flags")


def adb(*args, serial=None, timeout=60):
    """The stdout of one adb command, or None when it fails."""
    cmd = ["adb"] + (["-s", serial] if serial else []) + list(args)
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def take_dump(serial):
    """Dump the screen in front. Flutter and React Native build their
    accessibility tree on the first request, so a nearly empty dump is
    retaken once."""
    out = adb("exec-out", "uiautomator", "dump", "/dev/tty", serial=serial)
    if out is not None and out.count("<node ") < 3:
        time.sleep(1.5)
        again = adb("exec-out", "uiautomator", "dump", "/dev/tty", serial=serial)
        if again is not None and again.count("<node ") > out.count("<node "):
            out = again
    return out


def first_int(text, *patterns):
    for pattern in patterns:
        found = re.search(pattern, text)
        if found:
            return int(found.group(1))
    return None


def parse_profile(density, size):
    """Density and screen size in pixels, from what `wm density` and `wm size` print."""
    dpi = first_int(density, r"Override density:\s*(\d+)", r"Physical density:\s*(\d+)")
    width = first_int(size, r"Override size:\s*(\d+)x", r"Physical size:\s*(\d+)x")
    height = first_int(size, r"Override size:\s*\d+x(\d+)", r"Physical size:\s*\d+x(\d+)")
    return dpi, (width, height)


def read_profile(serial):
    """Density and screen size in pixels, as the device reports them."""
    density = adb("shell", "wm", "density", serial=serial, timeout=30) or ""
    size = adb("shell", "wm", "size", serial=serial, timeout=30) or ""
    return parse_profile(density, size)


def label_of(node):
    text, desc = node.get("text", ""), node.get("content-desc", "")
    if text and desc and desc != text:
        return f'"{text}" [{desc}]'
    return f'"{text}"' if text else f"[{desc}]" if desc else ""


def descendant_label(node):
    """The first labelled descendant's label, prefixed with >."""
    for descendant in node.iter():
        found = label_of(descendant)
        if descendant is not node and found:
            return ">" + found
    return ""


def clip(text, limit=LABEL_MAX):
    return text if len(text) <= limit else text[: limit - 1] + "…"


def state_of(node):
    marks = "".join(mark for key, mark in STATE if node.get(key) == "true")
    if "K" in marks and node.get("checked") == "true":
        marks = marks.replace("K", "Kx")
    return marks + ("D" if node.get("enabled") == "false" else "")


def report(root, dpi, min_dp, show_all):
    """The table rows, in traversal order, indented under the nearest listed ancestor."""
    rows = []

    def visit(node, level, scroll):
        box = BOUNDS.fullmatch(node.get("bounds", ""))
        x1, y1, x2, y2 = map(int, box.groups()) if box else (0, 0, 0, 0)
        width, height = x2 - x1, y2 - y1
        tappable = (
            node.get("clickable") == "true"
            or node.get("long-clickable") == "true"
            or (node.get("focusable") == "true" and len(node) == 0)
        )
        own = label_of(node)
        checkable = node.get("checkable") == "true"
        # A node without area is off screen, not laid out yet.
        if width > 0 and height > 0 and (show_all or tappable or checkable or own):
            flags = []
            size = f"{width}x{height}px"
            if dpi:
                size += f" {round(width * 160 / dpi)}x{round(height * 160 / dpi)}dp"
                # Android clips a row it is scrolling off the screen to the part still visible:
                # a row that spans the scroll area's width can only be cut at its top or bottom.
                cut = False
                if scroll is not None:
                    spans_width = width >= 0.8 * (scroll[2] - scroll[0])
                    spans_height = height >= 0.8 * (scroll[3] - scroll[1])
                    cut = (spans_width and (y1 <= scroll[1] or y2 >= scroll[3])) or (
                        spans_height and (x1 <= scroll[0] or x2 >= scroll[2])
                    )
                if tappable and not cut and (width * 160 / dpi < min_dp or height * 160 / dpi < min_dp):
                    flags.append("SMALL")
            if tappable and not (own or descendant_label(node)):
                flags.append("UNLABELED")
            label = clip(own or descendant_label(node))
            idx = len(rows) + 1
            rows.append(
                Row(
                    f"{idx:>3}  {'  ' * min(level, 10)}[{x1},{y1}][{x2},{y2}]".ljust(44)
                    + f" {size:<25}"
                    + f" {node.get('class', '').rsplit('.', 1)[-1]:<20}"
                    + f" {state_of(node) or '-':<7}"
                    + f" {','.join(flags):<15}"
                    + (f" {label}" if label else ""),
                    idx,
                    tappable,
                    flags,
                )
            )
            level += 1
        child_scroll = (x1, y1, x2, y2) if node.get("scrollable") == "true" else scroll
        for child in node:
            visit(child, level, child_scroll)

    visit(root, 0, None)
    return rows


def main():
    parser = argparse.ArgumentParser(
        description="Summarize an Android accessibility dump (uiautomator).",
        epilog="Without a file the dump is taken from the device through adb.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("dump", nargs="?", help="a saved dump; omit to take one from the device, - for stdin")
    parser.add_argument("--serial", help="adb serial when several devices are attached")
    parser.add_argument("--dpi", type=int, help="density; default: read from the device")
    parser.add_argument("--min-dp", type=int, default=48, help="minimum touch target (default 48)")
    parser.add_argument("--all", action="store_true", help="list every node, containers included")
    args = parser.parse_args()

    if args.dump not in (None, "-"):
        with open(args.dump, encoding="utf-8") as handle:
            text = handle.read()
    elif args.dump == "-":
        text = sys.stdin.read()
    else:
        text = take_dump(args.serial)
        if text is None:
            sys.exit("error: adb failed to dump; is the device or emulator connected and authorized?")
    start = text.find("<?xml")
    if start < 0:
        start = text.find("<hierarchy")
    end = text.find("</hierarchy>")
    if start < 0 or end < 0:
        first = text.strip().splitlines()[0] if text.strip() else "empty answer"
        sys.exit(
            f"error: no accessibility tree in the dump ({first}).\n"
            "uiautomator gives up when the screen never goes idle (a looping animation): "
            "judge that screen from the screenshot alone and say so in the report."
        )
    try:
        root = ET.fromstring(text[start : end + len("</hierarchy>")])
    except ET.ParseError as error:
        sys.exit(f"error: the dump is not well-formed XML: {error}")

    width = height = None
    if args.dpi:
        dpi = args.dpi
    elif args.dump is None:  # a live dump: ask the device
        dpi, (width, height) = read_profile(args.serial)
    else:
        dpi = None

    print("# idx  bounds (px)                     size                    class                state   flags           label")
    if dpi:
        screen = f", {width}x{height}px" if width and height else ""
        print(f"# density {dpi}dpi ({dpi / 160:g} px per dp){screen}")
    else:
        print("# no density known: sizes in pixels only (pass --dpi, or dump from the device)")

    rows = report(root, dpi, args.min_dp, args.all)
    for row in rows:
        print(row.line)

    tappable = [row for row in rows if row.tappable]
    summary = f"-- tappable nodes: {len(tappable)} (of {len(rows)} listed)"
    for flag in ("UNLABELED", "SMALL"):
        hits = [str(row.idx) for row in tappable if flag in row.flags]
        summary += f"; {flag.lower()}: {len(hits)}"
        if hits:
            summary += f" (row {', '.join(hits)})"
    print(summary)
    print("-- order is the tree's traversal order: a guide to, not a guarantee of, screen reader order")
    if any("SMALL" in row.flags for row in rows):
        print("-- SMALL is a lead: some frameworks enlarge the touch area beyond a node's bounds; confirm before reporting")


if __name__ == "__main__":
    main()
