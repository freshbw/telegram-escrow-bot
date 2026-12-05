from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import Dispatcher
from aiogram.types import CallbackQuery, Message
from aiogram.types.base import TelegramObject

from tgbot.middlewares.exists_user import ExistsUserMiddleware
from tgbot.middlewares.throttling import ThrottlingMiddleware


async def require_callback_message(
    handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
    event: TelegramObject,
    data: dict[str, Any],
) -> Any:
    if isinstance(event, CallbackQuery) and (
        event.data is None or not isinstance(event.message, Message)
    ):
        return await event.answer(
            "This message is unavailable. Open the bot again.", show_alert=True
        )
    return await handler(event, data)


def setup_middlewares(dp: Dispatcher) -> None:
    dp.update.outer_middleware(ExistsUserMiddleware())
    dp.message.middleware(ThrottlingMiddleware())
    dp.callback_query.middleware(require_callback_message)
