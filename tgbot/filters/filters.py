from aiogram.dispatcher.filters import BoundFilter
from aiogram.types import Message

from tgbot.data.loader import db
from tgbot.utils.utils_functions import get_admins


class IsAdmin(BoundFilter):
    async def check(self, message: Message) -> bool:
        user_id = message.from_user.id
        return user_id in get_admins()


class IsBan(BoundFilter):
    async def check(self, message: Message) -> bool:
        user = await db.get_user(id=message.from_user.id)
        return user is not None and user["is_ban"] and user["id"] not in get_admins()
