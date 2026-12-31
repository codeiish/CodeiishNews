"""Finds the news somebody wants checked: the quoted part, the message replied to, or their own words."""
import re
from dataclasses import dataclass

from aiogram.types import Message

# Shorter than this is small talk ("what's new?"), which brings the news instead of a paid check.
MIN_WORDS = 5
# Somebody who replies to a text and calls the bot means that text, even if it is a short headline.
MIN_WORDS_POINTED_AT = 3
MAX_CLAIM = 1500


@dataclass(frozen=True)
class Claim:
    news: str
    # What the person wrote themselves while pointing at the news.
    question: str = ""


def text_of(message: Message | None) -> str:
    return (message.text or message.caption or "").strip() if message else ""


def without_names(text: str, names: frozenset[str]) -> str:
    pattern = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    return " ".join(re.sub(rf"@(?:{pattern})(?!\w)", " ", text, flags=re.IGNORECASE).split())


def pointed_at(message: Message, names: frozenset[str]) -> str:
    """What the message refers to. The bot's own digest only counts when one headline of it is quoted."""
    if message.quote:
        return message.quote.text.strip()
    replied = message.reply_to_message
    author = replied.from_user if replied else None
    if author and (author.username or "").lower() in names:
        return ""
    return text_of(replied)


def find_claim(message: Message, words: str, names: frozenset[str]) -> Claim | None:
    """Keeps both texts when there are two: "is this true?" and the news it was said about."""
    pointed, own = pointed_at(message, names)[:MAX_CLAIM], without_names(words, names)[:MAX_CLAIM]
    if pointed:
        return Claim(pointed, own)
    return Claim(own) if own else None


def implied_claim(message: Message, names: frozenset[str]) -> Claim | None:
    claim = find_claim(message, text_of(message), names)
    if claim is None:
        return None
    needed = MIN_WORDS_POINTED_AT if pointed_at(message, names) else MIN_WORDS
    return claim if len(claim.news.split()) >= needed else None
