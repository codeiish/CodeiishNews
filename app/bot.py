import asyncio
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ChatAction, ChatType, MessageEntityType, ParseMode
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramRetryAfter,
    TelegramUnauthorizedError,
)
from aiogram.filters import Command, CommandStart
from aiogram.types import LinkPreviewOptions, Message
from aiohttp_socks import ProxyConnectionError, ProxyError, ProxyTimeoutError

from .config import Settings
from .digest import Page, render, select
from .fetcher import NewsCache
from .store import SentStore
from .webhook import serve

log = logging.getLogger(__name__)
COOLDOWN_SECONDS = 5
RETRY_SECONDS = 20
MAX_WAIT_SECONDS = 60
# aiogram does not wrap the errors of a proxy that is switched off.
TELEGRAM_ERRORS = (TelegramAPIError, ProxyConnectionError, ProxyError, ProxyTimeoutError, OSError)
NO_PREVIEW = LinkPreviewOptions(is_disabled=True)

HELP = ("سلام! من خبرهای جدید برنامه‌نویسی و تکنولوژی رو جمع می‌کنم.\n"
        "توی گروه من رو منشن کنید یا /news بزنید. اینجا هم هر پیامی بفرستید، خبرها رو می‌فرستم.")
NOTHING_NEW = "از دفعه قبل خبر جدیدی نیومده. کمی بعد دوباره صدام کنید."
ALL_FAILED = "الان به هیچ‌کدوم از سایت‌های خبری نرسیدم. چند دقیقه دیگه دوباره امتحان کنید."


def make_bot(settings: Settings) -> Bot:
    session = AiohttpSession(proxy=settings.proxy) if settings.proxy else None
    return Bot(settings.bot_token, session=session)


def is_called(message: Message, names: frozenset[str]) -> bool:
    text = message.text or message.caption or ""
    entities = message.entities or message.caption_entities or []
    return any(entity.type == MessageEntityType.MENTION
               and entity.extract_from(text).lstrip("@").lower() in names for entity in entities)


class NewsDesk:
    """Answers one chat at a time, so two people calling together do not get the same news twice."""

    def __init__(self, store: SentStore, cache: NewsCache,
                 clock: Callable[[], float] = time.monotonic,
                 now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._store = store
        self._cache = cache
        self._clock = clock
        self._now = now
        self._answered_at: dict[int, float] = {}
        self._busy: set[int] = set()

    async def answer(self, message: Message) -> None:
        chat_id = message.chat.id
        waited = self._clock() - self._answered_at.get(chat_id, float("-inf"))
        if chat_id in self._busy or waited < COOLDOWN_SECONDS:
            return
        self._busy.add(chat_id)
        try:
            remaining = await self._send_news(message)
            # Whoever was just told "call me again for the rest" must not be ignored.
            if not remaining:
                self._answered_at[chat_id] = self._clock()
        finally:
            self._busy.discard(chat_id)

    async def _send_news(self, message: Message) -> int:
        """Returns how many items are still waiting."""
        await show_typing(message)
        result = await self._cache.get()
        if not result.items:
            await message.reply(ALL_FAILED)
            return 0
        chat_id = message.chat.id
        already_sent = await asyncio.to_thread(self._store.sent_keys, chat_id, self._now())
        selection = select(result.items, already_sent, self._now())
        if not selection.items:
            await message.reply(NOTHING_NEW)
            return 0
        for page in render(selection.items):
            await send_page(message, page)
            await asyncio.to_thread(self._store.mark_sent, chat_id, page.items, self._now())
        footer = make_footer(selection.remaining, len(result.failed))
        if footer:
            await message.answer(footer)
        return selection.remaining


def make_footer(remaining: int, failed: int) -> str:
    lines = []
    if remaining:
        lines.append(f"{remaining} خبر دیگه هم هست؛ دوباره صدام کنید تا بفرستم.")
    if failed:
        lines.append(f"{failed} سایت خبری این بار جواب نداد.")
    return "\n".join(lines)


async def show_typing(message: Message) -> None:
    if message.bot is None:
        return
    try:
        await message.bot.send_chat_action(message.chat.id, ChatAction.TYPING,
                                           message_thread_id=message.message_thread_id
                                           if message.is_topic_message else None)
    except TELEGRAM_ERRORS as exc:
        log.info("typing indicator not shown: %s", exc)


async def send_page(message: Message, page: Page) -> None:
    async def send() -> None:
        await message.answer(page.text, parse_mode=ParseMode.HTML, link_preview_options=NO_PREVIEW)

    try:
        await send()
    except TelegramRetryAfter as exc:
        if exc.retry_after > MAX_WAIT_SECONDS:
            raise
        await asyncio.sleep(exc.retry_after)
        await send()


def make_router(desk: NewsDesk, names: frozenset[str]) -> Router:
    router = Router()

    @router.message(CommandStart())
    async def start(message: Message) -> None:
        await message.answer(HELP)

    @router.message(Command("news"))
    async def news(message: Message) -> None:
        await desk.answer(message)

    @router.message(F.chat.type == ChatType.PRIVATE)
    async def private(message: Message) -> None:
        await desk.answer(message)

    @router.message(lambda message: is_called(message, names))
    async def called(message: Message) -> None:
        await desk.answer(message)

    return router


async def run_bot(bot: Bot, settings: Settings) -> None:
    """Keeps trying to connect: the network to Telegram may only come up later."""
    desk = NewsDesk(SentStore(settings.db_path), NewsCache())
    while True:
        try:
            me = await bot.me()
            break
        except TelegramUnauthorizedError:
            raise
        except TELEGRAM_ERRORS as exc:
            log.warning("cannot reach Telegram, retrying in %s seconds: %s", RETRY_SECONDS, exc)
            await asyncio.sleep(RETRY_SECONDS)
    names = settings.extra_names | {name.lower() for name in await bot.usernames()}
    log.info("running as @%s, sees all group messages: %s", me.username, me.can_read_all_group_messages)
    dispatcher = Dispatcher()
    dispatcher.include_router(make_router(desk, names))
    if settings.webhook_url:
        await serve(bot, dispatcher, settings.webhook_url, settings.port)
    else:
        await dispatcher.start_polling(bot, allowed_updates=["message"])
