import asyncio
import logging
import sys

from aiogram.utils.token import TokenValidationError

from .bot import make_bot, run_bot
from .config import ConfigError, load_settings
from .telegram import WRONG_TOKEN_ERRORS


async def main() -> None:
    settings = load_settings()
    bot = make_bot(settings)
    try:
        await run_bot(bot, settings)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        asyncio.run(main())
    except (ConfigError, TokenValidationError, *WRONG_TOKEN_ERRORS) as error:
        sys.exit(f"The bot did not start: {error}")
    except KeyboardInterrupt:
        pass
