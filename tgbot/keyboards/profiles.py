from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


async def profile_kb():
    keyboard = InlineKeyboardMarkup()
    kb = [
        InlineKeyboardButton("🔙 Back", callback_data="back_to_start_menu"),
    ]
    keyboard.add(kb[0])

    return keyboard


async def back_to_profile_kb():
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data="profile"))
    return keyboard


async def user_profile_kb(id):
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("🦈 User profile", callback_data=f"user_profile:{id}"))
    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data="back_to_start_menu"))

    return keyboard


async def profile_user_kb(id):
    keyboard = InlineKeyboardMarkup()
    keyboard.add(InlineKeyboardButton("🤝 Propose a deal", callback_data=f"create_deal_user:{id}"))
    keyboard.add(InlineKeyboardButton("✍️ View reviews", callback_data=f"open_feedback:{id}"))
    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data="back_to_start_menu"))

    return keyboard


def review_pages_kb(user_id: int, page: int, page_count: int) -> InlineKeyboardMarkup:
    keyboard = InlineKeyboardMarkup()
    navigation = []
    if page > 1:
        navigation.append(
            InlineKeyboardButton("⬅️", callback_data=f"open_feedback:{user_id}:{page - 1}")
        )
    if page < page_count:
        navigation.append(
            InlineKeyboardButton("➡️", callback_data=f"open_feedback:{user_id}:{page + 1}")
        )
    if navigation:
        keyboard.row(*navigation)
    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data=f"user_profile:{user_id}"))
    return keyboard
