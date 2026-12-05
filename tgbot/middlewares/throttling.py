from collections.abc import Awaitable, Callable
from time import monotonic
from typing import Any

from aiogram import BaseMiddleware
from aiogram.dispatcher.event.handler import HandlerObject
from aiogram.types import Message
from aiogram.types.base import TelegramObject

from tgbot.utils.utils_functions import get_admins


class ThrottlingMiddleware(BaseMiddleware):
    def __init__(self) -> None:
        self.attempts: dict[tuple[int, int, str], tuple[float, bool]] = {}
        self.next_cleanup = 0.0

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        message: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        if not isinstance(message, Message):
            return await handler(message, data)
        user = message.from_user
        if user is None or user.id in get_admins():
            return await handler(message, data)

        matched: HandlerObject = data["handler"]
        key = (message.chat.id, user.id, matched.callback.__name__)
        now = monotonic()
        if now >= self.next_cleanup:
            self.attempts = {
                key: attempt for key, attempt in self.attempts.items() if now - attempt[0] < 0.5
            }
            self.next_cleanup = now + 60

        previous, warned = self.attempts.get(key, (float("-inf"), False))
        limited = now - previous < 0.5
        self.attempts[key] = (now, limited)
        if not limited:
            return await handler(message, data)
        if not warned:
            await message.reply("<b>❗ Too many requests. Please wait a moment and try again.</b>")
        return None
