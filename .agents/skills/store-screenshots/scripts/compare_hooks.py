"""Build a local, non-exportable first-screenshot review at measured store width."""
import argparse
from html import escape
from pathlib import Path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", type=Path, action="append", required=True)
    parser.add_argument("--competitor", type=Path, action="append", default=[])
    parser.add_argument("--width", type=int, required=True, help="measured tile width in logical pixels")
    parser.add_argument("--market", required=True, help="store, country, language and surface")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if len(args.variant) not in (2, 3) or len(args.competitor) > 5:
        parser.error("provide two or three variants and up to five competitor screenshots")
    if args.width <= 0 or args.out.suffix != ".html":
        parser.error("use positive --width and --out file.html")

    def cards(paths, label):
        result = []
        for i, path in enumerate(paths, 1):
            if not path.is_file() or path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                parser.error(f"missing or unsupported file {path}")
            result.append(f'<figure><img src="{escape(path.resolve().as_uri())}" width="{args.width}" '
                          f'alt="{escape(path.name)}"><figcaption>{label} {i} · {escape(path.stem)}</figcaption></figure>')
        return "".join(result)

    title = escape(args.market)
    missing = 5 - len(args.competitor)
    html = f"""<!doctype html><html lang="en"><meta charset="utf-8">
<title>{title}</title><style>
body {{font:15px system-ui;margin:32px;color:#192333;background:#f7f8fa}}
section {{display:flex;flex-wrap:wrap;gap:20px}}
figure {{margin:0;width:{args.width}px;overflow-wrap:anywhere}}
figcaption {{margin-top:6px}} img {{display:block}}
</style><h1>{title}</h1>
<p>{args.width} logical pixels at 100% zoom. Evaluate the main benefit, legibility and distinction.</p>
<h2>First image candidates</h2><section>{cards(args.variant, "Variant")}</section>
<h2>Competitors</h2><section>{cards(args.competitor, "Reference")}</section>
<p>{missing} of five references missing. Record any comparisons made in the store separately.</p></html>"""
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(html, encoding="utf-8")
    print(f"HOOKS variants={len(args.variant)} competitors={len(args.competitor)} out={args.out}")


if __name__ == "__main__":
    main()
