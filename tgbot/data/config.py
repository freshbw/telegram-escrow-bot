import os
from enum import StrEnum
from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

BOT_NAME = "Telegram Escrow Bot"
PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEAL_STATUS_LABELS = {
    "unclaimed": "Awaiting acceptance",
    "claimed": "Accepted, awaiting buyer payment",
    "disputed": "In dispute",
    "unpaid": "Funds on hold, awaiting payout",
    "completed": "Marked complete by the seller",
    "active": "Active",
    "closed": "Closed",
}


class CryptoPayNetwork(StrEnum):
    TESTNET = "testnet"
    MAINNET = "mainnet"


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        secrets_dir=Path(
            os.environ.get("TELEGRAM_ESCROW_BOT_SECRETS_DIR", PROJECT_ROOT / "secrets")
        ),
        hide_input_in_errors=True,
        frozen=True,
        extra="ignore",
    )

    database_url: SecretStr = SecretStr(
        "postgresql+asyncpg://telegram_escrow_bot@127.0.0.1:55432/telegram_escrow_bot"
    )
    postgres_password: SecretStr | None = None

    def sqlalchemy_url(self) -> URL:
        try:
            url = make_url(self.database_url.get_secret_value())
        except ArgumentError:
            raise ValueError("DATABASE_URL is not a valid database URL.") from None
        if url.drivername != "postgresql+asyncpg":
            raise ValueError("DATABASE_URL must use postgresql+asyncpg.")
        if url.password is None and self.postgres_password is not None:
            url = url.set(password=self.postgres_password.get_secret_value())
        return url


class Settings(DatabaseSettings):
    model_config = SettingsConfigDict(extra="forbid")

    bot_token: SecretStr = Field(min_length=1)
    crypto_bot_token: SecretStr = Field(min_length=1)
    crypto_pay_network: CryptoPayNetwork = CryptoPayNetwork.TESTNET
    admin_ids: tuple[int, ...] = ()
    logs_channel_id: int | None = None

    # Service commission. The Crypto Pay fee is calculated separately.
    commission: float = Field(default=0.05, ge=0, le=1)
    max_active_deals: int = Field(default=3, gt=0)
    min_price: float = Field(default=5.0, gt=0, allow_inf_nan=False)
    max_price: float = Field(default=3000.0, gt=0, allow_inf_nan=False)
    min_deposit: float = Field(default=10.0, gt=0, allow_inf_nan=False)
    max_deposit: float = Field(default=1000.0, gt=0, allow_inf_nan=False)

    start_photo: str = "-"
    support_message: str = "Contact your administrator"
    description_link: str = ""

    @model_validator(mode="after")
    def validate_limits(self) -> "Settings":
        if self.min_price > self.max_price:
            raise ValueError("MIN_PRICE must be less than or equal to MAX_PRICE")
        if self.min_deposit > self.max_deposit:
            raise ValueError("MIN_DEPOSIT must be less than or equal to MAX_DEPOSIT")
        return self
