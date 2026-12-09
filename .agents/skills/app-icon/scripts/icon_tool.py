# /// script
# requires-python = ">=3.10"
# dependencies = ["resvg-py>=0.2", "pillow>=10", "fonttools>=4.47", "vtracer>=1.0"]
# ///
"""App icon review sheet and platform export, from SVG sources.

Sources: SVG (1024x1024 viewBox) or square PNG, full bleed, no rounded corners.
  --icon  full icon as the iOS / Play Store user sees it (required)
  --fg    Android adaptive foreground (transparent outside the symbol)
  --bg    Android adaptive background (SVG path or a #RRGGBB colour)
  --mono  Android themed-icon layer (one flat colour on transparent)

Commands:
  sheet   writes a review PNG: real pixel sizes on light/dark wallpapers,
          launcher masks, safe-zone overlay, grayscale, squint blur,
          themed (monochrome) rendering, optional peer icons.
  export  writes assets/icon/*.png for flutter_launcher_icons, runs the
          blocking checks and prints the pubspec config to paste.
  glyph   writes an SVG of letters taken from a real font file (exact
          outlines, variable weight), centred on a 1024 canvas.
  trace   vectorises a raster (generated or commissioned art) into a
          1024 SVG with vtracer: few flat colours, or --bw for one colour.

Exit code 1 when a blocking check fails. Last line: ICON <cmd> ok|fail.
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

import resvg_py
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

LIGHT_WALL = (232, 236, 242)
DARK_WALL = (24, 26, 32)
# Android adaptive icon geometry, in dp of the 108dp layer.
LAYER_DP = 108
VISIBLE_DP = 72  # what a mask can show at most
SAFE_DP = 66  # circle that every mask keeps
PLAY_MAX_BYTES = 1024 * 1024


def render(src: str, size: int) -> Image.Image:
    """Render an SVG file, or a #RRGGBB colour, to an RGBA square."""
    if src.startswith("#"):
        return Image.new("RGBA", (size, size), src)
    if not src.lower().endswith(".svg"):  # a raster source, e.g. a commissioned PNG
        return Image.open(src).convert("RGBA").resize((size, size), Image.LANCZOS)
    data = resvg_py.svg_to_bytes(svg_path=src, width=size, height=size)
    return Image.open(io.BytesIO(bytes(data))).convert("RGBA")


