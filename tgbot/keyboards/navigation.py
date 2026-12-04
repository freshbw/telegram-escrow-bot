from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from tgbot.utils.utils_functions import get_admins


async def user_menu(user_id):
    keyboard = InlineKeyboardMarkup()
    kb = [
        InlineKeyboardButton("🔍 Search", callback_data="search"),
        InlineKeyboardButton("👤 Profile", callback_data="profile"),
        InlineKeyboardButton("📂 My deals", callback_data="deals"),
        InlineKeyboardButton("🤝 Support", callback_data="support"),
        InlineKeyboardButton("➕ Create a deal", callback_data="create_deal"),
        InlineKeyboardButton("🩲 Admin menu", callback_data="admin_menu"),
    ]

    keyboard.add(kb[0], kb[1])
    keyboard.add(kb[2], kb[3])
    keyboard.add(kb[4])

    if user_id in get_admins():
        keyboard.add(kb[5])

    return keyboard


async def back_to_user_menu_kb():
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data="back_to_start_menu"))
    return keyboard
