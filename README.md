# Telegram Escrow Bot

[![CI](https://github.com/freshbw/telegram-escrow-bot/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/freshbw/telegram-escrow-bot/actions/workflows/ci.yml)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](.python-version)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Telegram bot for buyer–seller deals. Create a deal, pay through Crypto Pay, resolve disputes, and receive a scheduled payout as a check.

> **Testnet by default.** Try the full deal flow with test funds.

## Portfolio Context

This is an older project, republished as a portfolio snapshot. The original development history was lost, so this repository starts with the current source.

The project demonstrates asynchronous Telegram workflows, PostgreSQL transactions for payments and deal state, and reconciliation when a Crypto Pay payout has an uncertain outcome.

## Testnet Demo

Create a deal, accept it through a Telegram invite link, pay with test funds, or open a dispute for admin review. Usernames, IDs, and links are redacted.

### Dispute resolution

The buyer opens a dispute. The admin reviews it, selects the payout recipient, and the bot schedules the payout.

![Opening and resolving a dispute on testnet](docs/images/04-resolve-dispute.gif)

<details>
<summary>1. Create a deal</summary>

![The seller sets the deal terms and creates an invite](docs/images/01-create-deal.gif)

</details>

<details>
<summary>2. Accept an invite</summary>

![The buyer opens the invite and accepts the deal](docs/images/02-accept-invite.gif)

</details>

<details>
<summary>3. Confirm a testnet payment</summary>

![The buyer selects the currency and confirms a Crypto Pay payment](docs/images/03-testnet-payment.gif)

</details>

## Stack

- **Bot** — Python 3.11, aiogram 3, APScheduler, uv
- **Database** — PostgreSQL 17 in Compose, async SQLAlchemy, asyncpg, Alembic
- **Payments** — Crypto Pay invoices and payout checks
- **Configuration** — pydantic-settings, environment variables, Docker Compose secrets
- **Code quality** — Ruff, mypy, pytest, pytest-cov, pre-commit, GitHub Actions

## Repository Structure

```text
.
├── tgbot/
│   ├── data/                 # Settings, models, and database setup
│   ├── handlers/             # Telegram workflows for deals, payments, and profiles
│   ├── keyboards/            # Inline menus and navigation
│   └── services/             # Deal transactions, Crypto Pay client, and payout worker
├── migrations/               # Alembic revisions
├── tests/                    # Unit and PostgreSQL integration tests
├── secrets/                  # Local token and password files
├── main.py                   # Bot and scheduler entry point
├── compose.yaml              # PostgreSQL, migrations, and bot services
├── Dockerfile
├── pyproject.toml
├── uv.lock
└── .env.example
```

## Prerequisites

- Docker and Docker Compose v2.24 or newer
- Python 3.11 and [uv](https://docs.astral.sh/uv/) for local development

## Quick Start

### 1. Configure the bot

For a new checkout, copy the example and set `ADMIN_IDS` to a JSON array of Telegram user IDs.

```sh
cp .env.example .env
```

### 2. Add secrets

Create these files under `secrets/`. Put one value per file and keep the values local.

| File | Value |
| --- | --- |
| `POSTGRES_PASSWORD` | PostgreSQL password. For an existing Compose volume, use its current password. |
| `BOT_TOKEN` | Telegram bot token from [BotFather](https://t.me/BotFather). |
| `CRYPTO_BOT_TOKEN` | Token for the selected Crypto Pay network. Enable `createCheck` in the app settings to issue payout checks. [Crypto Pay API](https://help.cr.bot/ru/articles/10279948-crypto-pay-api) |

### 3. Start the stack

```sh
docker compose up --build -d
docker compose logs -f bot
```

Compose starts PostgreSQL, applies migrations, and then starts the bot. PostgreSQL data stays in the named volume when you run `docker compose down`.

## Development

Run PostgreSQL in Compose and the bot locally with Python.

```sh
uv sync --locked
docker compose up -d --wait db
uv run --locked python -m alembic upgrade head
uv run --locked python main.py
```

Run the local checks. The integration suite needs `TEST_DATABASE_URL` pointed at a test PostgreSQL database where it can create temporary schemas.

```sh
uv run --locked ruff check
uv run --locked ruff format --check
uv run --locked mypy
uv run --locked pytest -m 'not integration'
uv run --locked pytest --cov --cov-report=term-missing
```

Install Git hooks with `uvx --from pre-commit==4.7.0 pre-commit install`. Use `uv add` for dependencies and commit `pyproject.toml` together with `uv.lock`.

## Database Migrations

The bot checks the schema revision before it starts polling or scheduling payouts. To apply migrations explicitly during a Compose upgrade, run:

```sh
docker compose stop bot
docker compose build migrate
docker compose run --rm migrate
docker compose up -d bot
```

For an existing volume, set `TELEGRAM_ESCROW_BOT_DB_USER` and `TELEGRAM_ESCROW_BOT_DB_NAME` in the Compose shell environment to match its PostgreSQL role and database. You can also keep machine-specific service settings in the Git-ignored `compose.override.yaml`, which Compose loads automatically. For local Python, use the matching `DATABASE_URL` in `.env`.

## Configuration

| Source | Purpose |
| --- | --- |
| `.env` or process environment | `ADMIN_IDS`, `LOGS_CHANNEL_ID`, deal limits, commission, welcome photo, and support text. |
| `DATABASE_URL` | PostgreSQL connection for local Python. The example points to `127.0.0.1:55432`. If the URL omits the password, the app reads `secrets/POSTGRES_PASSWORD`. |
| `CRYPTO_PAY_NETWORK` | Selects `testnet` or `mainnet`. Use a separate Compose project and database volume for mainnet, plus its own Crypto Pay token. |
| `TELEGRAM_ESCROW_BOT_UID` and `TELEGRAM_ESCROW_BOT_GID` | On Linux, set these to `$(id -u)` and `$(id -g)` if the non-root bot and migration job need to read secrets restricted to your host user. |

The bot binds each database to its Crypto Pay network. The migration assigns databases with existing Crypto Pay activity to testnet. [Crypto Pay endpoints](https://help.cr.bot/ru/articles/10279948-crypto-pay-api)

## Deal Flow

1. The buyer confirms the payment. The bot checks the stored invoice and records the receipt and deal activation in one transaction.
2. The bot schedules the payout 30 minutes after the buyer confirms completion. After an administrator resolves a paid dispute, the payout is due in five minutes. An administrator can cancel the ruling during that window, which reopens the dispute and pauses the payout. The worker saves the exact amount before requesting a check pinned to the recorded recipient.
3. Once the check is issued, the bot closes the deal and notifies both participants. Delivery is retried separately for each participant. The recipient activates the check to claim the funds. The buyer can leave one review for the seller after the deal closes.

For a payout in `needs_review`, verify the outcome and recipient in Crypto Pay before issuing another check. When a check ID was saved, the scheduler uses `getChecks` to verify the check, amount, and asset. [Crypto Pay check reference](https://help.cr.bot/ru/articles/10279948-crypto-pay-api)

Invoices created before payload tracking use their stored invoice ID, amount, and asset. New invoices disable anonymous payments. The receipt identifies the deal buyer who confirmed payment. [Crypto Pay invoice reference](https://help.cr.bot/ru/articles/10279948-crypto-pay-api)

## License

[MIT](LICENSE)
