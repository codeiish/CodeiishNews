"""What every part that talks to Telegram needs."""
import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TypeVar

from aiogram.exceptions import (
    ClientDecodeError,
    TelegramAPIError,
    TelegramNetworkError,
    TelegramNotFound,
    TelegramRetryAfter,
    TelegramServerError,
    TelegramUnauthorizedError,
)
from aiogram.types import LinkPreviewOptions
from aiohttp_socks import ProxyConnectionError, ProxyError, ProxyTimeoutError

log = logging.getLogger(__name__)
T = TypeVar("T")
RETRY_SECONDS = 5
MAX_WAIT_SECONDS = 60
NO_PREVIEW = LinkPreviewOptions(is_disabled=True)
# Worth trying again. aiogram does not wrap the errors of a proxy that is switched off. ClientDecodeError is a
# gateway answering with a web page in place of Telegram.
PASSING_ERRORS = (ClientDecodeError, TelegramNetworkError, TelegramServerError, ProxyConnectionError, ProxyError,
                  ProxyTimeoutError, OSError)
# Telegram answers a token it does not know with the first, and a malformed one with the second.
WRONG_TOKEN_ERRORS = (TelegramUnauthorizedError, TelegramNotFound)
TELEGRAM_ERRORS = (TelegramAPIError, *PASSING_ERRORS)


async def keep_trying(call: Callable[[], Awaitable[T]], purpose: str) -> T:
    """Only a wrong token is final; anything else may pass, and giving up would leave the bot dead."""
    pause = RETRY_SECONDS
    while True:
        try:
            return await call()
        except WRONG_TOKEN_ERRORS:
            raise
        except TELEGRAM_ERRORS as exc:
            wait = max(pause, exc.retry_after if isinstance(exc, TelegramRetryAfter) else 0)
            log.warning("could not %s, trying again in %s seconds: %r", purpose, wait, exc)
            await asyncio.sleep(wait)
            pause = min(pause * 2, MAX_WAIT_SECONDS)
