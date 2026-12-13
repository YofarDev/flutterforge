"""Public Play search fixtures. No network."""
import importlib.util
from pathlib import Path
from urllib.error import HTTPError

SCRIPT = Path(__file__).resolve().parents[1] / ".agents/skills/play-store-aso/scripts/play_search.py"
spec = importlib.util.spec_from_file_location("play_search", SCRIPT)
play = importlib.util.module_from_spec(spec)
spec.loader.exec_module(play)

PAGE = """
<a href="/store/apps/details?id=com.test.app&amp;hl=fr"><span>A &amp; B</span><span>Seller</span></a>
<a href="/store/apps/details?id=com.test.app">Same</a>
<a href="https://other.example/store/apps/details?id=com.other">External</a>
<a href="/store/apps/details?id=com.test.second">Other</a>
"""


def test_search_localizes_deduplicates_and_caches(tmp_path):
    calls = []

    def search(country, limit):
        return play.snapshot(["créer", "créer"], country, "fr", "2026-12-13", tmp_path, limit,
                             fetcher=lambda url: calls.append(url) or PAGE)

    r = search("FR", 1)
    assert len(r["queries"][0]["cards"]) == 1
    assert "cr%C3%A9er" in calls[0] and "gl=FR&hl=fr" in calls[0]
    assert "A & B · Seller" in play.markdown(r)
    cards = search("FR", 10)["queries"][0]["cards"]
    assert [c["package"] for c in cards] == ["com.test.app", "com.test.second"]
    assert "gl=FR&hl=fr" in cards[0]["url"]
    search("CA", 1)
    assert len(calls) == 2


def test_partial_results_stop_at_rate_limit(tmp_path):
    calls = []

    def fetch(url):
        calls.append(url)
        if len(calls) == 3:
            raise HTTPError(url, 429, "busy", {}, None)
        return PAGE if len(calls) == 1 else "<html>Consent</html>"

    r = play.snapshot(["a", "b", "c", "d"], "US", "en", "2026-12-13", tmp_path, 10, fetch, lambda _: None)
    assert len(calls) == 3 and len(r["queries"]) == 1
    assert "no readable cards" in r["errors"][0] and "429" in play.markdown(r)
