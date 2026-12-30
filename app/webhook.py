"""Receives messages over https. Hosts that put an idle program to sleep need this: the call itself wakes it up."""
import asyncio
import hashlib
import hmac
import logging
import signal

from aiogram import Bot, Dispatcher
from aiogram.webhook.aiohttp_server import SimpleRequestHandler
from aiohttp import web

log = logging.getLogger(__name__)
PATH = "/telegram"
HEALTH_PATH = "/health"


def make_secret(bot_token: str) -> str:
    """Telegram repeats this with every call, so nobody else can send the bot made-up messages."""
    return hmac.new(bot_token.encode(), b"webhook", hashlib.sha256).hexdigest()


def make_app(bot: Bot, dispatcher: Dispatcher) -> web.Application:
    async def health(request: web.Request) -> web.Response:
        return web.Response(text="ok")

    app = web.Application()
    app.router.add_get(HEALTH_PATH, health)
    SimpleRequestHandler(dispatcher, bot, secret_token=make_secret(bot.token)).register(app, path=PATH)
    return app


async def wait_for_stop() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for name in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(name, stop.set)
        except NotImplementedError:  # Windows, where Ctrl+C already works
            pass
    await stop.wait()


async def serve(bot: Bot, dispatcher: Dispatcher, base_url: str, port: int, until=wait_for_stop) -> None:
    """The webhook stays registered after a stop, otherwise nothing could wake the bot up again."""
    runner = web.AppRunner(make_app(bot, dispatcher), access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, "0.0.0.0", port).start()
        await bot.set_webhook(f"{base_url}{PATH}", secret_token=make_secret(bot.token), allowed_updates=["message"])
        log.info("listening on port %s", port)
        await until()
    finally:
        await runner.cleanup()
