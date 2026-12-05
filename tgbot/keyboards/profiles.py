from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


async def profile_kb():
    keyboard = InlineKeyboardBuilder()
    kb = [
        InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu"),
    ]
    keyboard.row(kb[0])

    return keyboard.as_markup()


async def back_to_profile_kb():
    keyboard = InlineKeyboardBuilder()
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="profile"))
    return keyboard.as_markup()


async def user_profile_kb(id):
    keyboard = InlineKeyboardBuilder()
    keyboard.row(InlineKeyboardButton(text="🦈 User profile", callback_data=f"user_profile:{id}"))
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu"))

    return keyboard.as_markup()


async def profile_user_kb(id):
    keyboard = InlineKeyboardBuilder()
    keyboard.row(
        InlineKeyboardButton(text="🤝 Propose a deal", callback_data=f"create_deal_user:{id}")
    )
    keyboard.row(InlineKeyboardButton(text="✍️ View reviews", callback_data=f"open_feedback:{id}"))
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu"))

    return keyboard.as_markup()


def review_pages_kb(user_id: int, page: int, page_count: int) -> InlineKeyboardMarkup:
    keyboard = InlineKeyboardBuilder()
    navigation = []
    if page > 1:
        navigation.append(
            InlineKeyboardButton(text="⬅️", callback_data=f"open_feedback:{user_id}:{page - 1}")
        )
    if page < page_count:
        navigation.append(
            InlineKeyboardButton(text="➡️", callback_data=f"open_feedback:{user_id}:{page + 1}")
        )
    if navigation:
        keyboard.row(*navigation)
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data=f"user_profile:{user_id}"))
    return keyboard.as_markup()
