import asyncio

import aiohttp
import pytest
from aiogram import Dispatcher
from aiohttp.test_utils import unused_port

from app import bot as bot_module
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


async def test_only_telegram_can_deliver_a_message(tmp_path):
    world, port = World(tmp_path, FetchResult((item(1),), ())), unused_port()
    base = f"http://127.0.0.1:{port}"
    statuses = []

    async def visit():
        async with aiohttp.ClientSession() as http:
            async with http.get(base + HEALTH_PATH) as answer:
                statuses.append(answer.status)
            for secret in ("wrong", make_secret("1:a")):
                headers = {"X-Telegram-Bot-Api-Secret-Token": secret}
                async with http.post(base + PATH, json=UPDATE, headers=headers) as answer:
                    statuses.append(answer.status)
        for _ in range(100):
            if world.texts:
                return
            await asyncio.sleep(0.02)

    await serve(world.bot, world.dispatcher, "https://x.onrender.com", port, until=visit)
    assert statuses == [200, 401, 200]
    assert len(world.texts) == 1 and "Title 1" in world.texts[0]
    assert world.session.webhook.url == "https://x.onrender.com/telegram"
    assert world.session.webhook.secret_token == make_secret("1:a")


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
