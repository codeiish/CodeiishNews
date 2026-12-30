"""Where the news comes from. To add a site, add a line with its RSS or Atom address."""
from dataclasses import dataclass

from .models import Category


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    category: Category = Category.DEV
    # General sites also write about phones, cars and politics: keep only titles about software.
    filtered: bool = False
    kind: str = "feed"


HN_MIN_POINTS = 100

SOURCES: tuple[Source, ...] = (
    Source("Hacker News", "https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=50",
           filtered=True, kind="hackernews"),
    Source("Lobsters", "https://lobste.rs/rss"),
    Source("GitHub Blog", "https://github.blog/feed/"),
    Source("GitHub Changelog", "https://github.blog/changelog/feed/"),
    Source("InfoQ", "https://feed.infoq.com/"),
    Source("The New Stack", "https://thenewstack.io/feed/"),
    Source("Stack Overflow", "https://stackoverflow.blog/feed/"),
    Source("JetBrains", "https://blog.jetbrains.com/feed/"),
    Source("Python", "https://blog.python.org/feeds/posts/default"),
    Source("Node.js", "https://nodejs.org/en/feed/blog.xml"),
    Source("Laravel News", "https://laravel-news.com/feed"),
    Source("OpenAI", "https://openai.com/news/rss.xml", Category.AI),
    Source("BleepingComputer", "https://www.bleepingcomputer.com/feed/", Category.SECURITY),
    Source("The Register", "https://www.theregister.com/software/headlines.atom"),
    Source("Phoronix", "https://www.phoronix.com/rss.php"),
    Source("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab", Category.TECH, filtered=True),
    Source("TechCrunch", "https://techcrunch.com/feed/", Category.TECH, filtered=True),
    Source("The Verge", "https://www.theverge.com/rss/index.xml", Category.TECH, filtered=True),
    Source("زومیت", "https://www.zoomit.ir/feed/", Category.TECH, filtered=True),
    Source("دیجیاتو", "https://digiato.com/feed", Category.TECH, filtered=True),
)
