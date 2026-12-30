import pytest

from app.models import Category
from app.relevance import categorize, is_relevant


@pytest.mark.parametrize("title", [
    "A 26-year-old glibc bug that gives you root", "Rust 2.0 released", "C++ 29 is done", "Node.js 26 is here",
    "Meta's AI chief spoke", "گیت‌هاب از قابلیت جدیدی رونمایی کرد", "ابزار جدید برای برنامه‌نویسان",
])
def test_software_news_is_kept(title):
    assert is_relevant(title)


@pytest.mark.parametrize("title", [
    "The Beats Powerbeats Pro 2 are $80 off", "Why we trust the grid", "Europe's Electricity, Live",
    "She said it will rain", "قیمت خودرو امروز",
])
def test_other_news_is_dropped(title):
    assert not is_relevant(title)


@pytest.mark.parametrize("title, default, expected", [
    ("Hackers exploit AI agent", Category.DEV, Category.SECURITY),
    ("OpenAI ships a model", Category.TECH, Category.AI),
    ("Python 3.15 is out", Category.TECH, Category.DEV),
    ("niri v26.12 released", Category.DEV, Category.DEV),
    ("BeanDeck: a Z80 cyber deck", Category.DEV, Category.DEV),
    ("Cyberattack hits a bank", Category.TECH, Category.SECURITY),
    ("Quarterly results", Category.TECH, Category.TECH),
])
def test_category(title, default, expected):
    assert categorize(title, default) is expected
