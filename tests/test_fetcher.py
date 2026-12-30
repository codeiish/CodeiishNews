import json

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer

from app import fetcher
from app.fetcher import (
    FetchResult,
    NewsCache,
    SourceError,
    clean_title,
    fetch_all,
    parse_feed,
    parse_hackernews,
)
from app.models import Category
from app.sources import SOURCES, Source
from tests.helpers import item

RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>
<item><title>Python &amp;amp; &lt;b&gt;Rust&lt;/b&gt;</title><link>https://a.com/1</link>
<pubDate>Wed, 30 Dec 2026 10:00:00 +0330</pubDate></item>
<item><title>Cheap headphones</title><link>https://a.com/2</link><pubDate>Wed, 30 Dec 2026 10:00:00 GMT</pubDate></item>
<item><title>Python without date</title><link>https://a.com/3</link></item>
<item><title>Python bad link</title><link>javascript:alert(1)</link><pubDate>Wed, 30 Dec 2026 10:00:00 GMT</pubDate></item>
</channel></rss>"""


def test_feed_is_parsed_filtered_and_in_utc():
    items = parse_feed(Source("A", "", Category.TECH, filtered=True), RSS)
    assert [(i.title, i.url) for i in items] == [("Python & Rust", "https://a.com/1")]
    assert items[0].published.isoformat() == "2026-12-30T06:30:00+00:00"


def test_unfiltered_source_keeps_everything_with_a_date_and_a_web_link():
    assert len(parse_feed(Source("A", ""), RSS)) == 2


def test_page_that_is_not_a_feed_counts_as_failure():
    with pytest.raises(SourceError):
        parse_feed(Source("A", ""), b"<html>blocked</html>")


def test_one_broken_entry_does_not_lose_the_rest():
    body = RSS.replace(b"https://a.com/2", b"http://[bad")
    assert [i.url for i in parse_feed(Source("A", ""), body)] == ["https://a.com/1"]
    hits = [{"title": "Rust a", "url": "http://[bad", "objectID": "1", "points": 200, "created_at_i": 1},
            {"title": "Rust b", "url": "https://b.com", "objectID": "2", "points": 200, "created_at_i": 10 ** 20},
            {"title": "optional<T> & Rust", "url": "https://c.com", "objectID": "3", "points": 200, "created_at_i": 1}]
    items = parse_hackernews(Source("HN", ""), json.dumps({"hits": hits}).encode())
    assert [i.title for i in items] == ["optional<T> & Rust"]


def test_an_answer_is_never_opened_as_a_file(tmp_path):
    path = tmp_path / "feed.xml"
    path.write_bytes(RSS)
    with pytest.raises(SourceError):
        parse_feed(Source("A", ""), str(path).encode())


def test_long_title_is_shortened():
    assert len(clean_title("a" * 500)) == 200


def test_hackernews_needs_points_and_links_text_posts_to_the_discussion():
    hits = [
        {"title": "Ask HN: Rust?", "url": None, "objectID": "7", "points": 300, "created_at_i": 1},
        {"title": "Rust low", "url": "https://b.com", "objectID": "8", "points": 5, "created_at_i": 1},
    ]
    items = parse_hackernews(Source("HN", ""), json.dumps({"hits": hits}).encode())
    assert [i.url for i in items] == ["https://news.ycombinator.com/item?id=7"]


@pytest.mark.parametrize("body", [b"nope", b"{}", b'{"hits": [{"points": 200}]}', b"[]"])
def test_broken_hackernews_answer_counts_as_failure(body):
    with pytest.raises(SourceError):
        parse_hackernews(Source("HN", ""), body)


async def test_one_broken_site_does_not_stop_the_others(monkeypatch):
    monkeypatch.setattr(fetcher, "MAX_BYTES", 5000)

    async def ok(request):
        return web.Response(body=RSS)

    async def error(request):
        return web.Response(status=503)

    async def huge(request):
        return web.Response(body=b"x" * 9000)

    app = web.Application()
    app.add_routes([web.get("/ok", ok), web.get("/error", error), web.get("/huge", huge)])
    async with TestServer(app) as server:
        sources = [Source(name, str(server.make_url(f"/{name}"))) for name in ("ok", "error", "huge")]
        result = await fetch_all([*sources, Source("dead", "http://127.0.0.1:1/")])
    assert len(result.items) == 2
    assert result.failed == ("error", "huge", "dead")


async def test_a_site_that_stumbles_once_is_asked_again():
    calls = []

    async def flaky(request):
        calls.append(1)
        return web.Response(status=503) if len(calls) == 1 else web.Response(body=RSS)

    app = web.Application()
    app.add_routes([web.get("/", flaky)])
    async with TestServer(app) as server:
        result = await fetch_all([Source("flaky", str(server.make_url("/")))])
    assert (len(result.items), result.failed) == (2, ())


async def test_cache_downloads_again_only_when_old():
    calls, clock = [], [1000.0]

    async def fetch():
        calls.append(1)
        return FetchResult((item(),), ())

    cache = NewsCache(fetch, lambda: clock[0])
    await cache.get(), await cache.get()
    assert len(calls) == 1
    clock[0] += 301
    await cache.get()
    assert len(calls) == 2


async def test_total_failure_is_not_cached():
    answers = [FetchResult((), ("a",)), FetchResult((item(),), ())]

    async def fetch():
        return answers.pop(0)

    cache = NewsCache(fetch, lambda: 1000.0)
    assert not (await cache.get()).items
    assert (await cache.get()).items


def test_source_list_is_sane():
    assert len({s.name for s in SOURCES}) == len(SOURCES)
    assert all(s.url.startswith("https://") and s.kind in fetcher.PARSERS for s in SOURCES)