def mask(size: int, shape: str) -> Image.Image:
    m = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(m)
    box = (0, 0, size - 1, size - 1)
    if shape == "circle":
        d.ellipse(box, fill=255)
    elif shape == "squircle":  # iOS-like continuous corner, approximated
        d.rounded_rectangle(box, radius=int(size * 0.2237), fill=255)
    elif shape == "rounded":
        d.rounded_rectangle(box, radius=int(size * 0.12), fill=255)
    elif shape == "teardrop":
        d.rounded_rectangle(box, radius=size // 2, fill=255)
        d.rectangle((size // 2, size // 2, size - 1, size - 1), fill=255)
    else:
        d.rectangle(box, fill=255)
    return m


def masked(img: Image.Image, shape: str) -> Image.Image:
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.paste(img, (0, 0), ImageChops.multiply(mask(img.width, shape), img.getchannel("A")))
    return out


def adaptive(fg: str, bg: str, size: int) -> Image.Image:
    """Compose fg over bg on the 108dp layer and crop to the 72dp viewport."""
    layer = int(size * LAYER_DP / VISIBLE_DP)
    full = render(bg, layer)
    full.alpha_composite(render(fg, layer))
    off = (layer - size) // 2
    return full.crop((off, off, off + size, off + size))


def themed(mono: str, size: int, dark: bool) -> Image.Image:
    """Android 13 themed icon: pale tint behind, dark tint glyph (inverted in dark mode)."""
    back, ink = ((60, 72, 60), (200, 230, 200)) if dark else ((214, 232, 214), (30, 60, 30))
    layer = int(size * LAYER_DP / VISIBLE_DP)
    alpha = render(mono, layer).getchannel("A")
    off = (layer - size) // 2
    alpha = alpha.crop((off, off, off + size, off + size))
    out = Image.new("RGBA", (size, size), back)
    out.paste(Image.new("RGBA", (size, size), ink), (0, 0), alpha)
    return out


def label(d: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, dark: bool) -> None:
    d.text(xy, text, fill=(220, 220, 220) if dark else (60, 60, 60), font=ImageFont.load_default(14))


def cmd_sheet(a: argparse.Namespace) -> int:
    icon = render(a.icon, 1024)
    rows: list[tuple[str, list[tuple[str, Image.Image]], bool]] = []

    sizes = [180, 120, 87, 60, 40, 29]
    for dark in (False, True):
        tiles = [(f"{s}px", masked(icon.resize((s, s), Image.LANCZOS), "squircle")) for s in sizes]
        rows.append(("iOS real pixel sizes " + ("dark" if dark else "light"), tiles, dark))

    probes = [
        ("grayscale", masked(ImageOps.grayscale(icon.convert("RGB")).convert("RGBA").resize((120, 120)), "squircle")),
        ("squint 48->120", masked(icon.resize((48, 48), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.2)).resize((120, 120), Image.NEAREST), "squircle")),
        ("24px", masked(icon.resize((24, 24), Image.LANCZOS), "squircle")),
    ]
    rows.append(("legibility probes", probes, False))

    if a.fg and a.bg:
        comp = adaptive(a.fg, a.bg, 144)
        tiles = [(s, masked(comp, s)) for s in ("circle", "squircle", "rounded", "teardrop")]
        guide = adaptive(a.fg, a.bg, 216)
        d = ImageDraw.Draw(guide)
        r = 216 * SAFE_DP / VISIBLE_DP / 2
        c = 108
        d.ellipse((c - r, c - r, c + r, c + r), outline=(255, 0, 80), width=2)
        tiles.append(("safe zone 66dp", guide))
        rows.append(("Android adaptive masks", tiles, False))
    if a.mono:
        rows.append(("Android themed", [("light", masked(themed(a.mono, 144, False), "circle")), ("dark", masked(themed(a.mono, 144, True), "circle"))], True))

    if a.peers:
        tiles = [(Path(p).stem[:12], masked(render(p, 120), "squircle")) for p in a.peers]
        mid = len(tiles) // 2
        tiles.insert(mid, ("YOURS", masked(icon.resize((120, 120), Image.LANCZOS), "squircle")))
        for dark in (False, True):
            rows.append(("among peers " + ("dark" if dark else "light"), tiles, dark))

    pad, head = 24, 28
    width = max(pad + sum(t.width + pad for _, t in tiles) for _, tiles, _ in rows)
    width = max(width, 760)
    height = sum(head + max(t.height for _, t in tiles) + 26 + pad for _, tiles, _ in rows)
    sheet = Image.new("RGB", (width, height), LIGHT_WALL)
    d = ImageDraw.Draw(sheet)
    y = 0
    for title, tiles, dark in rows:
        h = head + max(t.height for _, t in tiles) + 26 + pad
        d.rectangle((0, y, width, y + h), fill=DARK_WALL if dark else LIGHT_WALL)
        label(d, (pad, y + 8), title, dark)
        x = pad
        for name, t in tiles:
            sheet.paste(t, (x, y + head), t)
            label(d, (x, y + head + t.height + 4), name, dark)
            x += t.width + pad
        y += h
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(f"sheet: {out}")
    print("ICON sheet ok")
    return 0


def safe_zone_overflow(fg: str) -> float:
    """Share of foreground ink outside the 66dp safe circle (0..1)."""
    size = 432
    a = render(fg, size).getchannel("A")
    r = size * SAFE_DP / LAYER_DP / 2
    c = size / 2
    total = outside = 0
    px = a.load()
    for yy in range(0, size, 2):
        for xx in range(0, size, 2):
            v = px[xx, yy]
            if v > 32:
                total += 1
                if (xx - c) ** 2 + (yy - c) ** 2 > r * r:
                    outside += 1
    return outside / total if total else 0.0


def cmd_export(a: argparse.Namespace) -> int:
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    problems: list[str] = []

    icon = render(a.icon, 1024)
    if icon.getchannel("A").getextrema()[0] < 255:
        problems.append("--icon has transparent pixels: the App Store icon must be opaque (fill the background).")
    flat = Image.new("RGB", icon.size, (255, 255, 255))
    flat.paste(icon, (0, 0), icon)
    flat.save(out / "icon_1024.png")  # RGB, no alpha channel at all

    play = out / "play_store_512.png"
    icon.resize((512, 512), Image.LANCZOS).save(play, optimize=True)
    if play.stat().st_size > PLAY_MAX_BYTES:
        problems.append(f"{play.name} is {play.stat().st_size // 1024} KB, Play allows 1024 KB.")

    written = ["icon_1024.png", "play_store_512.png"]
    if a.fg and a.bg:
        render(a.fg, 1024).save(out / "android_foreground.png")
        render(a.bg, 1024).convert("RGB").save(out / "android_background.png")
        written += ["android_foreground.png", "android_background.png"]
        over = safe_zone_overflow(a.fg)
        if over > 0.02:
            problems.append(f"{over:.0%} of the foreground lies outside the 66dp safe zone: circle masks will clip it.")
    elif a.fg or a.bg:
        problems.append("--fg and --bg go together.")
    if a.mono:
        m = render(a.mono, 1024)
        solid = {p[:3] for _, p in (m.getcolors(1 << 21) or []) if p[3] > 200}
        if len(solid) > 4:
            problems.append("--mono should be one flat colour on transparent; Android tints it.")
        m.save(out / "android_monochrome.png")
        written.append("android_monochrome.png")

    for f in written:
        print(f"wrote: {out / f}")
    print("\nflutter_launcher_icons config (pubspec.yaml or flutter_launcher_icons.yaml):\n")
    rel = out.as_posix()
    cfg = [
        "flutter_launcher_icons:",
        "  android: \"launcher_icon\"",
        "  ios: true",
        "  remove_alpha_ios: true",
        f"  image_path: \"{rel}/icon_1024.png\"",
    ]
    if a.fg and a.bg:
        cfg += [
            f"  adaptive_icon_foreground: \"{rel}/android_foreground.png\"",
            (f"  adaptive_icon_background: \"{a.bg}\"" if a.bg.startswith("#") else f"  adaptive_icon_background: \"{rel}/android_background.png\""),
        ]
    if a.mono:
        cfg.append(f"  adaptive_icon_monochrome: \"{rel}/android_monochrome.png\"")
    print("\n".join(cfg))
    for p in problems:
        print(f"FAIL: {p}", file=sys.stderr)
    print(f"ICON export {'fail' if problems else 'ok'}")
    return 1 if problems else 0


def cmd_glyph(a: argparse.Namespace) -> int:
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont

    font = TTFont(a.font)
    if a.wght is not None:
        if "fvar" not in font:
            print(f"FAIL: {a.font} is not a variable font; pick the static weight file instead.", file=sys.stderr)
            print("ICON glyph fail")
            return 1
        from fontTools.varLib.instancer import instantiateVariableFont

        font = instantiateVariableFont(font, {"wght": a.wght})
    cmap = font.getBestCmap()
    gs = font.getGlyphSet()
    missing = [ch for ch in a.text if ord(ch) not in cmap]
    if missing:
        print(f"FAIL: {a.font} has no glyph for {missing!r}.", file=sys.stderr)
        print("ICON glyph fail")
        return 1
    # Lay the glyphs out on the baseline (no kerning or ligatures: one or two letters).
    placed, x = [], 0.0
    for ch in a.text:
        name = cmap[ord(ch)]
        placed.append((name, x))
        x += gs[name].width + a.tracking * font["head"].unitsPerEm
    bounds = BoundsPen(gs)
    for name, dx in placed:
        gs[name].draw(TransformPen(bounds, (1, 0, 0, 1, dx, 0)))
    if not bounds.bounds:
        print("FAIL: the text has no outline.", file=sys.stderr)
        print("ICON glyph fail")
        return 1
    x0, y0, x1, y1 = bounds.bounds
    scale = min(1024 * a.height / (y1 - y0), 1024 * a.max_width / (x1 - x0))
    tx = 512 - scale * (x0 + x1) / 2
    ty = 512 + a.lift * 1024 + scale * (y0 + y1) / 2  # flip y: font units grow upwards
    pen = SVGPathPen(gs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    for name, dx in placed:
        gs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, tx + scale * dx, ty)))
    bg = f'<rect width="1024" height="1024" fill="{a.bg}"/>' if a.bg else ""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024">'
        f'{bg}<path fill="{a.fill}" d="{pen.getCommands()}"/></svg>\n'
    )
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg)
    print(f"glyph: {out} ({a.text!r}, {Path(a.font).name}{f' wght {a.wght}' if a.wght else ''})")
    print("ICON glyph ok")
    return 0


