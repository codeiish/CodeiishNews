import asyncio

import aiohttp
import pytest
from aiogram import Dispatcher
from aiogram.exceptions import (
    ClientDecodeError,
    TelegramBadRequest,
    TelegramNetworkError,
    TelegramNotFound,
    TelegramRetryAfter,
    TelegramUnauthorizedError,
)
from aiohttp.test_utils import unused_port

from app import bot as bot_module
from app import telegram
from app.bot import run_bot
from app.config import Settings
from app.fetcher import FetchResult
from app.webhook import HEALTH_PATH, PATH, make_secret, serve
from tests.helpers import item
from tests.test_bot import World

UPDATE = {"update_id": 1, "message": {
    "message_id": 3, "date": 1, "chat": {"id": -5, "type": "supergroup", "title": "g"}, "text": "@codeiishnews",
    "from": {"id": 2, "is_bot": False, "first_name": "u"},
    "entities": [{"type": "mention", "offset": 0, "length": 13}]}}


class Site:
    """The bot behind a real local port, looked at from outside the way Render and Telegram do."""

    def __init__(self, world):
        self.world, self.port = world, unused_port()
        self.base = f"http://127.0.0.1:{self.port}"

    async def run(self, visit, prepare=None):
        async def ready():
            pass

        await asyncio.wait_for(serve(self.world.bot, self.world.dispatcher, "https://x.onrender.com", self.port,
                                     prepare or ready, until=visit), 10)

    async def health(self):
        async with aiohttp.ClientSession() as http, http.get(self.base + HEALTH_PATH) as answer:
            return answer.status

    async def deliver(self, secret=None):
        headers = {"X-Telegram-Bot-Api-Secret-Token": secret or make_secret("1:a")}
        async with (aiohttp.ClientSession() as http,
                    http.post(self.base + PATH, json=UPDATE, headers=headers) as answer):
            return answer.status


async def eventually(condition):
    for _ in range(200):
        if condition():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("it never happened")


@pytest.fixture
def site(tmp_path):
    return Site(World(tmp_path, FetchResult((item(1),), ())))


async def test_only_telegram_can_deliver_a_message(site):
    world = site.world

    async def visit():
        await eventually(lambda: world.session.webhooks)
        assert [await site.health(), await site.deliver("wrong"), await site.deliver()] == [200, 401, 200]
        await eventually(lambda: world.texts)

    await site.run(visit)
    assert len(world.texts) == 1 and "Title 1" in world.texts[0]
    assert world.session.webhooks[0].url == "https://x.onrender.com/telegram"
    assert world.session.webhooks[0].secret_token == make_secret("1:a")


async def test_render_gets_an_answer_while_telegram_is_out_of_reach(site):
    reachable = asyncio.Event()

    async def visit():
        assert await site.health() == 200
        # Telegram sends a refused message again later, so nothing is lost.
        assert await site.deliver() == 503
        reachable.set()
        await eventually(lambda: site.world.session.webhooks)
        assert await site.deliver() == 200
        await eventually(lambda: site.world.texts)

    await site.run(visit, prepare=reachable.wait)


async def test_failing_to_register_the_webhook_does_not_stop_the_bot(site, monkeypatch):
    monkeypatch.setattr(telegram, "RETRY_SECONDS", 0.01)
    site.world.session.webhook_errors = [
        TelegramNetworkError(method=None, message="down"),
        ClientDecodeError("not json", ValueError("x"), "<html>"),
        TelegramRetryAfter(method=None, message="slow", retry_after=0),
        TelegramBadRequest(method=None, message="bad webhook: failed to resolve host")]

    async def visit():
        await eventually(lambda: site.world.session.webhooks)
        assert await site.deliver() == 200
        await eventually(lambda: site.world.texts)

    await site.run(visit)
    assert site.world.session.webhook_errors == []


@pytest.mark.parametrize("error", [TelegramUnauthorizedError, TelegramNotFound])
async def test_wrong_token_still_ends_the_program(site, error):
    async def call():
        raise error(method=None, message="wrong token")

    async def prepare():
        await telegram.keep_trying(call, "reach Telegram")

    with pytest.raises(error):
        await site.run(asyncio.Event().wait, prepare)


async def test_can_be_stopped_while_still_connecting(site):
    async def visit():
        await site.health()

    await site.run(visit, prepare=asyncio.Event().wait)
    assert site.world.session.webhooks == []


def test_secret_fits_telegram_and_hides_the_token():
    secret = make_secret("123:token")
    assert secret.isalnum() and len(secret) <= 256 and "token" not in secret


@pytest.mark.parametrize("url, expected", [("https://x.com", "webhook"), ("", "polling")])
async def test_mode_follows_the_settings(tmp_path, monkeypatch, url, expected):
    modes = []

    async def fake_serve(*args):
        modes.append("webhook")

    async def polling(self, bot, **kwargs):
        modes.append("polling")

    monkeypatch.setattr(bot_module, "serve", fake_serve)
    monkeypatch.setattr(Dispatcher, "start_polling", polling)
    world = World(tmp_path, FetchResult((), ()))
    await run_bot(world.bot, Settings("1:a", tmp_path / "n.db", webhook_url=url))
    assert modes == [expected]
