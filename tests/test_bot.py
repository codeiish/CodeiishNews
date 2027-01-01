"""Real aiogram updates go through the real dispatcher; only the calls to Telegram are recorded."""
import asyncio

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import (
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramUnauthorizedError,
)
from aiogram.methods import (
    EditMessageText,
    GetMe,
    SendChatAction,
    SendMessage,
    SetWebhook,
)
from aiogram.types import BotFullInfo, Chat, Message, MessageEntity, Update, User
from aiohttp_socks import ProxyConnectionError

from app import bot as bot_module
from app import telegram
from app.bot import (
    ALL_FAILED,
    HELP,
    NOTHING_NEW,
    NewsDesk,
    make_bot,
    make_router,
    run_bot,
)
from app.checkdesk import CheckDesk
from app.config import Settings
from app.fetcher import FetchResult
from app.store import SentStore
from tests.helpers import NOW, item

NAMES = frozenset({"codeiishnewsbot", "codeiishnews"})


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.sent, self.errors, self.edited, self.edit_errors = [], [], [], []
        self.webhooks, self.webhook_errors = [], []

    async def make_request(self, bot, method, timeout=None):
        if isinstance(method, GetMe):
            if self.errors:
                raise self.errors.pop(0)
            return BotFullInfo.model_construct(id=1, is_bot=True, first_name="n", username="CodeiishNewsBot",
                                               can_read_all_group_messages=False)
        if isinstance(method, SetWebhook):
            if self.webhook_errors:
                raise self.webhook_errors.pop(0)
            self.webhooks.append(method)
        if isinstance(method, (SendChatAction, SetWebhook)):
            return True
        if isinstance(method, EditMessageText):
            if self.edit_errors:
                raise self.edit_errors.pop(0)
            self.edited.append(method)
            return True
        assert isinstance(method, SendMessage)
        if self.errors:
            raise self.errors.pop(0)
        self.sent.append(method)
        return Message(message_id=9, date=NOW, chat=Chat(id=method.chat_id, type="group"))

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        yield b""


class FakeCache:
    def __init__(self, result):
        self.result = result

    async def get(self):
        await asyncio.sleep(0)
        return self.result


class World:
    def __init__(self, tmp_path, result, checks=None):
        self.session, self.cache, self.time = FakeSession(), FakeCache(result), 1000.0
        self.bot = Bot("1:a", session=self.session)
        self.store = SentStore(tmp_path / "n.db")
        self.dispatcher = Dispatcher()
        desk = NewsDesk(self.store, self.cache, lambda: self.time, lambda: NOW)
        self.dispatcher.include_router(make_router(desk, checks or CheckDesk(None, frozenset(), 0), NAMES))

    async def say(self, text, chat_id=-5, kind="supergroup", **extra):
        entities = []
        for word in text.split():
            offset = len(text[:text.index(word)].encode("utf-16-le")) // 2
            if word[0] in "@/":
                kind_of = "mention" if word[0] == "@" else "bot_command"
                entities.append(MessageEntity(type=kind_of, offset=offset, length=len(word)))
        message = Message(message_id=3, date=NOW, chat=Chat(id=chat_id, type=kind), text=text, entities=entities,
                          from_user=User(id=2, is_bot=False, first_name="u"), **extra)
        await self.dispatcher.feed_update(self.bot, Update(update_id=1, message=message))

    @property
    def texts(self):
        return [m.text for m in self.session.sent]


@pytest.fixture
def world(tmp_path):
    return World(tmp_path, FetchResult((item(1), item(2)), ()))


@pytest.mark.parametrize("text", ["@codeiishnews", "بچه‌ها 😀 @CodeiishNewsBot چه خبر", "/news", "/news@CodeiishNewsBot"])
async def test_calling_the_bot_in_a_group_brings_the_news(world, text):
    await world.say(text)
    assert len(world.texts) == 1
    assert "Title 1" in world.texts[0] and "Title 2" in world.texts[0]


@pytest.mark.parametrize("text", ["salam", "@someone_else", "@codeiishnews2", "codeiishnews", "/news@other_bot"])
async def test_other_group_messages_are_ignored(world, text):
    await world.say(text)
    assert world.texts == []


