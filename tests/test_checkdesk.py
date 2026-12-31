import asyncio
from datetime import timedelta

import pytest
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramNetworkError,
    TelegramRetryAfter,
)
from aiogram.types import Chat, Message, TextQuote, User

from app import checkdesk as desk_module
from app.checkdesk import CheckDesk, render_report
from app.claims import Claim
from app.factcheck import CheckFailed, CheckNotSetUp, Page, Report, Verdict
from app.fetcher import FetchResult
from tests.helpers import NOW, item
from tests.test_bot import World

NEWS = "Anthropic says that Grok was trained on Claude"
REPORT = Report(Verdict.TRUE, "بله <درسته>", "خلاصه", (Page("NYT & co", "https://nyt.com/?a=1&b=2"),))


class FakeChecker:
    def __init__(self):
        self.claims, self.result = [], REPORT

    async def check(self, claim, now):
        self.claims.append(claim)
        await asyncio.sleep(0)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


class CheckWorld(World):
    def __init__(self, tmp_path, limit=5, allowed=(-5, 2)):
        self.checker, self.day = FakeChecker(), NOW
        checks = CheckDesk(self.checker, frozenset(allowed), limit, lambda: self.day)
        super().__init__(tmp_path, FetchResult((item(1),), ()), checks)

    @property
    def answers(self):
        return [m.text for m in self.session.edited]


@pytest.fixture
def world(tmp_path):
    return CheckWorld(tmp_path)


def message(text, username="someone", is_bot=False):
    return Message(message_id=1, date=NOW, chat=Chat(id=-5, type="supergroup"), text=text,
                   from_user=User(id=8, is_bot=is_bot, first_name="a", username=username))


async def test_replying_to_news_with_a_mention_checks_it(world):
    await world.say("@codeiishnews درسته؟", reply_to_message=message(NEWS))
    assert world.checker.claims == [Claim(NEWS, "درسته؟")]
    assert world.texts == [desk_module.CHECKING]
    assert "✅" in world.answers[0] and "بله &lt;درسته&gt;" in world.answers[0]
    assert 'href="https://nyt.com/?a=1&amp;b=2">NYT &amp; co</a>' in world.answers[0]


@pytest.mark.parametrize("text", [f"@codeiishnews {NEWS}", f"{NEWS} @CodeiishNewsBot", f"/check {NEWS}",
                                  f"/check@CodeiishNewsBot @codeiishnews {NEWS}"])
async def test_news_can_be_written_with_the_call(world, text):
    await world.say(text)
    assert world.checker.claims == [Claim(NEWS)]


async def test_private_chat_needs_no_mention(world):
    await world.say(NEWS, chat_id=2, kind="private")
    assert world.checker.claims == [Claim(NEWS)]


async def test_one_quoted_headline_of_the_digest_is_checked_but_not_the_whole_digest(world):
    digest = message("many words " * 9, "CodeiishNewsBot", is_bot=True)
    await world.say("/check", reply_to_message=digest)
    assert world.texts == [desk_module.NO_CLAIM]
    await world.say("@codeiishnews", reply_to_message=digest, quote=TextQuote(text=NEWS, position=0))
    assert world.checker.claims == [Claim(NEWS)]


@pytest.mark.parametrize("text", ["@codeiishnews", "بچه‌ها @codeiishnews چه خبر", "/news"])
async def test_short_calls_still_bring_the_news(world, text):
    await world.say(text)
    assert world.checker.claims == [] and "Title 1" in world.texts[0]


@pytest.mark.parametrize("text, question", [
    ("/check درسته؟", "درسته؟"), ("@codeiishnews لطفا ببین این خبر واقعا درسته", "لطفا ببین این خبر واقعا درسته")])
async def test_a_short_headline_is_not_lost_behind_the_question(world, text, question):
    await world.say(text, reply_to_message=message("OpenAI bought Chrome"))
    assert world.checker.claims == [Claim("OpenAI bought Chrome", question)]


