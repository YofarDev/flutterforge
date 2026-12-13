#!/usr/bin/env python3
"""itunes_search: competitor discovery and the long-tail screen, from the free
iTunes Search API, as one dated Markdown report.

    uv run python -I itunes_search.py --country us,gb --term "comic maker" \\
        --term "speech bubble" [--terms-file intents.txt] [--limit 10] \\
        [--out docs/app-store/aso/2026-12-09-search.md] [--cache build/aso_search]

For each storefront x phrase it records the API's top results (name, seller,
genre, rating, rating count, current-version date, whether the name holds the
exact phrase) and the long-tail screen (OBS, a field heuristic, not Apple data):
how many of the top 10 have fewer than 500 ratings, how many have 10,000+, and
how many names contain the exact phrase.

The API order is NOT the App Store's in-app search ranking: never quote it as
"ranks #n". The API ignores storefront language (its `lang` only knows en_us
and ja_jp), so terms are sent as written and the storefront comes from
`country`. Apple documents a limit of about 20 calls per minute: calls are
spaced by --delay (default 3.2 s), answers are cached per day in --cache, and a
403/429 waits 60 s once, then stops with a partial report.

--terms-file: one phrase per line, optional "cc:" prefix to restrict a line to
one storefront ("fr:créer une bd"); blank lines and # comments are ignored.

Exit codes: 0 ok, 1 stopped by rate limiting or network errors (partial
report written), 2 usage.
"""

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://itunes.apple.com/search"
FEW, MANY = 500, 10_000
WINNABLE_MIN_FEW, CROWDED_MIN_MANY = 6, 3


class RateLimited(Exception):
    pass


def build_url(term, country, limit):
    q = urllib.parse.urlencode({"term": term, "country": country, "entity": "software", "limit": limit})
    return "%s?%s" % (API, q)


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "aso-research-script/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise RateLimited(str(exc.code)) from exc
        raise


def norm(text):
    return re.sub(r"\s+", " ", (text or "").casefold()).strip()


def row(result, term):
    name = result.get("trackName", "")
    return {
        "name": name,
        "seller": result.get("sellerName", ""),
        "genre": result.get("primaryGenreName", ""),
        "rating": round(float(result["averageUserRating"]), 2) if result.get("averageUserRating") is not None else None,
        "count": int(result["userRatingCount"]) if result.get("userRatingCount") is not None else None,
        "price": result.get("formattedPrice") or result.get("price"),
        "updated": (result.get("currentVersionReleaseDate") or "")[:10],
        "id": result.get("trackId"),
        "url": result.get("trackViewUrl", ""),
        "phrase_in_name": norm(term) in norm(name),
    }


def screen(rows):
    top = rows[:10]
    counts = [r["count"] for r in top if r["count"] is not None]
    unknown = len(top) - len(counts)
    few = sum(n < FEW for n in counts)
    many = sum(n >= MANY for n in counts)
    phrase = sum(1 for r in top if r["phrase_in_name"])
    if not top:
        verdict = "no results"
    elif unknown:
        verdict = "insufficient data (%d missing counts)" % unknown
    elif few >= WINNABLE_MIN_FEW and many == 0:
        verdict = "winnable for a new app (OBS)"
    elif many >= CROWDED_MIN_MANY:
        verdict = "crowded: not yet (OBS)"
    else:
        verdict = "mixed (OBS)"
    return {"n": len(top), "few": few, "many": many, "unknown": unknown, "phrase": phrase, "verdict": verdict}


def parse_terms(terms, terms_file, countries):
    """[(country, term)] in input order, without duplicates."""
    pairs = [(c, t) for t in terms for c in countries]
    if terms_file:
        for line in Path(terms_file).read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = re.match(r"^([a-z]{2}):(.+)$", line, re.I)
            if m:
                pairs.append((m.group(1).lower(), m.group(2).strip()))
            else:
                pairs.extend((c, line) for c in countries)
    seen, out = set(), []
    for p in pairs:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def cache_path(cache, day, country, term, limit):
    key = hashlib.sha1(("%s|%s|%d" % (country, term, limit)).encode("utf-8")).hexdigest()[:16]
    return Path(cache) / day / ("%s-%s.json" % (country, key))


