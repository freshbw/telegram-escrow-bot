import logging
from pathlib import Path
from traceback import extract_tb

from aiogram.types import Update
from aiogram.utils.exceptions import (
    CantParseEntities,
    TelegramAPIError,
    TerminatedByOtherGetUpdates,
    UserDeactivated,
)

from tgbot.data.loader import dp

logger = logging.getLogger(__name__)


@dp.errors_handler()
async def errors_handler(update: Update, exception: Exception) -> bool:
    if isinstance(exception, UserDeactivated):
        return True

    if isinstance(exception, TerminatedByOtherGetUpdates):
        logger.error("Another polling instance is already running.")
        return True

    frames = extract_tb(exception.__traceback__, limit=-1)
    location = f"{Path(frames[0].filename).name}:{frames[0].lineno}" if frames else "unknown"
    level = logging.WARNING if isinstance(exception, TelegramAPIError) else logging.ERROR
    # Exception messages and Telegram updates can contain user content.
    logger.log(
        level, "Update %s failed (%s) at %s.", update.update_id, type(exception).__name__, location
    )

    if isinstance(exception, CantParseEntities):
        message = update.message
        if message is None and update.callback_query is not None:
            message = update.callback_query.message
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

    # A handled error is not re-raised and logged with its raw message by aiogram.
    return True
