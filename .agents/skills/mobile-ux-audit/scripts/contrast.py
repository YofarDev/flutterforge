# /// script
# requires-python = ">=3.10"
# dependencies = ["pillow>=10"]
# ///
"""Measure WCAG contrast from the pixels an app really rendered.

Usage:
  contrast.py SHOT.png PATCH [PATCH ...] [--bg X,Y,W,H]

  PATCH is X,Y,W,H in image pixels, optionally named ("title=120,300,400,40"),
  or bounds copied from a11y_report.py ("title=[120,300][520,340]").

For each patch, prints the background colour, the colour in the patch that
contrasts most with it (the text or icon colour), the WCAG contrast ratio and
the thresholds it passes. A screenshot is already composited, so opacity, the
dark theme and elevation overlays are all inside the number.

Keep a patch around one run of text and nothing else, and read the two colours
in the output: when either is not the pair you meant, the patch caught more
than one element. Without --bg the background is the patch's dominant colour;
a warning means it has none (text over an image or a gradient): measure the
worst spot with an explicit --bg, or report the range.
"""
import argparse
import re
import sys

from PIL import Image

AA_TEXT, AA_LARGE, AAA_TEXT = 4.5, 3.0, 7.0
UNIFORM_ENOUGH = 0.4
PATCH = re.compile(r"^(?:(\w[\w .-]*)=)?(.+)$")
AREA = re.compile(r"^(\d+),(\d+),(\d+),(\d+)$")
BOUNDS = re.compile(r"^\[(\d+),(\d+)\]\[(\d+),(\d+)\]$")


def luminance(rgb):
    def channel(value):
        value /= 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    red, green, blue = (channel(value) for value in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(a, b):
    light, dark = sorted((luminance(a), luminance(b)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def histogram(image, box):
    """{colour: pixel count} for a patch given as x, y, w, h."""
    x, y, w, h = box
    found = image.crop((x, y, x + w, y + h)).getcolors(w * h)
    return {colour: count for count, colour in found}


def dominant(colours):
    """The most common colour, near-identical neighbours counted with it
    (screenshots carry a little noise), and the share of pixels in that group."""
    groups = {}
    for colour, count in colours.items():
        key = tuple(value >> 4 for value in colour)
        total, best = groups.get(key, (0, (0, colour)))
        groups[key] = (total + count, max(best, (count, colour)))
    total, (_, colour) = max(groups.values())
    return colour, total / sum(colours.values())


def most_contrasting(colours, background):
    """The colour at the 98th percentile of contrast against the background:
    the core of anti-aliased text, without being thrown by a stray pixel."""
    ranked = sorted(colours, key=lambda colour: contrast(colour, background), reverse=True)
    need = max(3, round(0.02 * sum(colours.values())))
    seen = 0
    for colour in ranked:
        seen += colours[colour]
        if seen >= need:
            return colour
    return ranked[0]


def parse_area(spec, image):
    """A patch as x, y, w, h, from X,Y,W,H or from [x1,y1][x2,y2]."""
    area, bounds = AREA.fullmatch(spec), BOUNDS.fullmatch(spec)
    if area:
        x, y, w, h = map(int, area.groups())
    elif bounds:
        x1, y1, x2, y2 = map(int, bounds.groups())
        x, y, w, h = x1, y1, x2 - x1, y2 - y1
    else:
        sys.exit(f'error: "{spec}" is neither X,Y,W,H nor [x1,y1][x2,y2]')
    if w <= 0 or h <= 0:
        sys.exit(f'error: patch "{spec}" is empty')
    if x < 0 or y < 0 or x + w > image.width or y + h > image.height:
        sys.exit(
            f'error: patch "{spec}" lies outside the {image.width}x{image.height} image. '
            "Coordinates are image pixels: on iOS, multiply idb points by the screen scale."
        )
    return x, y, w, h


def hexa(rgb):
    return "{:02x}{:02x}{:02x}".format(*rgb)


def main():
    parser = argparse.ArgumentParser(description="Measure WCAG contrast on a screenshot.")
    parser.add_argument("shot", help="the screenshot (PNG or JPEG)")
    parser.add_argument(
        "patches", nargs="+", help='X,Y,W,H or [x1,y1][x2,y2], optionally prefixed with "name="'
    )
    parser.add_argument(
        "--bg", help="X,Y,W,H background area shared by every patch; default: each patch's dominant colour"
    )
    args = parser.parse_args()

    try:
        image = Image.open(args.shot).convert("RGB")
    except (OSError, ValueError) as error:
        sys.exit(f"error: cannot read {args.shot}: {error}")

    shared = None
    if args.bg:
        shared = dominant(histogram(image, parse_area(args.bg, image)))

    print(f"{args.shot}  {image.width}x{image.height}px")
    for spec in args.patches:
        found = PATCH.fullmatch(spec)
        name, area = (found.group(1), found.group(2)) if found else (spec, spec)
        box = parse_area(area, image)
        colours = histogram(image, box)
        background, share = shared if shared else dominant(colours)
        foreground = most_contrasting(colours, background)
        ratio = contrast(foreground, background)
        verdicts = " | ".join(
            f"{label} {'pass' if ratio >= limit else 'FAIL'}"
            for label, limit in (
                ("AA text", AA_TEXT),
                ("AA large text & UI", AA_LARGE),
                ("AAA text", AAA_TEXT),
            )
        )
        print(f"{name:<18} fg #{hexa(foreground)}  bg #{hexa(background)}  {ratio:5.2f}:1  {verdicts}")
        if shared is None and share >= 0.98:
            print(f"{'':<18} note: one colour only in this patch, so there is no foreground here: include the text, or pass --bg")
        elif shared is None and share < UNIFORM_ENOUGH:
            print(
                f"{'':<18} warning: no single background colour ({share:.0%} of the patch). "
                "Text over an image or a gradient: measure the worst spot with --bg, or report the range."
            )


if __name__ == "__main__":
    main()
