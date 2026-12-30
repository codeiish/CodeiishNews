"""Settings, read once from the environment and never changed afterwards."""
import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
NAME_PATTERN = re.compile(r"[a-z0-9_]{4,32}")


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    bot_token: str
    db_path: Path
    extra_names: frozenset[str] = frozenset()
    proxy: str = ""
    webhook_url: str = ""
    port: int = 10000

    def __post_init__(self) -> None:
        if not self.bot_token:
            raise ConfigError("Set BOT_TOKEN (from @BotFather) in the .env file.")
        if self.webhook_url and not self.webhook_url.startswith("https://"):
            raise ConfigError("WEBHOOK_URL must start with https:// because Telegram refuses anything else.")
        for name in self.extra_names:
            if not NAME_PATTERN.fullmatch(name):
                raise ConfigError(f"EXTRA_NAMES has a name Telegram would not accept: {name}")


def parse_names(raw: str) -> frozenset[str]:
    names = (part.strip().lstrip("@").lower() for part in raw.split(","))
    return frozenset(name for name in names if name)


def load_settings() -> Settings:
    load_dotenv(ROOT / ".env")
    port = os.getenv("PORT", "10000")
    if not port.isdigit():
        raise ConfigError(f"PORT must be a number: {port}")
    return Settings(
        bot_token=os.getenv("BOT_TOKEN", "").strip(),
        db_path=Path(os.getenv("DB_PATH") or ROOT / "data" / "news.db"),
        extra_names=parse_names(os.getenv("EXTRA_NAMES", "codeiishnews")),
        proxy=os.getenv("TELEGRAM_PROXY", "").strip(),
        # Render tells every web service its own address.
        webhook_url=(os.getenv("WEBHOOK_URL") or os.getenv("RENDER_EXTERNAL_URL", "")).strip().rstrip("/"),
        port=int(port),
    )
