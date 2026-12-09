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
          themed (monochrome) rendering, optional peer icons; split into
          pages small enough to be seen 1:1; prints contrast/size metrics.
  board   finalists side by side (180/60/29 px, light/dark) for the user.
  export  writes assets/icon/*.png for flutter_launcher_icons, runs the
          blocking checks and prints the pubspec config to paste.
  verify  after `dart run flutter_launcher_icons`, checks what it wrote into
          the app: opaque iOS icons, adaptive XML with 0% inset, themed
          layer present.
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


def visible_fg(fg: str, size: int) -> Image.Image:
    """The part of a 108dp foreground layer a launcher shows (inner 72dp)."""
    layer = int(size * LAYER_DP / VISIBLE_DP)
    off = (layer - size) // 2
    return render(fg, layer).crop((off, off, off + size, off + size))


def ios_appearances(icon: Image.Image, fg: str, size: int) -> list[tuple[str, Image.Image]]:
    """Rough previews of the iOS 26 appearances (the system renders the real ones)."""
    sym = visible_fg(fg, size)
    alpha = sym.getchannel("A")
    lum = ImageOps.grayscale(sym.convert("RGB"))
    tiles = [("default", icon.resize((size, size), Image.LANCZOS))]
    dark = Image.linear_gradient("L").resize((size, size)).point(lambda v: 18 + v // 12)
    dark = Image.merge("RGBA", (dark, dark, dark, Image.new("L", (size, size), 255)))
    d = dark.copy()
    d.alpha_composite(sym)
    tiles.append(("dark", d))
    for name, tint in (("tinted", (255, 170, 60)), ("tinted blue", (90, 160, 255))):
        t = dark.copy()
        ink = Image.new("RGBA", (size, size), tint)
        t.paste(ink, (0, 0), ImageChops.multiply(alpha, lum.point(lambda v: 90 + v * 165 // 255)))
        tiles.append((name, t))
    for name, base in (("clear light", (205, 215, 230)), ("clear dark", (40, 44, 52))):
        c = Image.new("RGBA", (size, size), base + (255,))
        glass = Image.new("RGBA", (size, size), (255, 255, 255, 255))
        c.paste(glass, (0, 0), alpha.point(lambda v: v * 85 // 100))
        tiles.append((name, c))
    return [(n, masked(t, "squircle")) for n, t in tiles]


def silhouette(icon: Image.Image, size: int) -> Image.Image:
    """Two-tone cut at the mean luminance: is there one readable shape?"""
    g = ImageOps.grayscale(icon.convert("RGB")).resize((size, size), Image.LANCZOS)
    cut = sum(i * n for i, n in enumerate(g.histogram())) / (size * size)
    return g.point(lambda v: 255 if v > cut else 0).convert("RGBA")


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
        ("silhouette", masked(silhouette(icon, 120), "squircle")),
        ("grayscale", masked(ImageOps.grayscale(icon.convert("RGB")).convert("RGBA").resize((120, 120)), "squircle")),
        ("squint 48->120", masked(icon.resize((48, 48), Image.LANCZOS).filter(ImageFilter.GaussianBlur(1.2)).resize((120, 120), Image.NEAREST), "squircle")),
        ("24px", masked(icon.resize((24, 24), Image.LANCZOS), "squircle")),
    ]
    rows.append(("legibility probes", probes, False))

    if a.fg:
        rows.append(("iOS appearances (approximate: confirm on the Simulator)", ios_appearances(icon, a.fg, 120), False))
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

    for path in write_pages(rows, Path(a.out)):
        print(f"sheet: {path}")
    print_metrics(icon)
    print("ICON sheet ok")
    return 0


# Image readers downscale big images (Claude: ~1.15 MP or 1568 px on the long
# edge), which would blur the real-pixel rows. Keep every page under both.
PAGE_MAX_PX = 1_100_000
PAGE_MAX_EDGE = 1500


def write_pages(rows: list, out: Path) -> list[Path]:
    """Lay rows out top to bottom and split them into pages a reader sees 1:1."""
    pad, head = 24, 28
    width = max(760, max(pad + sum(t.width + pad for _, t in tiles) for _, tiles, _ in rows))
    max_h = min(PAGE_MAX_EDGE, PAGE_MAX_PX // width)
    pages: list[list] = [[]]
    used = 0
    for row in rows:
        h = head + max(t.height for _, t in row[1]) + 26 + pad
        if pages[-1] and used + h > max_h:
            pages.append([])
            used = 0
        pages[-1].append((row, h))
        used += h
    out.parent.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, page in enumerate(pages, 1):
        sheet = Image.new("RGB", (width, sum(h for _, h in page)), LIGHT_WALL)
        d = ImageDraw.Draw(sheet)
        y = 0
        for (title, tiles, dark), h in page:
            d.rectangle((0, y, width, y + h), fill=DARK_WALL if dark else LIGHT_WALL)
            label(d, (pad, y + 8), title, dark)
            x = pad
            for name, t in tiles:
                sheet.paste(t, (x, y + head), t)
                label(d, (x, y + head + t.height + 4), name, dark)
                x += t.width + pad
            y += h
        path = out if len(pages) == 1 else out.with_name(f"{out.stem}-{i}{out.suffix}")
        sheet.save(path)
        paths.append(path)
    return paths


def pixels(img: Image.Image) -> list:
    return list(img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata())


def rel_lum(rgb: tuple[float, float, float]) -> float:
    def ch(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = rgb
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def print_metrics(icon: Image.Image) -> None:
    """Numbers behind rules 3-5, from the flat icon. Advisory, printed only."""
    n = 256
    rgb = icon.convert("RGB").resize((n, n), Image.LANCZOS)
    gray = ImageOps.grayscale(rgb)
    cut = sum(i * c for i, c in enumerate(gray.histogram())) / (n * n)
    hi = gray.point(lambda v: 255 if v > cut else 0)
    corners = [hi.getpixel(p) for p in ((2, 2), (n - 3, 2), (2, n - 3), (n - 3, n - 3))]
    bg_is_hi = sum(1 for c in corners if c) >= 2
    sym = hi if not bg_is_hi else ImageOps.invert(hi)
    sym = sym.filter(ImageFilter.MedianFilter(3))
    bbox = sym.getbbox()
    if not bbox:
        print("metrics: no symbol found apart from the background")
        return
    px = pixels(rgb)
    m = pixels(sym)
    fg_px = [p for p, v in zip(px, m) if v]
    bg_px = [p for p, v in zip(px, m) if not v]
    if not fg_px or not bg_px:
        print("metrics: icon is a single flat area")
        return
    mean = lambda ps: tuple(sum(c[i] for c in ps) / len(ps) for i in range(3))  # noqa: E731
    l1, l2 = sorted((rel_lum(mean(fg_px)), rel_lum(mean(bg_px))), reverse=True)
    contrast = (l1 + 0.05) / (l2 + 0.05)
    w = (bbox[2] - bbox[0]) / n
    h = (bbox[3] - bbox[1]) / n
    # Parts thinner than 6 % of the canvas: what a morphological opening removes.
    k = int(n * 0.06) | 1
    opened = sym.filter(ImageFilter.MinFilter(k)).filter(ImageFilter.MaxFilter(k))
    ink = sum(1 for v in m if v)
    thin = sum(1 for a_, b_ in zip(m, pixels(opened)) if a_ and not b_) / ink
    flags = []
    if contrast < 3:
        flags.append("contrast below 3:1")
    if not 0.5 <= max(w, h) <= 0.8:
        flags.append("symbol size outside 50-80 %")
    if thin > 0.15:
        flags.append("many parts thinner than 6 %: they blur at 29-40 px")
    print(
        f"metrics: symbol/background contrast {contrast:.1f}:1 (aim >= 3), "
        f"symbol {w:.0%} x {h:.0%} of canvas (aim 55-70 % wide), "
        f"thin parts {thin:.0%} of the symbol (aim < 15 %)"
        + (f"  WARN: {'; '.join(flags)}" if flags else "")
    )


def cmd_board(a: argparse.Namespace) -> int:
    """Finalists side by side, for the user to choose from."""
    icons = [(Path(p).stem[:14], render(p, 1024)) for p in a.icons]
    rows = []
    for size in (180, 60, 29):
        for dark in (False, True):
            tiles = [(name, masked(i.resize((size, size), Image.LANCZOS), "squircle")) for name, i in icons]
            rows.append((f"{size}px " + ("dark" if dark else "light"), tiles, dark))
    for path in write_pages(rows, Path(a.out)):
        print(f"board: {path}")
    print("ICON board ok")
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
        # iOS 18+ dark: the symbol on transparent (iOS draws the dark backdrop);
        # tinted: the same in grayscale (iOS applies the tint).
        sym = visible_fg(a.fg, 1024)
        sym.save(out / "ios_dark.png")
        g = ImageOps.grayscale(sym.convert("RGB"))
        Image.merge("RGBA", (g, g, g, sym.getchannel("A"))).save(out / "ios_tinted.png")
        written += ["ios_dark.png", "ios_tinted.png"]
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
            f"  image_path_ios_dark_transparent: \"{rel}/ios_dark.png\"",
            f"  image_path_ios_tinted_grayscale: \"{rel}/ios_tinted.png\"",
            "  adaptive_icon_foreground_inset: 0  # layers are already drawn on the 108dp canvas",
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


def cmd_verify(a: argparse.Namespace) -> int:
    """Check what flutter_launcher_icons generated in the app."""
    import json
    import re

    root = Path(a.app)
    problems: list[str] = []
    iconset = root / "ios/Runner/Assets.xcassets/AppIcon.appiconset"
    contents = iconset / "Contents.json"
    if contents.exists():
        images = json.loads(contents.read_text()).get("images", [])
        plain = [i["filename"] for i in images if i.get("filename") and not i.get("appearances")]
        variants = [i["appearances"][0].get("value") for i in images if i.get("appearances")]
        for f in sorted(set(plain)):
            p = iconset / f
            if not p.exists():
                problems.append(f"iOS: {f} listed in Contents.json but missing.")
            elif Image.open(p).mode in ("RGBA", "LA", "P") and Image.open(p).convert("RGBA").getchannel("A").getextrema()[0] < 255:
                problems.append(f"iOS: {f} has transparency; App Store Connect rejects it (set remove_alpha_ios: true).")
        print(f"iOS: {len(set(plain))} icon files checked; appearances: {sorted(set(variants)) or 'none (dark/tinted derived by iOS)'}")
    else:
        problems.append(f"iOS: {contents} not found.")
    xml = root / f"android/app/src/main/res/mipmap-anydpi-v26/{a.android_name}.xml"
    if xml.exists():
        text = xml.read_text()
        insets = re.findall(r'android:inset="([\d.]+)%"', text)
        if any(float(v) != 0 for v in insets):
            problems.append(f"Android: {xml.name} insets the layers by {insets}%: the symbol shrinks; set adaptive_icon_foreground_inset: 0.")
        if a.mono and "<monochrome>" not in text:
            problems.append(f"Android: {xml.name} has no <monochrome> layer: no themed icon.")
        print(f"Android: {xml.name} found (monochrome: {'yes' if '<monochrome>' in text else 'no'})")
    else:
        problems.append(f"Android: {xml} not found (adaptive icon not generated).")
    for p in problems:
        print(f"FAIL: {p}", file=sys.stderr)
    print(f"ICON verify {'fail' if problems else 'ok'}")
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
    b = sub.add_parser("board", help="finalists side by side for the user")
    b.add_argument("icons", nargs="+")
    b.add_argument("--out", default="build/app_icon/board.png")
    v = sub.add_parser("verify", help="check flutter_launcher_icons output in the app")
    v.add_argument("--app", default=".")
    v.add_argument("--android-name", default="launcher_icon")
    v.add_argument("--mono", action="store_true", help="a themed layer is expected")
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
    return {"sheet": cmd_sheet, "board": cmd_board, "export": cmd_export, "verify": cmd_verify, "glyph": cmd_glyph, "trace": cmd_trace}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
