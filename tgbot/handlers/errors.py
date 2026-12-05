import logging
from pathlib import Path
from traceback import extract_tb

from aiogram import Bot
from aiogram.client.session.middlewares.base import NextRequestMiddlewareType
from aiogram.exceptions import (
    ClientDecodeError,
    TelegramAPIError,
    TelegramBadRequest,
    TelegramConflictError,
    TelegramForbiddenError,
)
from aiogram.methods import DeleteWebhook, GetMe, GetUpdates, Response, TelegramMethod
from aiogram.methods.base import TelegramType
from aiogram.types import ErrorEvent, InaccessibleMessage

logger = logging.getLogger(__name__)


async def sanitize_polling_error(
    make_request: NextRequestMiddlewareType[TelegramType],
    bot: Bot,
    method: TelegramMethod[TelegramType],
) -> Response[TelegramType]:
    try:
        return await make_request(bot, method)
    except (ClientDecodeError, TelegramAPIError) as error:
        if not isinstance(method, (DeleteWebhook, GetMe, GetUpdates)):
            raise
        # aiogram logs polling failures and can include the raw response body.
        raise RuntimeError(
            f"Telegram {method.__api_method__} failed ({type(error).__name__})."
        ) from None


async def errors_handler(event: ErrorEvent) -> bool:
    update, exception = event.update, event.exception
    if (
        isinstance(exception, TelegramForbiddenError)
        and "user is deactivated" in exception.message.lower()
    ):
        return True

    if isinstance(exception, TelegramConflictError):
        logger.error("Another polling instance is already running.")
        return True

    frames = extract_tb(exception.__traceback__, limit=-1)
    location = f"{Path(frames[0].filename).name}:{frames[0].lineno}" if frames else "unknown"
    level = logging.WARNING if isinstance(exception, TelegramAPIError) else logging.ERROR
    # Exception messages and Telegram updates can contain user content.
    logger.log(
        level, "Update %s failed (%s) at %s.", update.update_id, type(exception).__name__, location
    )

    if (
        isinstance(exception, TelegramBadRequest)
        and "can't parse entities" in exception.message.lower()
    ):
        message = update.message
        if message is None and update.callback_query is not None:
            callback_message = update.callback_query.message
            if not isinstance(callback_message, InaccessibleMessage):
                message = callback_message
        if message is not None:
            try:
                await message.answer(
                    "❗ The bot could not format this message. Please report this to an administrator."
                )
            except TelegramAPIError as reply_error:
                logger.warning(
                    "Could not report a formatting error for update %s (%s).",
                    update.update_id,
                    type(reply_error).__name__,
                )

    return True
