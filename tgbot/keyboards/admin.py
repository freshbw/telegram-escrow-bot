from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from tgbot.data.loader import db


async def admin_menu_kb():
    keyboard = InlineKeyboardMarkup()

    keyboard.add(InlineKeyboardButton("📊 Statistics", callback_data="admin_stats"))
    keyboard.add(InlineKeyboardButton("💅 Users", callback_data="admin_users:1"))
    keyboard.add(InlineKeyboardButton("🧊 Deals", callback_data="admin_deals:1"))
    keyboard.add(InlineKeyboardButton("👩‍⚖️ Disputed deals", callback_data="judged_deals:1"))
    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data="back_to_start_menu"))

    return keyboard


async def back_to_admin_menu_kb():
    keyboard = InlineKeyboardMarkup()

    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data="admin_menu"))

    return keyboard


async def admin_users_kb(page):
    page = int(page)

    keyboard = InlineKeyboardMarkup()
    next_page = await db.get_users_paginated(page + 1)
    for user in await db.get_users_paginated(page):
        keyboard.add(
            InlineKeyboardButton(
                f"{user['id']} - {user['username']}", callback_data=f"admin_user:{user['id']}"
            )
        )
    kb = []
    if len(next_page) > 0:
        kb.append(InlineKeyboardButton("➡️", callback_data=f"admin_users:{page + 1}"))
    if page > 1:
        kb.append(InlineKeyboardButton("⬅️", callback_data=f"admin_users:{page - 1}"))

    keyboard.add(*kb)

    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data="admin_menu"))

    return keyboard


async def admin_deals_kb(page):
    page = int(page)

    keyboard = InlineKeyboardMarkup()
    next_page = await db.get_deals_paginated(page + 1)
    for deal in await db.get_deals_paginated(page):
        keyboard.add(
            InlineKeyboardButton(
                f"{deal['deal_id']} - {deal['status']}",
                callback_data=f"open_deal:{deal['deal_id']}",
            )
        )
    kb = []
    if len(next_page) > 0:
        kb.append(InlineKeyboardButton("➡️", callback_data=f"admin_deals:{page + 1}"))
    if page > 1:
        kb.append(InlineKeyboardButton("⬅️", callback_data=f"admin_deals:{page - 1}"))

    keyboard.add(*kb)

    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data="admin_menu"))

    return keyboard


async def judge_deals_kb(page):
    page = int(page)

    keyboard = InlineKeyboardMarkup()
    next_page = await db.get_deals_paginated_status(page + 1, status="disputed")
    for deal in await db.get_deals_paginated_status(page, status="disputed"):
        keyboard.add(
            InlineKeyboardButton(
                f"{deal['deal_id']} - {deal['status']}",
                callback_data=f"open_deal:{deal['deal_id']}",
            )
        )
    kb = []
    if len(next_page) > 0:
        kb.append(InlineKeyboardButton("➡️", callback_data=f"judged_deals:{page + 1}"))
    if page > 1:
        kb.append(InlineKeyboardButton("⬅️", callback_data=f"judged_deals:{page - 1}"))

    keyboard.add(*kb)

    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data="admin_menu"))

    return keyboard


async def admin_user_kb(user_id):
    keyboard = InlineKeyboardMarkup()

    user = await db.get_user(id=user_id)
    if user["is_ban"]:
        keyboard.add(InlineKeyboardButton("🩹 Unblock", callback_data=f"unban:{user_id}"))
    else:
        keyboard.add(InlineKeyboardButton("💥 Block", callback_data=f"ban:{user_id}"))
    keyboard.add(InlineKeyboardButton("👤 Open profile", callback_data=f"user_profile:{user_id}"))
    keyboard.add(InlineKeyboardButton("🤝 Deals", callback_data=f"user_deals:{user_id}:1"))
    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data="admin_menu"))

    return keyboard


async def user_deals_kb(page, user_id):
    page = int(page)

    keyboard = InlineKeyboardMarkup()
    next_page = await db.get_deals_by_user_paginated(page_number=page + 1, user_id=user_id)
    for deal in await db.get_deals_by_user_paginated(page_number=page, user_id=user_id):
        keyboard.add(
            InlineKeyboardButton(
                f"{deal['deal_id']} - {deal['status']}",
                callback_data=f"open_deal:{deal['deal_id']}",
            )
        )
    kb = []
    if len(next_page) > 0:
        kb.append(InlineKeyboardButton("➡️", callback_data=f"user_deals:{user_id}:{page + 1}"))
    if page > 1:
        kb.append(InlineKeyboardButton("⬅️", callback_data=f"user_deals:{user_id}:{page - 1}"))

    keyboard.add(*kb)

    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data="admin_menu"))

    return keyboard


async def confrim_judge(deal_id):
    keyboard = InlineKeyboardMarkup()

    keyboard.add(InlineKeyboardButton("Seller", callback_data=f"confirm_judge:{deal_id}:seller"))
    keyboard.add(InlineKeyboardButton("Buyer", callback_data=f"confirm_judge:{deal_id}:buyer"))
    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data=f"open_deal:{deal_id}"))

    return keyboard


async def confrim_judge_no_refill_kb(deal_id):
    keyboard = InlineKeyboardMarkup()

    keyboard.add(
        InlineKeyboardButton(
            "❌ Delete deal", callback_data=f"confrim_judge_no_refill:{deal_id}:delete"
        )
    )
    keyboard.add(
        InlineKeyboardButton(
            "👨‍⚖️ Close dispute", callback_data=f"confrim_judge_no_refill:{deal_id}:continue"
        )
    )
    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data=f"open_deal:{deal_id}"))

    return keyboard
