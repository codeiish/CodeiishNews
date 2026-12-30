"""Chooses the items for one chat and turns them into Telegram messages."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from html import escape

from .models import Category, NewsItem

MAX_AGE = timedelta(hours=48)
MAX_ITEMS = 40
# Telegram's limit is 4096 characters after the tags are removed; counting the tags too stays below it.
MAX_MESSAGE = 4000


@dataclass(frozen=True)
class Page:
    text: str
    items: tuple[NewsItem, ...]


@dataclass(frozen=True)
class Selection:
    items: tuple[NewsItem, ...]
    remaining: int


def select(items: Iterable[NewsItem], already_sent: frozenset[str], now: datetime) -> Selection:
    seen = set(already_sent)
    fresh = []
    for item in sorted(items, key=lambda i: i.published, reverse=True):
        if now - item.published > MAX_AGE or item.published > now + timedelta(hours=1):
            continue
        if seen.isdisjoint(item.keys):
            fresh.append(item)
            seen.update(item.keys)
    return Selection(tuple(fresh[:MAX_ITEMS]), max(0, len(fresh) - MAX_ITEMS))


def render_line(item: NewsItem) -> str:
    return f'• <a href="{escape(item.url)}">{escape(item.title)}</a> — {escape(item.source)}'


def render(items: Iterable[NewsItem]) -> list[Page]:
    """Splits between items, so a link is never cut in half and each page knows what it carries."""
    items = tuple(items)
    pages: list[Page] = []
    text = "📰 <b>خبرهای جدید</b>"
    carried: tuple[NewsItem, ...] = ()
    for category in Category:
        heading = f"\n\n<b>{category.value}</b>"
        for item in (i for i in items if i.category is category):
            addition = f"{heading}\n{render_line(item)}"
            if len(text) + len(addition) > MAX_MESSAGE and carried:
                pages.append(Page(text, carried))
                text, carried = "", ()
                addition = f"<b>{category.value}</b>\n{render_line(item)}"
            text, carried = text + addition, (*carried, item)
            heading = ""
    return [*pages, Page(text, carried)] if carried else pages