async def test_private_chat_needs_no_mention(world):
    await world.say("salam", chat_id=2, kind="private")
    await world.say("/start", chat_id=2, kind="private")
    assert "Title 1" in world.texts[0] and world.texts[1] == HELP


async def test_second_call_brings_only_what_is_new(world):
    await world.say("@codeiishnews")
    world.time += 60
    await world.say("@codeiishnews")
    world.cache.result = FetchResult((item(1), item(3)), ())
    world.time += 60
    await world.say("@codeiishnews")
    assert world.texts[1] == NOTHING_NEW
    assert "Title 3" in world.texts[2] and "Title 1" not in world.texts[2]


async def test_calls_at_the_same_moment_get_one_answer(world):
    await asyncio.gather(world.say("@codeiishnews"), world.say("@codeiishnews"))
    await world.say("@codeiishnews")
    assert len(world.texts) == 1


async def test_the_rest_comes_at_once_when_the_bot_offered_it(world):
    world.cache.result = FetchResult(tuple(item(n) for n in range(45)), ())
    await world.say("/news")
    assert "5 خبر" in world.texts[-1]
    sent = len(world.texts)
    await world.say("/news")
    assert sum(text.count("•") for text in world.texts[sent:]) == 5


async def test_a_failed_answer_does_not_silence_the_next_call(world):
    world.session.errors = [TelegramNetworkError(method=None, message="down")]
    with pytest.raises(TelegramNetworkError):
        await world.say("/news")
    await world.say("/news")
    assert "Title 1" in world.texts[0]


async def test_failures_are_told(world):
    world.cache.result = FetchResult((), ("a", "b"))
    await world.say("@codeiishnews")
    world.cache.result = FetchResult(tuple(item(n) for n in range(45)), ("a",))
    world.time += 60
    await world.say("@codeiishnews")
    assert world.texts[0] == ALL_FAILED
    assert "5 خبر" in world.texts[-1] and "1 سایت" in world.texts[-1]


async def test_waits_when_telegram_asks_to_slow_down(world, monkeypatch):
    waits = []
    real_sleep = asyncio.sleep

    async def sleep(seconds):
        waits.append(seconds)
        await real_sleep(0)

    monkeypatch.setattr(bot_module.asyncio, "sleep", sleep)
    world.session.errors = [TelegramRetryAfter(method=None, message="slow", retry_after=7)]
    await world.say("@codeiishnews")
    assert 7 in waits and len(world.texts) == 1


async def test_news_that_could_not_be_sent_comes_next_time(world):
    world.session.errors = [TelegramNetworkError(method=None, message="down")]
    with pytest.raises(TelegramNetworkError):
        await world.say("@codeiishnews")
    world.time += 60
    await world.say("@codeiishnews")
    assert "Title 1" in world.texts[0]


async def test_startup_retries_the_network_but_not_a_wrong_token(tmp_path, monkeypatch):
    waits, started = [], []

    async def sleep(seconds):
        waits.append(seconds)

    async def polling(self, bot, **kwargs):
        started.append(kwargs)

    monkeypatch.setattr(bot_module.asyncio, "sleep", sleep)
    monkeypatch.setattr(Dispatcher, "start_polling", polling)
    settings = Settings("1:a", tmp_path / "n.db", NAMES)
    session = FakeSession()
    session.errors = [TelegramNetworkError(method=None, message="down"), ProxyConnectionError(1, "proxy is off")]
    await run_bot(Bot("1:a", session=session), settings)
    assert waits == [telegram.RETRY_SECONDS, telegram.RETRY_SECONDS * 2] and started
    session.errors = [TelegramUnauthorizedError(method=None, message="Unauthorized")]
    with pytest.raises(TelegramUnauthorizedError):
        await run_bot(Bot("1:a", session=session), settings)


def test_proxy_is_used_only_when_set(tmp_path):
    with_proxy = make_bot(Settings("1:a", tmp_path / "n.db", proxy="socks5://127.0.0.1:1080"))
    assert with_proxy.session.proxy == "socks5://127.0.0.1:1080"
    assert make_bot(Settings("1:a", tmp_path / "n.db")).session.proxy is None