async def test_ordinary_group_talk_is_never_checked(world):
    await world.say(NEWS, reply_to_message=message(NEWS))
    assert world.checker.claims == [] and world.texts == []


async def test_strangers_cannot_spend_the_credit(tmp_path):
    world = CheckWorld(tmp_path, allowed=())
    await world.say(f"/check {NEWS}")
    await world.say(f"@codeiishnews {NEWS}")
    assert world.checker.claims == []
    assert "-5" in world.texts[0] and "Title 1" in world.texts[1]


async def test_without_a_key_check_says_so(tmp_path):
    world = World(tmp_path, FetchResult((item(1),), ()))
    await world.say(f"/check {NEWS}")
    assert world.texts == [desk_module.NOT_SET_UP]


async def test_daily_limit_counts_failures_and_starts_again_next_day(tmp_path):
    world = CheckWorld(tmp_path, limit=1)
    world.checker.result = CheckFailed("x")
    await world.say(f"/check {NEWS}")
    await world.say(f"/check {NEWS}")
    assert world.answers == [desk_module.FAILED] and world.texts[-1] == desk_module.LIMIT_REACHED
    world.day += timedelta(days=1)
    await world.say(f"/check {NEWS}")
    assert len(world.checker.claims) == 2


async def test_two_checks_at_once_in_one_group(world):
    await asyncio.gather(world.say(f"/check {NEWS}"), world.say(f"/check {NEWS}"))
    assert len(world.checker.claims) == 1 and desk_module.BUSY in world.texts
    await world.say(f"/check {NEWS}")
    assert len(world.checker.claims) == 2


@pytest.mark.parametrize("result, expected", [
    (CheckNotSetUp(), desk_module.NOT_SET_UP), (RuntimeError("bug"), desk_module.FAILED),
    (Report(Verdict.NOT_A_CLAIM, "", "", ()), desk_module.NOT_NEWS)])
async def test_other_endings_replace_the_waiting_note(world, result, expected):
    world.checker.result = result
    await world.say(f"/check {NEWS}")
    assert world.answers == [expected]


async def test_answer_arrives_even_if_the_waiting_note_was_deleted(world):
    world.session.edit_errors = [TelegramBadRequest(method=None, message="message to edit not found")]
    await world.say(f"/check {NEWS}")
    assert "✅" in world.texts[-1]


async def test_a_paid_answer_survives_a_bad_connection(world, monkeypatch):
    waits, real_sleep = [], asyncio.sleep

    async def sleep(seconds):
        waits.append(seconds)
        await real_sleep(0)

    monkeypatch.setattr(desk_module.asyncio, "sleep", sleep)
    world.session.edit_errors = [TelegramNetworkError(method=None, message="down"),
                                 TelegramRetryAfter(method=None, message="slow", retry_after=9)]
    await world.say(f"/check {NEWS}")
    assert "✅" in world.answers[0] and 9 in waits
    world.session.edit_errors = [TelegramNetworkError(method=None, message="down"),
                                 TelegramBadRequest(method=None, message="message is not modified")]
    sent = len(world.texts)
    await world.say(f"/check {NEWS}")
    assert world.texts[sent:] == [desk_module.CHECKING]


def test_only_sources_can_hold_links():
    text = render_report(Report(Verdict.TRUE, "go to evil.com @thief", "see https://evil.com/x now", REPORT.sources))
    assert "evil.com" not in text and "@" not in text and "https://nyt.com" in text


def test_longest_report_fits_in_one_message():
    pages = tuple(Page("t" * 500, f"https://a.com/{n}") for n in range(5))
    text = render_report(Report(Verdict.PARTLY, "h" * 999, "s" * 9999, pages))
    assert len(text) < 4096 and "…" in text


def test_every_real_verdict_has_a_label():
    assert set(desk_module.LABELS) == set(Verdict) - {Verdict.NOT_A_CLAIM}