def search_all(pairs, limit, cache, delay, day, fetcher=fetch, sleep=time.sleep, log=print):
    """{(country, term): rows}; stops early on repeated rate limiting."""
    results, last_call, errors = {}, None, []
    for country, term in pairs:
        path = cache_path(cache, day, country, term, limit) if cache else None
        if path and path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            if last_call is not None:
                sleep(delay)
            url = build_url(term, country, limit)
            try:
                try:
                    data = fetcher(url)
                except RateLimited:
                    log("rate limited on %s %r: waiting 60 s" % (country, term))
                    sleep(60)
                    data = fetcher(url)
            except RateLimited:
                errors.append("rate limited again on %s %r: stopped" % (country, term))
                break
            except (urllib.error.URLError, OSError, ValueError) as exc:
                errors.append("%s %r: %s" % (country, term, exc))
                last_call = True
                continue
            last_call = True
            if path:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        results[(country, term)] = [row(r, term) for r in data.get("results", [])
                                    if r.get("wrapperType", "software") == "software"]
    return results, errors


def md_escape(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def render(results, errors, day, limit):
    lines = [
        "# iTunes Search API snapshot, %s" % day,
        "",
        "Source: `%s` (entity=software, limit=%d). API order is not the in-app ranking: never "
        "write \"ranks #n\". Long-tail screen thresholds are a field heuristic (OBS): "
        "winnable = %d+ of the top 10 under %d ratings and none at %d+; crowded = %d+ at %d+."
        % (API, limit, WINNABLE_MIN_FEW, FEW, MANY, CROWDED_MIN_MANY, MANY),
        "",
        "## Long-tail screen",
        "",
        "| Storefront | Phrase | Top n | < %d ratings | %d+ ratings | Exact phrase in name | Verdict (OBS) |"
        % (FEW, MANY),
        "| --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for (country, term), rows in results.items():
        s = screen(rows)
        lines.append("| %s | %s | %d | %d | %d | %d | %s |" % (
            country, md_escape(term), s["n"], s["few"], s["many"], s["phrase"], s["verdict"]))
    lines += ["", "Autocomplete (typing the phrase slowly in the App Store search bar) is not "
              "checked here: ask the owner or write \"not checked\".", ""]
    for (country, term), rows in results.items():
        lines += ["## %s: %s" % (country, md_escape(term)), "",
                  "| # | App | Seller | Genre | Rating | Ratings | Price | Updated | Phrase in name |",
                  "| ---: | --- | --- | --- | ---: | ---: | --- | --- | --- |"]
        for i, r in enumerate(rows, 1):
            lines.append("| %d | [%s](%s) | %s | %s | %s | %s | %s | %s | %s |" % (
                i, md_escape(r["name"]), r["url"], md_escape(r["seller"]), md_escape(r["genre"]),
                "—" if r["rating"] is None else "%.2f" % r["rating"],
                "—" if r["count"] is None else r["count"], md_escape(r["price"]), r["updated"],
                "yes" if r["phrase_in_name"] else ""))
        if not rows:
            lines.append("| | (no results) | | | | | | | |")
        lines.append("")
    if errors:
        lines += ["## Not collected", ""] + ["- %s" % e for e in errors] + [""]
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--country", required=True, help="comma-separated storefront codes, e.g. us,gb,fr")
    p.add_argument("--term", action="append", default=[], help="search phrase (repeatable)")
    p.add_argument("--terms-file", help="one phrase per line, optional 'cc:' prefix")
    p.add_argument("--limit", type=int, default=10, help="results per search (1-200, default 10)")
    p.add_argument("--out", help="Markdown report path (default: stdout)")
    p.add_argument("--json", help="also write the rows as JSON here")
    p.add_argument("--cache", default="build/aso_search", help="per-day answer cache ('' to disable)")
    p.add_argument("--delay", type=float, default=3.2, help="seconds between API calls (default 3.2)")
    args = p.parse_args(argv)
    countries = [c.strip().lower() for c in args.country.split(",") if c.strip()]
    if not countries or any(not re.fullmatch(r"[a-z]{2}", c) for c in countries):
        p.error("--country takes two-letter storefront codes")
    if not 1 <= args.limit <= 200:
        p.error("--limit must be 1-200")
    pairs = parse_terms(args.term, args.terms_file, countries)
    if not pairs:
        p.error("give --term or --terms-file")
    day = dt.date.today().isoformat()
    log = lambda msg: print(msg, file=sys.stderr)  # noqa: E731
    results, errors = search_all(pairs, args.limit, args.cache, args.delay, day, log=log)
    report = render(results, errors, day, args.limit)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(report, encoding="utf-8")
    else:
        print(report)
    if args.json:
        Path(args.json).write_text(json.dumps(
            [{"country": c, "term": t, "screen": screen(r), "results": r} for (c, t), r in results.items()],
            ensure_ascii=False, indent=1), encoding="utf-8")
    summary = "ITUNES_SEARCH %s searches=%d/%d errors=%d" % (
        "ok" if not errors else "partial", len(results), len(pairs), len(errors))
    print(summary, file=sys.stderr)
    for e in errors:
        print("ERR " + e, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
