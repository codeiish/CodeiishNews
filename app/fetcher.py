"""Downloads every source at the same time; a slow or broken site never holds up the others."""
import asyncio
import calendar
import html
import io
import json
import logging
import re
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

import aiohttp
import feedparser

from .models import NewsItem
from .relevance import categorize, is_relevant
from .sources import HN_MIN_POINTS, SOURCES, Source

log = logging.getLogger(__name__)
TIMEOUT = aiohttp.ClientTimeout(total=8)
ATTEMPTS = 2
MAX_BYTES = 5 * 1024 * 1024
MAX_TITLE = 200
CACHE_SECONDS = 300
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; NewsDigestBot/1.0)"}
TAGS = re.compile(r"<[^>]+>")


class SourceError(Exception):
    pass


@dataclass(frozen=True)
class FetchResult:
    items: tuple[NewsItem, ...]
    failed: tuple[str, ...]


def clean_title(raw: str, is_html: bool = False) -> str:
    """Only strips tags from real HTML: in plain text "optional<T>" is part of the headline."""
    text = " ".join((html.unescape(TAGS.sub("", raw)) if is_html else raw).split())
    return text if len(text) <= MAX_TITLE else text[:MAX_TITLE - 1].rstrip() + "…"


def make_item(source: Source, title: str, url: str, timestamp: float) -> NewsItem | None:
    try:
        published = datetime.fromtimestamp(timestamp, UTC)
        is_web_link = urlsplit(url).scheme in ("http", "https")
    except (ValueError, OverflowError, OSError) as exc:
        log.info("%s: skipping a broken entry: %r", source.name, exc)
        return None
    if not title or not is_web_link:
        return None
    if source.filtered and not is_relevant(title):
        return None
    return NewsItem(title, url, source.name, categorize(title, source.category), published)


def parse_feed(source: Source, body: bytes) -> list[NewsItem]:
    feed = feedparser.parse(io.BytesIO(body))  # given bytes, it would first try them as a file name
    if not feed.entries:
        raise SourceError("no entries in the feed")
    items = []
    for entry in feed.entries:
        when = entry.get("published_parsed") or entry.get("updated_parsed")
        if when:
            is_html = entry.get("title_detail", {}).get("type") != "text/plain"
            title = clean_title(entry.get("title", ""), is_html)
            items.append(make_item(source, title, entry.get("link", ""), calendar.timegm(when)))
    return [item for item in items if item]


def parse_hackernews(source: Source, body: bytes) -> list[NewsItem]:
    try:
        hits = json.loads(body)["hits"]
        items = [
            make_item(source, clean_title(hit.get("title") or ""),
                      hit.get("url") or f"https://news.ycombinator.com/item?id={hit['objectID']}",
                      hit["created_at_i"])
            for hit in hits if (hit.get("points") or 0) >= HN_MIN_POINTS
        ]
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise SourceError(f"unexpected answer: {exc!r}") from exc
    return [item for item in items if item]


PARSERS = {"feed": parse_feed, "hackernews": parse_hackernews}


async def download(session: aiohttp.ClientSession, url: str) -> bytes:
    async with session.get(url) as response:
        response.raise_for_status()
        chunks, size = [], 0
        async for chunk in response.content.iter_chunked(65536):
            size += len(chunk)
            if size > MAX_BYTES:
                raise SourceError("the answer is too large")
            chunks.append(chunk)
        return b"".join(chunks)


async def fetch_source(session: aiohttp.ClientSession, source: Source) -> list[NewsItem] | None:
    """None means the source failed, which is different from having nothing to say."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            body = await download(session, source.url)
            return await asyncio.to_thread(PARSERS[source.kind], source, body)
        except (TimeoutError, aiohttp.ClientError, SourceError) as exc:
            log.warning("%s failed (attempt %s of %s): %r", source.name, attempt, ATTEMPTS, exc)
        except Exception:
            log.exception("%s failed in an unexpected way", source.name)
            return None
    return None


async def fetch_all(sources: Sequence[Source] = SOURCES) -> FetchResult:
    async with aiohttp.ClientSession(timeout=TIMEOUT, headers=HEADERS) as session:
        answers = await asyncio.gather(*(fetch_source(session, source) for source in sources))
    return FetchResult(
        items=tuple(item for answer in answers if answer for item in answer),
        failed=tuple(source.name for source, answer in zip(sources, answers) if answer is None),
    )


class NewsCache:
    """Shares one download between groups that ask within a few minutes of each other."""

    def __init__(self, fetch=fetch_all, clock: Callable[[], float] = time.monotonic) -> None:
        self._fetch = fetch
        self._clock = clock
        self._lock = asyncio.Lock()
        self._result: FetchResult | None = None
        self._fetched_at = 0.0

    async def get(self) -> FetchResult:
        async with self._lock:
            if self._result is None or self._clock() - self._fetched_at > CACHE_SECONDS:
                result = await self._fetch()
                if not result.items:
                    return result
                self._result, self._fetched_at = result, self._clock()
            return self._result