def cmd_trace(a: argparse.Namespace) -> int:
    import re

    import vtracer

    img = Image.open(a.input).convert("RGBA")
    if abs(img.width - img.height) > 2:
        print(f"FAIL: {a.input} is {img.width}x{img.height}; crop it square first.", file=sys.stderr)
        print("ICON trace fail")
        return 1
    img = img.resize((1024, 1024), Image.LANCZOS)
    if a.bw:  # vtracer keeps the dark pixels; flatten on white, invert for a light symbol
        flat = Image.new("RGB", img.size, (255, 255, 255))
        flat.paste(img, (0, 0), img)
        img = ImageOps.invert(flat) if a.invert else flat
    buf = io.BytesIO()
    img.save(buf, "PNG")
    if a.bw:
        cfg = vtracer.Config(clustering="binary", filter_speckle=a.speckle, binary_threshold=a.threshold)
    else:
        cfg = vtracer.Config(filter_speckle=a.speckle, max_colors=a.colors, layer_difference=a.layer_difference)
    svg = vtracer.convert_bytes(buf.getvalue(), cfg, "png")
    if "viewBox" not in svg[:300]:
        svg = re.sub(r"<svg\b", '<svg viewBox="0 0 1024 1024"', svg, count=1)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(svg)
    paths = svg.count("<path")
    colors = len(set(re.findall(r'fill="(#[0-9A-Fa-f]{6})"', svg)))
    print(f"trace: {out} ({paths} paths, {colors} colours, {out.stat().st_size // 1024} KB)")
    if paths > 150:
        print("note: many paths - simplify the art or lower --colors; an icon rarely needs more than ~30.")
    print("ICON trace ok")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("sheet", "export"):
        s = sub.add_parser(name)
        s.add_argument("--icon", required=True)
        s.add_argument("--fg")
        s.add_argument("--bg")
        s.add_argument("--mono")
        if name == "sheet":
            s.add_argument("--peers", nargs="*", default=[], help="PNG/SVG icons of competing apps")
            s.add_argument("--out", default="build/app_icon/sheet.png")
        else:
            s.add_argument("--out", default="assets/icon")
    g = sub.add_parser("glyph", help="letters from a font file as an SVG path")
    g.add_argument("--font", required=True, help="TTF/OTF; check its licence allows logo use (OFL does)")
    g.add_argument("--text", required=True, help="one or two characters")
    g.add_argument("--wght", type=float, help="weight axis of a variable font, e.g. 800")
    g.add_argument("--height", type=float, default=0.55, help="ink height as a share of the canvas")
    g.add_argument("--max-width", type=float, default=0.7, help="ink width cap as a share of the canvas")
    g.add_argument("--lift", type=float, default=0.0, help="move up by this share of the canvas (optical centre)")
    g.add_argument("--tracking", type=float, default=0.0, help="extra space between letters, in em")
    g.add_argument("--fill", default="#FFFFFF")
    g.add_argument("--bg", help="#RRGGBB background rect; omit for a transparent layer")
    g.add_argument("--out", required=True)
    t = sub.add_parser("trace", help="vectorise a square raster with vtracer")
    t.add_argument("--in", dest="input", required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--bw", action="store_true", help="one colour (monochrome layer, notification icon)")
    t.add_argument("--colors", type=int, default=6, help="max colours in colour mode")
    t.add_argument("--layer-difference", type=int, default=24)
    t.add_argument("--invert", action="store_true", help="--bw: the symbol is light on a dark background")
    t.add_argument("--threshold", type=int, default=128, help="--bw luminance cut")
    t.add_argument("--speckle", type=int, default=8, help="drop specks smaller than this (px)")
    a = p.parse_args()
    return {"sheet": cmd_sheet, "export": cmd_export, "glyph": cmd_glyph, "trace": cmd_trace}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
