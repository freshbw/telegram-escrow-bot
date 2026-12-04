from importlib import import_module
from types import ModuleType

import pytest
from pydantic import SecretStr

from tgbot.data import config


@pytest.fixture
def handler_modules(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    settings = config.Settings.model_construct(
        bot_token=SecretStr("123456789:test-placeholder"),
        crypto_bot_token=SecretStr("test-crypto-token"),
    )
    monkeypatch.setattr(config, "Settings", lambda: settings)
    return import_module("tgbot.handlers")
