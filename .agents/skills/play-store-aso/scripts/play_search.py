"""Record public Google Play search cards for one country and language.

Place one query per line in --terms-file. Results are observations of the web
page, including possible ads. Verify the app detail pages before using claims.
"""
import argparse
import datetime as dt
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import time
from urllib import error, parse, request


class Cards(HTMLParser):
    """Use public details links and visible text without depending on CSS classes."""

    def __init__(self):
        super().__init__()
        self.cards = {}
        self.package = None

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        self.package = None
        link = parse.urlsplit(dict(attrs).get("href") or "")
        if link.netloc not in ("", "play.google.com") or link.path != "/store/apps/details":
            return
        package = parse.parse_qs(link.query).get("id", [""])[0]
        if re.fullmatch(r"[A-Za-z][\w]*(?:\.\w+)+", package, re.ASCII):
            self.package = package
            self.parts = []

    def handle_data(self, data):
        if self.package and data.strip():
            self.parts.append(" ".join(data.split()))

    def handle_endtag(self, tag):
        if tag == "a" and self.package:
            if self.parts:
                self.cards.setdefault(self.package, " · ".join(self.parts))
            self.package = None


def fetch(url):
    with request.urlopen(url, timeout=20) as response:
        return response.read().decode("utf-8")


def snapshot(terms, country, language, day, cache, limit, fetcher=fetch, sleep=time.sleep):
    market = {"gl": country, "hl": language}
    records, errors = [], []
    called = False
    for term in dict.fromkeys(terms):
        url = "https://play.google.com/store/search?" + parse.urlencode({"q": term, "c": "apps", **market})
        path = cache / day / (hashlib.sha256(url.encode()).hexdigest() + ".json")
        try:
            if path.exists():
                cards = json.loads(path.read_text(encoding="utf-8"))
            else:
                if called:
                    sleep(3)
                called = True
                page = Cards()
                page.feed(fetcher(url))
                page.close()
                if not page.cards:
                    errors.append(f"{term}: no readable cards. Check consent, markup or empty results manually.")
                    continue
                cards = [{"package": pkg, "label": label,
                          "url": "https://play.google.com/store/apps/details?" +
                                 parse.urlencode({"id": pkg, **market})} for pkg, label in page.cards.items()]
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(cards, ensure_ascii=False), encoding="utf-8")
            records.append({"term": term, "url": url, "cards": cards[:limit]})
        except (OSError, ValueError) as exc:
            errors.append(f"{term}: {exc}")
            if isinstance(exc, error.HTTPError) and exc.code in (403, 429):
                errors.append("Stopped on access or rate limit. Remaining queries were skipped.")
                break
    return {"date": day, "country": country, "language": language, "queries": records, "errors": errors}


def markdown(data):
    def escape(text):
        return re.sub(r"([\\\[\]<>*_#`])", r"\\\1", text)

    lines = [f"# Google Play · {data['country']} · {data['language']} · {data['date']}", "",
             "Public web cards in page order. May include ads. No organic rank or volume inferred."]
    for q in data["queries"]:
        lines += ["", f"## [{escape(q['term'])}]({q['url']})", ""]
        for c in q["cards"]:
            lines.append(f"- [{escape(c['label'])}]({c['url']}) ({c['package']})")
    if data["errors"]:
        lines += ["", "## Incomplete snapshot", ""] + ["- " + escape(e) for e in data["errors"]]
    return "\n".join(lines) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--country", required=True, type=str.upper)
    parser.add_argument("--language", required=True)
    parser.add_argument("--term", action="append", default=[])
    parser.add_argument("--terms-file", type=Path)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument("--cache", type=Path, default=Path("build/play_search"))
    parser.add_argument("--out", type=Path, required=True, help="Markdown path (also writes adjacent JSON)")
    args = parser.parse_args(argv)
    if not re.fullmatch("[A-Z]{2}", args.country) or not re.fullmatch(r"[a-z]{2,3}([_-][A-Za-z0-9]+)*", args.language):
        parser.error("use a country and language such as FR and fr")
    if not 1 <= args.limit <= 50 or args.out.suffix != ".md":
        parser.error("use --limit 1..50 and --out file.md")
    if args.terms_file:
        args.term.extend(args.terms_file.read_text(encoding="utf-8").splitlines())
    terms = [t.strip() for t in args.term if t.strip() and not t.strip().startswith("#")]
    if not terms:
        parser.error("give --term or --terms-file")
    result = snapshot(terms, args.country, args.language, dt.date.today().isoformat(), args.cache, args.limit)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(markdown(result), encoding="utf-8")
    args.out.with_suffix(".json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"PLAY_SEARCH queries={len(result['queries'])} errors={len(result['errors'])} out={args.out}")
    return int(bool(result["errors"]))


if __name__ == "__main__":
    sys.exit(main())
