from pathlib import Path

import pytest
from pydantic import ValidationError

from tgbot.data.config import CryptoPayNetwork, DatabaseSettings, Settings
from tgbot.services.crypto_bot import CryptoBot


@pytest.fixture
def settings_sources(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    for field in Settings.model_fields:
        monkeypatch.delenv(field.upper(), raising=False)
    dotenv = tmp_path / ".env"
    secrets = tmp_path / "secrets"
    secrets.mkdir()
    (secrets / "BOT_TOKEN").write_text("telegram-file-token\n", encoding="utf-8")
    (secrets / "CRYPTO_BOT_TOKEN").write_text("crypto-file-token\n", encoding="utf-8")
    (secrets / "POSTGRES_PASSWORD").write_text("test password:@/\n", encoding="utf-8")
    return dotenv, secrets


def test_settings_merge_sources_without_exposing_secrets(
    settings_sources: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    dotenv, secrets = settings_sources
    dotenv.write_text(
        "BOT_TOKEN=dotenv-token\nADMIN_IDS=[5000000001,5000000002]\n", encoding="utf-8"
    )
    monkeypatch.setenv("BOT_TOKEN", "environment-token")
    monkeypatch.setenv("CRYPTO_BOT_TOKEN", "")

    settings = Settings(_env_file=dotenv, _secrets_dir=secrets)

    assert settings.bot_token.get_secret_value() == "environment-token"
    assert settings.crypto_bot_token.get_secret_value() == "crypto-file-token"
    assert settings.admin_ids == (5000000001, 5000000002)
    assert settings.crypto_pay_network is CryptoPayNetwork.TESTNET
    assert settings.sqlalchemy_url().password == "test password:@/"
    assert "environment-token" not in repr(settings)
    assert "test password:@/" not in str(settings.sqlalchemy_url())


@pytest.mark.parametrize(
    ("network", "base_url"),
    [
        (CryptoPayNetwork.TESTNET, "https://testnet-pay.crypt.bot/api"),
        (CryptoPayNetwork.MAINNET, "https://pay.crypt.bot/api"),
    ],
)
def test_crypto_pay_network_selects_its_api_url(
    settings_sources: tuple[Path, Path], network: CryptoPayNetwork, base_url: str
) -> None:
    dotenv, secrets = settings_sources
    dotenv.write_text(f"CRYPTO_PAY_NETWORK={network.value}\n", encoding="utf-8")
    settings = Settings(_env_file=dotenv, _secrets_dir=secrets)

    assert settings.crypto_pay_network is network
    client = CryptoBot(
        settings.crypto_bot_token.get_secret_value(), network=settings.crypto_pay_network
    )
    assert client.base_url == base_url


def test_unknown_crypto_pay_network_is_rejected(settings_sources: tuple[Path, Path]) -> None:
    dotenv, secrets = settings_sources
    dotenv.write_text("CRYPTO_PAY_NETWORK=production\n", encoding="utf-8")

    with pytest.raises(ValidationError, match="crypto_pay_network"):
        Settings(_env_file=dotenv, _secrets_dir=secrets)


def test_database_settings_use_url_password_and_ignore_bot_values(
    settings_sources: tuple[Path, Path],
) -> None:
    dotenv, secrets = settings_sources
    dotenv.write_text(
        "DATABASE_URL=postgresql+asyncpg://test:url-password@localhost/telegram_escrow_bot\n"
        "ADMIN_IDS=[5000000001]\n",
        encoding="utf-8",
    )
    settings = DatabaseSettings(_env_file=dotenv, _secrets_dir=secrets)
    assert settings.sqlalchemy_url().password == "url-password"


@pytest.mark.parametrize(
    ("setting", "error"),
    [
        ("MIN_PRICE=100\nMAX_PRICE=10", "MIN_PRICE"),
        ("MIN_DEPOSIT=100\nMAX_DEPOSIT=10", "MIN_DEPOSIT"),
        ("COMMISSION=1.5", "commission"),
    ],
)
def test_settings_reject_invalid_limits(
    settings_sources: tuple[Path, Path], setting: str, error: str
) -> None:
    dotenv, secrets = settings_sources
    dotenv.write_text(setting, encoding="utf-8")

    with pytest.raises(ValidationError, match=error):
        Settings(_env_file=dotenv, _secrets_dir=secrets)


@pytest.mark.parametrize(
    ("url", "message"),
    [
        ("sqlite+aiosqlite:///unused.sqlite", "must use postgresql"),
        ("invalid-url-containing-a-secret", "is not a valid database URL"),
    ],
)
def test_database_url_rejects_bad_configuration(
    settings_sources: tuple[Path, Path], url: str, message: str
) -> None:
    dotenv, secrets = settings_sources
    dotenv.write_text(f"DATABASE_URL={url}\n", encoding="utf-8")
    settings = DatabaseSettings(_env_file=dotenv, _secrets_dir=secrets)

    with pytest.raises(ValueError, match=message) as error:
        settings.sqlalchemy_url()
    assert url not in str(error.value)
