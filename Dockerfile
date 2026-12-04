# syntax=docker/dockerfile:1
FROM python:3.11-slim-bookworm AS python-base

FROM python-base AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.7 /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1

COPY pyproject.toml uv.lock .python-version README.md ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev

FROM python-base AS runtime

ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TELEGRAM_ESCROW_BOT_SECRETS_DIR=/run/secrets

WORKDIR /app
RUN groupadd --gid 10001 telegram_escrow_bot \
    && useradd --uid 10001 --gid 10001 --no-log-init --create-home telegram_escrow_bot
COPY --from=build /opt/venv /opt/venv
COPY main.py alembic.ini ./
COPY tgbot ./tgbot
COPY migrations ./migrations

USER telegram_escrow_bot
STOPSIGNAL SIGINT
CMD ["python", "main.py"]
