"""Receives messages over https. Hosts that put an idle program to sleep need this: the call itself wakes it up."""
import asyncio
import hashlib
import hmac
import logging
import signal
from collections.abc import Awaitable, Callable

from aiogram import Bot, Dispatcher
from aiogram.webhook.aiohttp_server import SimpleRequestHandler
from aiohttp import web
from aiohttp.typedefs import Handler

from .telegram import keep_trying

log = logging.getLogger(__name__)
PATH = "/telegram"
HEALTH_PATH = "/health"


def make_secret(bot_token: str) -> str:
    """Telegram repeats this with every call, so nobody else can send the bot made-up messages."""
    return hmac.new(bot_token.encode(), b"webhook", hashlib.sha256).hexdigest()


def make_app(bot: Bot, dispatcher: Dispatcher, ready: asyncio.Event) -> web.Application:
    async def health(request: web.Request) -> web.Response:
        return web.Response(text="ok" if ready.is_set() else "connecting to Telegram")

    @web.middleware
    async def refuse_until_ready(request: web.Request, handler: Handler) -> web.StreamResponse:
        # Telegram sends a refused message again later; an accepted one would be lost.
        if request.path == PATH and not ready.is_set():
            return web.Response(status=503)
        return await handler(request)

    app = web.Application(middlewares=[refuse_until_ready])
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


async def serve(bot: Bot, dispatcher: Dispatcher, base_url: str, port: int,
                prepare: Callable[[], Awaitable[object]], until: Callable[[], Awaitable[object]] = wait_for_stop) -> None:
    """Opens the port first: the host takes a program that does not answer soon for a broken one and stops it.

    The webhook stays registered after a stop, otherwise nothing could wake the bot up again.
    """
    ready = asyncio.Event()

    async def connect() -> None:
        await prepare()
        ready.set()
        await keep_trying(lambda: bot.set_webhook(f"{base_url}{PATH}", secret_token=make_secret(bot.token),
                                                  allowed_updates=["message"]), "register the webhook")
        log.info("connected to Telegram")

    runner = web.AppRunner(make_app(bot, dispatcher, ready), access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, "0.0.0.0", port).start()
        log.info("listening on port %s", port)
        await run_until(until, connect)
    finally:
        await runner.cleanup()


async def run_until(until: Callable[[], Awaitable[object]], work: Callable[[], Awaitable[object]]) -> None:
    """Runs both; an error in the work is raised at once, and its normal end changes nothing."""
    stopping, working = asyncio.ensure_future(until()), asyncio.ensure_future(work())
    try:
        await asyncio.wait({stopping, working}, return_when=asyncio.FIRST_COMPLETED)
        if working.done():
            await working
        await stopping
    finally:
        stopping.cancel()
        working.cancel()
        await asyncio.gather(stopping, working, return_exceptions=True)
