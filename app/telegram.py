"""What every part that talks to Telegram needs."""
from aiogram.exceptions import (
                  TelegramAPIError,
                  TelegramNetworkError,
                  TelegramServerError,
)
from aiogram.types import LinkPreviewOptions
from aiohttp_socks import ProxyConnectionError, ProxyError, ProxyTimeoutError

MAX_WAIT_SECONDS = 60
NO_PREVIEW = LinkPreviewOptions(is_disabled=True)
# Worth trying again. aiogram does not wrap the errors of a proxy that is switched off.
PASSING_ERRORS = (TelegramNetworkError, TelegramServerError, ProxyConnectionError, ProxyError, ProxyTimeoutError,
                  OSError)
TELEGRAM_ERRORS = (TelegramAPIError, *PASSING_ERRORS)
