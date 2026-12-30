import re
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from urllib.parse import parse_qsl, urlencode, urlsplit

TRACKING = re.compile(r"^(utm_.*|ref|source|fbclid|gclid)$", re.IGNORECASE)

TITLE_KEY = "t:"


class Category(Enum):
    DEV = "👨‍💻 برنامه‌نویسی"
    AI = "🤖 هوش مصنوعی"
    SECURITY = "🔐 امنیت"
    TECH = "📱 تکنولوژی"


@dataclass(frozen=True)
class NewsItem:
    title: str
    url: str
    source: str
    category: Category
    published: datetime

    @property
    def keys(self) -> tuple[str, ...]:
        """Two items are the same news when either their address or their title matches."""
        title = normal_title(self.title)
        return (f"u:{canonical_url(self.url)}", *((f"{TITLE_KEY}{title}",) if title else ()))


def canonical_url(url: str) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if not TRACKING.match(k)])
    return f"{host}{parts.path.rstrip('/')}" + (f"?{query}" if query else "")


def normal_title(title: str) -> str:
    return " ".join(re.findall(r"\w+", title.lower()))
