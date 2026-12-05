from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import Update
from aiogram.types.base import TelegramObject

from tgbot.data.loader import db


class ExistsUserMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        update: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if isinstance(update, Update):
            event = update.message or update.callback_query
            if event is not None and event.from_user is not None and not event.from_user.is_bot:
                user = event.from_user
                await db.register_user(user.id, (user.username or "").lower(), user.first_name)
        return await handler(update, data)
