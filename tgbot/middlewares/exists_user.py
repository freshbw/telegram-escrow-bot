from aiogram.dispatcher.middlewares import BaseMiddleware
from aiogram.types import Update

from tgbot.data.loader import db


class ExistsUserMiddleware(BaseMiddleware):
    async def on_process_update(self, update: Update, data: dict):
        event = update.message or update.callback_query
        if event is not None and event.from_user is not None and not event.from_user.is_bot:
            user = event.from_user
            await db.register_user(user.id, (user.username or "").lower(), user.first_name)
