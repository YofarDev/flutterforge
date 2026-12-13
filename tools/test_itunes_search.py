"""Unit tests for .agents/skills/app-store-aso/scripts/itunes_search.py (no network)."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "itunes_search", ROOT / ".agents/skills/app-store-aso/scripts/itunes_search.py")
its = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(its)


def app(name, count, rating=4.5):
    return {"wrapperType": "software", "trackName": name, "sellerName": "S", "primaryGenreName": "Games",
            "averageUserRating": rating, "userRatingCount": count, "formattedPrice": "Free",
            "currentVersionReleaseDate": "2026-11-01T08:00:00Z", "trackId": 1, "trackViewUrl": "https://x"}


def test_url_has_no_lang_and_encodes_term():
    url = its.build_url("créer une bd", "fr", 10)
    assert "lang=" not in url and "country=fr" in url and "entity=software" in url
    assert "term=cr%C3%A9er+une+bd" in url


def test_screen_verdicts():
    rows = [its.row(app("Comic Maker %d" % i, 100), "comic maker") for i in range(10)]
    s = its.screen(rows)
    assert (s["few"], s["many"], s["phrase"]) == (10, 0, 10)
    assert s["verdict"].startswith("winnable")
    rows = [its.row(app("Big %d" % i, 50_000), "comic maker") for i in range(4)] + rows[:6]
    assert its.screen(rows)["verdict"].startswith("crowded")
    assert its.screen([])["verdict"] == "no results"


def test_phrase_in_name_is_case_and_space_insensitive():
    assert its.row(app("COMIC  maker Pro", 1), "Comic Maker")["phrase_in_name"]
    assert not its.row(app("Comics Make", 1), "comic maker")["phrase_in_name"]


def test_parse_terms_file(tmp_path):
    f = tmp_path / "t.txt"
    f.write_text("# intents\ncomic maker\nfr:créer une bd\n\ncomic maker\n", encoding="utf-8")
    pairs = its.parse_terms(["meme"], str(f), ["us", "gb"])
    assert pairs == [("us", "meme"), ("gb", "meme"), ("us", "comic maker"), ("gb", "comic maker"),
                     ("fr", "créer une bd")]


def test_search_throttles_caches_and_stops_on_rate_limit(tmp_path):
    calls, sleeps = [], []

    def fetcher(url):
        calls.append(url)
        if "term=c" in url:
            raise its.RateLimited("429")
        return {"results": [app("A", 10), {"wrapperType": "track", "trackName": "song"}]}

    pairs = [("us", "a"), ("us", "b"), ("us", "c"), ("us", "d")]
    res, errors = its.search_all(pairs, 10, str(tmp_path), 3.2, "2026-12-09",
                                 fetcher=fetcher, sleep=sleeps.append, log=lambda m: None)
    assert list(res) == [("us", "a"), ("us", "b")]           # stopped at c, d never asked
    assert len(res[("us", "a")]) == 1                          # non-software rows dropped
    assert sleeps == [3.2, 3.2, 60]                            # spacing, then one 60 s wait
    assert errors and "stopped" in errors[0]
    calls.clear()
    res, errors = its.search_all(pairs[:2], 10, str(tmp_path), 3.2, "2026-12-09",
                                 fetcher=fetcher, sleep=sleeps.append, log=lambda m: None)
    assert not calls and len(res) == 2 and not errors        # served from the day cache


def test_render_has_screen_and_warning():
    res = {("us", "comic maker"): [its.row(app("Comic | Maker", 20), "comic maker")]}
    md = its.render(res, ["us 'x': boom"], "2026-12-09", 10)
    assert "never write \"ranks #n\"" in md
    assert "| us | comic maker | 1 | 1 | 0 | 0 |" in md       # "Comic | Maker" does not hold the exact phrase
    assert "Comic \\| Maker" in md and "## Not collected" in md


def test_unknown_counts_are_not_zero():
    missing = its.row({"trackName": "Unknown"}, "term")
    zero = its.row(app("Zero", 0), "term")
    rows = [missing] + [zero] * 9
    stats = its.screen(rows)
    assert stats["few"] == 9 and stats["unknown"] == 1
    assert "insufficient data" in stats["verdict"]
    assert missing["rating"] is None and missing["count"] is None
    assert "| — | — |" in its.render({("us", "term"): rows}, [], "2026-12-13", 10)
