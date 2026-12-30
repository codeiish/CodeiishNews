import pytest

from app import main as main_module
from app.config import ConfigError, Settings


async def test_missing_token_stops_the_start(monkeypatch):
    def fail():
        raise ConfigError("no token")

    monkeypatch.setattr(main_module, "load_settings", fail)
    with pytest.raises(ConfigError):
        await main_module.main()


async def test_connection_is_closed_even_after_a_crash(monkeypatch, tmp_path):
    closed = []

    class FakeBot:
        class session:
            @staticmethod
            async def close():
                closed.append(True)

    async def crash(bot, settings):
        raise RuntimeError("boom")

    monkeypatch.setattr(main_module, "load_settings", lambda: Settings("1:a", tmp_path / "n.db"))
    monkeypatch.setattr(main_module, "make_bot", lambda settings: FakeBot)
    monkeypatch.setattr(main_module, "run_bot", crash)
    with pytest.raises(RuntimeError):
        await main_module.main()
    assert closed == [True]
