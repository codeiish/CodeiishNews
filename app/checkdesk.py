"""Answers fact check requests in Telegram, and keeps strangers from spending the owner's credit."""
import asyncio
import logging
import re
from collections.abc import Callable
from datetime import UTC, date, datetime
from html import escape

from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.types import Message

from .claims import Claim
from .factcheck import CheckFailed, CheckNotSetUp, FactChecker, Report, Verdict
from .telegram import MAX_WAIT_SECONDS, NO_PREVIEW, PASSING_ERRORS

log = logging.getLogger(__name__)
MAX_SUMMARY = 2500
MAX_TITLE = 120
EDIT_ATTEMPTS = 3
PAUSE_SECONDS = 3
WEB_ADDRESS = re.compile(r"(?:https?://|www\.)\S+", re.IGNORECASE)
# Telegram turns "site.com" into a link; an invisible joiner after the dot stops that.
DOT_IN_NAME = re.compile(r"(?<=\w)\.(?=[^\W\d_]{2})")

LABELS = {
    Verdict.TRUE: "✅ درسته",
    Verdict.PARTLY: "⚠️ بخشی‌ش درسته",
    Verdict.FALSE: "❌ نادرسته",
    Verdict.UNCONFIRMED: "❓ تأیید نشد",
}
CHECKING = "🔎 دارم توی وب می‌گردم؛ ممکنه یکی دو دقیقه طول بکشه…"
BUSY = "یه بررسی دیگه در جریانه؛ تموم که شد دوباره بفرستید."
NO_CLAIM = ("کدوم خبر رو بررسی کنم؟ روی پیام خبر ریپلای کنید و /check بزنید، "
            "یا متنش رو بنویسید: /check متن خبر")
NOT_NEWS = "توی این متن خبر مشخصی برای بررسی پیدا نکردم. برای خبرهای جدید /news بزنید."
FAILED = "این بار نتونستم جواب مستندی پیدا کنم. چند دقیقه دیگه دوباره امتحان کنید."
NOT_SET_UP = "صحت‌سنجی هنوز راه نیفتاده یا اعتبارش تموم شده. مدیر ربات باید کلید سرویس رو بررسی کنه."
LIMIT_REACHED = "سقف بررسی‌های امروز پر شده. فردا دوباره بفرستید."


def not_allowed(chat_id: int) -> str:
    return f"صحت‌سنجی برای این گفتگو فعال نیست.\nشناسه گفتگو برای مدیر ربات: {chat_id}"


def shorten(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def plain(text: str) -> str:
    """Only the list of sources may hold links: a hostile page could talk the model into writing one here."""
    return DOT_IN_NAME.sub(".\u2060", WEB_ADDRESS.sub("", text).replace("@", ""))


def render_report(report: Report) -> str:
    parts = [f"<b>{LABELS[report.verdict]}</b>\n{escape(shorten(plain(report.headline), 300))}",
             escape(shorten(plain(report.summary), MAX_SUMMARY))]
    if report.sources:
        links = [f'• <a href="{escape(page.url)}">{escape(shorten(page.title, MAX_TITLE))}</a>'
                 for page in report.sources]
        parts.append("\n".join(["<b>منابع:</b>", *links]))
    parts.append("<i>بررسی با هوش مصنوعی؛ ممکنه اشتباه کنه، منبع رو هم ببینید.</i>")
    return "\n\n".join(part for part in parts if part)


class CheckDesk:
    def __init__(self, checker: FactChecker | None, allowed_chats: frozenset[int], daily_limit: int,
                 now: Callable[[], datetime] = lambda: datetime.now(UTC)) -> None:
        self._checker = checker
        self._allowed_chats = allowed_chats
        self._daily_limit = daily_limit
        self._now = now
        self._busy: set[int] = set()
        self._day: date | None = None
        self._used = 0

    def serves(self, chat_id: int) -> bool:
        return self._checker is not None and chat_id in self._allowed_chats

    async def answer(self, message: Message, claim: Claim | None) -> None:
        refusal = self._refusal(message.chat.id, claim)
        if refusal or self._checker is None or claim is None:
            await message.reply(refusal or NOT_SET_UP)
            return
        self._busy.add(message.chat.id)
        try:
            self._used += 1
            waiting = await message.reply(CHECKING)
            await self._show(message, waiting.message_id, await self._result(self._checker, claim))
        finally:
            self._busy.discard(message.chat.id)

    def _refusal(self, chat_id: int, claim: Claim | None) -> str:
        if self._checker is None:
            return NOT_SET_UP
        if chat_id not in self._allowed_chats:
            return not_allowed(chat_id)
        if claim is None:
            return NO_CLAIM
        if chat_id in self._busy:
            return BUSY
        today = self._now().date()
        if today != self._day:
            self._day, self._used = today, 0
        return LIMIT_REACHED if self._used >= self._daily_limit else ""

    async def _result(self, checker: FactChecker, claim: Claim) -> str:
        try:
            report = await checker.check(claim, self._now())
        except CheckNotSetUp:
            return NOT_SET_UP
        except CheckFailed as exc:
            log.warning("fact check failed: %s", exc)
            return FAILED
        except Exception:
            log.exception("fact check failed in an unexpected way")
            return FAILED
        return NOT_NEWS if report.verdict is Verdict.NOT_A_CLAIM else render_report(report)

    async def _show(self, message: Message, waiting_id: int, text: str) -> None:
        """Replaces the waiting note. The answer is already paid for, so it is not given up easily."""
        for _ in range(EDIT_ATTEMPTS):
            try:
                await self._edit(message, waiting_id, text)
                return
            except TelegramRetryAfter as exc:
                await asyncio.sleep(min(exc.retry_after, MAX_WAIT_SECONDS))
            except PASSING_ERRORS as exc:
                log.info("the answer did not get through, trying again: %r", exc)
                await asyncio.sleep(PAUSE_SECONDS)
            except TelegramAPIError as exc:
                if "not modified" in str(exc):  # an earlier try did arrive
                    return
                log.info("the waiting note could not be edited: %s", exc)
                break
        await message.answer(text, parse_mode=ParseMode.HTML, link_preview_options=NO_PREVIEW)

    async def _edit(self, message: Message, waiting_id: int, text: str) -> None:
        if message.bot:
            await message.bot.edit_message_text(text, chat_id=message.chat.id, message_id=waiting_id,
                                                parse_mode=ParseMode.HTML, link_preview_options=NO_PREVIEW)
