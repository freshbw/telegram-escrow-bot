from aiogram.types import InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from tgbot.data.loader import db


async def admin_menu_kb():
    keyboard = InlineKeyboardBuilder()

    keyboard.row(InlineKeyboardButton(text="📊 Statistics", callback_data="admin_stats"))
    keyboard.row(InlineKeyboardButton(text="💅 Users", callback_data="admin_users:1"))
    keyboard.row(InlineKeyboardButton(text="🧊 Deals", callback_data="admin_deals:1"))
    keyboard.row(InlineKeyboardButton(text="👩‍⚖️ Disputed deals", callback_data="judged_deals:1"))
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu"))

    return keyboard.as_markup()


async def back_to_admin_menu_kb():
    keyboard = InlineKeyboardBuilder()

    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="admin_menu"))

    return keyboard.as_markup()


async def admin_users_kb(page):
    page = int(page)

    keyboard = InlineKeyboardBuilder()
    next_page = await db.get_users_paginated(page + 1)
    for user in await db.get_users_paginated(page):
        keyboard.row(
            InlineKeyboardButton(
                text=f"{user['id']} - {user['username']}", callback_data=f"admin_user:{user['id']}"
            )
        )
    kb = []
    if len(next_page) > 0:
        kb.append(InlineKeyboardButton(text="➡️", callback_data=f"admin_users:{page + 1}"))
    if page > 1:
        kb.append(InlineKeyboardButton(text="⬅️", callback_data=f"admin_users:{page - 1}"))

    keyboard.row(*kb, width=3)

    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="admin_menu"))

    return keyboard.as_markup()


async def admin_deals_kb(page):
    page = int(page)

    keyboard = InlineKeyboardBuilder()
    next_page = await db.get_deals_paginated(page + 1)
    for deal in await db.get_deals_paginated(page):
        keyboard.row(
            InlineKeyboardButton(
                text=f"{deal['deal_id']} - {deal['status']}",
                callback_data=f"open_deal:{deal['deal_id']}",
            )
        )
    kb = []
    if len(next_page) > 0:
        kb.append(InlineKeyboardButton(text="➡️", callback_data=f"admin_deals:{page + 1}"))
    if page > 1:
        kb.append(InlineKeyboardButton(text="⬅️", callback_data=f"admin_deals:{page - 1}"))

    keyboard.row(*kb, width=3)

    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="admin_menu"))

    return keyboard.as_markup()


async def judge_deals_kb(page):
    page = int(page)

    keyboard = InlineKeyboardBuilder()
    next_page = await db.get_deals_paginated_status(page + 1, status="disputed")
    for deal in await db.get_deals_paginated_status(page, status="disputed"):
        keyboard.row(
            InlineKeyboardButton(
                text=f"{deal['deal_id']} - {deal['status']}",
                callback_data=f"open_deal:{deal['deal_id']}",
            )
        )
    kb = []
    if len(next_page) > 0:
        kb.append(InlineKeyboardButton(text="➡️", callback_data=f"judged_deals:{page + 1}"))
    if page > 1:
        kb.append(InlineKeyboardButton(text="⬅️", callback_data=f"judged_deals:{page - 1}"))

    keyboard.row(*kb, width=3)

    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="admin_menu"))

    return keyboard.as_markup()


async def admin_user_kb(user_id):
    keyboard = InlineKeyboardBuilder()

    user = await db.get_user(id=user_id)
    if user["is_ban"]:
        keyboard.row(InlineKeyboardButton(text="🩹 Unblock", callback_data=f"unban:{user_id}"))
    else:
        keyboard.row(InlineKeyboardButton(text="💥 Block", callback_data=f"ban:{user_id}"))
    keyboard.row(
        InlineKeyboardButton(text="👤 Open profile", callback_data=f"user_profile:{user_id}")
    )
    keyboard.row(InlineKeyboardButton(text="🤝 Deals", callback_data=f"user_deals:{user_id}:1"))
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="admin_menu"))

    return keyboard.as_markup()


async def user_deals_kb(page, user_id):
    page = int(page)

    keyboard = InlineKeyboardBuilder()
    next_page = await db.get_deals_by_user_paginated(page_number=page + 1, user_id=user_id)
    for deal in await db.get_deals_by_user_paginated(page_number=page, user_id=user_id):
        keyboard.row(
            InlineKeyboardButton(
                text=f"{deal['deal_id']} - {deal['status']}",
                callback_data=f"open_deal:{deal['deal_id']}",
            )
        )
    kb = []
    if len(next_page) > 0:
        kb.append(InlineKeyboardButton(text="➡️", callback_data=f"user_deals:{user_id}:{page + 1}"))
    if page > 1:
        kb.append(InlineKeyboardButton(text="⬅️", callback_data=f"user_deals:{user_id}:{page - 1}"))

    keyboard.row(*kb, width=3)

    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="admin_menu"))

    return keyboard.as_markup()


async def confrim_judge(deal_id):
    keyboard = InlineKeyboardBuilder()

    keyboard.row(
        InlineKeyboardButton(text="Seller", callback_data=f"confirm_judge:{deal_id}:seller")
    )
    keyboard.row(InlineKeyboardButton(text="Buyer", callback_data=f"confirm_judge:{deal_id}:buyer"))
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data=f"open_deal:{deal_id}"))

    return keyboard.as_markup()


async def confrim_judge_no_refill_kb(deal_id):
    keyboard = InlineKeyboardBuilder()

    keyboard.row(
        InlineKeyboardButton(
            text="❌ Delete deal", callback_data=f"confrim_judge_no_refill:{deal_id}:delete"
        )
    )
    keyboard.row(
        InlineKeyboardButton(
            text="👨‍⚖️ Close dispute", callback_data=f"confrim_judge_no_refill:{deal_id}:continue"
        )
    )
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data=f"open_deal:{deal_id}"))

    return keyboard.as_markup()
