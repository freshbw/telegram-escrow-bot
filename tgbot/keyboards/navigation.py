from aiogram.types import InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from tgbot.utils.utils_functions import get_admins


async def user_menu(user_id):
    keyboard = InlineKeyboardBuilder()
    kb = [
        InlineKeyboardButton(text="🔍 Search", callback_data="search"),
        InlineKeyboardButton(text="👤 Profile", callback_data="profile"),
        InlineKeyboardButton(text="📂 My deals", callback_data="deals"),
        InlineKeyboardButton(text="🤝 Support", callback_data="support"),
        InlineKeyboardButton(text="➕ Create a deal", callback_data="create_deal"),
        InlineKeyboardButton(text="🩲 Admin menu", callback_data="admin_menu"),
    ]

    keyboard.row(kb[0], kb[1])
    keyboard.row(kb[2], kb[3])
    keyboard.row(kb[4])

    if user_id in get_admins():
        keyboard.row(kb[5])

    return keyboard.as_markup()


async def back_to_user_menu_kb():
    keyboard = InlineKeyboardBuilder()
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu"))
    return keyboard.as_markup()
