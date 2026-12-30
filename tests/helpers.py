from datetime import UTC, datetime, timedelta

from app.models import Category, NewsItem

NOW = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)


def item(n=1, hours=1.0, title=None, url=None, category=Category.DEV, source="Site"):
    return NewsItem(title or f"Title {n}", url or f"https://site.com/{n}", source, category,
                    NOW - timedelta(hours=hours))
