from aiogram.filters import Filter
from aiogram.types import CallbackQuery

from tgbot.data.loader import db
from tgbot.utils.utils_functions import get_admins


class IsBan(Filter):
    async def __call__(self, callback: CallbackQuery) -> bool:
        user = await db.get_user(id=callback.from_user.id)
        return user is not None and user["is_ban"] and user["id"] not in get_admins()
