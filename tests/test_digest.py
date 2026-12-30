import re

from app.digest import MAX_ITEMS, MAX_MESSAGE, render, select
from app.models import Category
from tests.helpers import NOW, item


def test_old_future_and_sent_items_are_left_out():
    items = [item(1, 1), item(2, 60), item(3, -5), item(4, 2)]
    assert [i.title for i in select(items, frozenset({item(4).keys[0]}), NOW).items] == ["Title 1"]


def test_same_address_or_same_title_counts_once():
    items = [item(1, 1, "Big news!", "https://www.a.com/x/?utm_source=rss#top"), item(2, 2, "Other", "http://a.com/x"),
             item(3, 3, "big NEWS", "https://b.com/y")]
    assert len(select(items, frozenset(), NOW).items) == 1


def test_different_query_is_a_different_page():
    items = [item(1, 1, url="https://a.com/item?id=1"), item(2, 1, url="https://a.com/item?id=2")]
    assert len(select(items, frozenset(), NOW).items) == 2


def test_newest_come_first_and_the_rest_is_counted():
    result = select([item(n, 1 + n / 10) for n in range(MAX_ITEMS + 5)], frozenset(), NOW)
    assert (len(result.items), result.remaining, result.items[0].title) == (MAX_ITEMS, 5, "Title 0")


def test_titles_and_links_are_escaped():
    text = render([item(title="<b>x</b> & y", url='https://a.com/?a=1&b="2')])[0].text
    assert "&lt;b&gt;x&lt;/b&gt; &amp; y" in text
    assert 'href="https://a.com/?a=1&amp;b=&quot;2"' in text


def test_long_digest_is_split_between_items_and_loses_nothing():
    items = [item(n, title=f"{n} " + "x" * 180, category=list(Category)[n % 4]) for n in range(60)]
    pages = render(items)
    assert len(pages) > 1
    assert {i for page in pages for i in page.items} == set(items)
    for page in pages:
        assert len(page.text) <= MAX_MESSAGE
        assert page.text.count("<a ") == page.text.count("</a>") == len(page.items)
        assert not re.search(r"<b>[^<]*</b>\s*$", page.text), "a heading is left alone at the end"


def test_nothing_gives_no_page():
    assert render([]) == []
