import pytest

from app import config
from app.config import ConfigError, Settings, load_settings, parse_names


def test_names_lose_the_at_sign_and_case():
    assert parse_names(" @CodeiishNews, other_name ,") == {"codeiishnews", "other_name"}


def test_token_is_required(tmp_path):
    with pytest.raises(ConfigError, match="BOT_TOKEN"):
        Settings(bot_token="", db_path=tmp_path / "x.db")


def test_bad_extra_name_is_refused(tmp_path):
    with pytest.raises(ConfigError, match="EXTRA_NAMES"):
        Settings(bot_token="1:a", db_path=tmp_path / "x.db", extra_names=frozenset({"bad name"}))


def test_settings_come_from_the_environment(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "load_dotenv", lambda path: None)
    monkeypatch.setenv("BOT_TOKEN", " 1:a ")
    monkeypatch.setenv("DB_PATH", str(tmp_path / "n.db"))
    monkeypatch.setenv("TELEGRAM_PROXY", "socks5://127.0.0.1:1")
    monkeypatch.delenv("EXTRA_NAMES", raising=False)
    monkeypatch.delenv("WEBHOOK_URL", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://x.onrender.com/")
    monkeypatch.setenv("PORT", "1234")
    settings = load_settings()
    assert (settings.bot_token, settings.proxy) == ("1:a", "socks5://127.0.0.1:1")
    assert settings.extra_names == {"codeiishnews"}
    assert (settings.webhook_url, settings.port) == ("https://x.onrender.com", 1234)
    assert settings.anthropic_api_key == "" and settings.factcheck_chats == frozenset()
    monkeypatch.setenv("ANTHROPIC_API_KEY", " key ")
    monkeypatch.setenv("FACTCHECK_CHATS", "-100123, 7,")
    monkeypatch.setenv("FACTCHECK_DAILY_LIMIT", "3")
    settings = load_settings()
    assert (settings.anthropic_api_key, settings.factcheck_daily_limit) == ("key", 3)
    assert settings.factcheck_chats == {-100123, 7}
    monkeypatch.setenv("FACTCHECK_CHATS", "my group")
    with pytest.raises(ConfigError, match="FACTCHECK_CHATS"):
        load_settings()
    monkeypatch.setenv("FACTCHECK_CHATS", "")
    monkeypatch.setenv("PORT", "abc")
    with pytest.raises(ConfigError, match="PORT"):
        load_settings()


def test_webhook_must_be_https(tmp_path):
    with pytest.raises(ConfigError, match="WEBHOOK_URL"):
        Settings("1:a", tmp_path / "x.db", webhook_url="http://x.com")
