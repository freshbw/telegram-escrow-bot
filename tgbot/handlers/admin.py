from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext

from tgbot.data.config import BOT_NAME
from tgbot.data.loader import bot, db, transactions
from tgbot.handlers.callbacks import MessageCallback
from tgbot.keyboards.admin import (
    admin_deals_kb,
    admin_menu_kb,
    admin_user_kb,
    admin_users_kb,
    back_to_admin_menu_kb,
    judge_deals_kb,
    user_deals_kb,
)
from tgbot.keyboards.deals import back_to_deal
from tgbot.keyboards.navigation import back_to_user_menu_kb
from tgbot.services.deal_transactions import DealError
from tgbot.utils.other_functions import get_rate
from tgbot.utils.utils_functions import get_admins

from .profiles import profile_photo

router = Router(name=__name__)


@router.callback_query(F.data.startswith("deal_dates:"))
async def deal_dates(call: MessageCallback, state: FSMContext):
    deal_id = call.data.split(":", 1)[1]
    if not deal_id or ":" in deal_id:
        return await call.answer("Invalid deal ID.", show_alert=True)

    try:
        created_at, paid_at = await transactions.get_deal_dates(
            deal_id, call.from_user.id, get_admins()
        )
    except DealError as error:
        return await call.answer(str(error), show_alert=True)

    paid_label = f"{paid_at:%Y-%m-%d %H:%M UTC}" if paid_at is not None else "No payment recorded"
    await state.clear()
    await call.message.delete()
    await call.message.answer(
        f"<b>🧊 Deal #</b><code>{escape(deal_id)}</code>\n\n"
        f"📅 Created: {created_at:%Y-%m-%d %H:%M UTC}\n\n"
        f"📅 Paid: <code>{paid_label}</code>",
        reply_markup=await back_to_deal(deal_id),
    )


@router.callback_query(F.data == "admin_menu")
async def admin_menu(call: MessageCallback, state: FSMContext):
    await state.clear()
    await call.message.delete()
    if call.from_user.id not in get_admins():
        await call.message.answer(
            "<b>❗ This action is available to administrators only.</b>",
            reply_markup=await back_to_user_menu_kb(),
        )
        return

    await call.message.answer(
        f"<b>🧊 {BOT_NAME} admin menu</b>", reply_markup=await admin_menu_kb()
    )


@router.callback_query(F.data == "admin_stats")
async def admin_stats(call: MessageCallback, state: FSMContext):
    await state.clear()
    await call.message.delete()
    if call.from_user.id not in get_admins():
        await call.message.answer(
            "<b>❗ This action is available to administrators only.</b>",
            reply_markup=await back_to_user_menu_kb(),
        )
        return

    total_deals = await db.all_deals()
    total_active_deals = await db.all_active_deals()
    total_paid_deals = await db.all_paid_deals()
    total_disputed_deals = await db.all_status_deals(status="disputed")

    total_users = await db.all_users()

    total_deal_usd = 0

    for deal in total_paid_deals:
        total_deal_usd += deal["price"]

    await call.message.answer(
        f"""📊 <b>{BOT_NAME} statistics</b>

🧊 Deals:
📅 Total deals: <code>{len(total_deals)}</code>
🔋 Active deals: <code>{len(total_active_deals)}</code>
👩‍⚖️ Deals in dispute: <code>{len(total_disputed_deals)}</code>
💲 Total value of active deals (USD): <code>${total_deal_usd}</code>

👥 Users:
📈 Total users: <code>{len(total_users)}</code>


💸 Active balance: <code>${total_deal_usd}</code>
""",
        reply_markup=await back_to_admin_menu_kb(),
    )


@router.callback_query(F.data.startswith("admin_users:"))
async def admin_users(call: MessageCallback, state: FSMContext):
    await state.clear()
    await call.message.delete()

    if call.from_user.id not in get_admins():
        await call.message.answer(
            "<b>❗ This action is available to administrators only.</b>",
            reply_markup=await back_to_user_menu_kb(),
        )
        return

    page = call.data.split(":")[1]

    await call.message.answer(
        f"""📊 <b>All users</b> | Page {page}""", reply_markup=await admin_users_kb(page)
    )


@router.callback_query(F.data.startswith("admin_deals:"))
async def admin_deals(call: MessageCallback, state: FSMContext):
    await state.clear()
    await call.message.delete()

    if call.from_user.id not in get_admins():
        await call.message.answer(
            "<b>❗ This action is available to administrators only.</b>",
            reply_markup=await back_to_user_menu_kb(),
        )
        return

    page = call.data.split(":")[1]

    await call.message.answer(
        f"""📊 <b>All deals</b> | Page {page}""", reply_markup=await admin_deals_kb(page)
    )


@router.callback_query(F.data.startswith("judge_deals:"))
async def admin_disputes(call: MessageCallback, state: FSMContext):
    await state.clear()
    await call.message.delete()

    if call.from_user.id not in get_admins():
        await call.message.answer(
            "<b>❗ This action is available to administrators only.</b>",
            reply_markup=await back_to_user_menu_kb(),
        )
        return

    page = call.data.split(":")[1]

    await call.message.answer(
        f"""📊 <b>All deals in dispute</b> | Page {page}""", reply_markup=await judge_deals_kb(page)
    )


@router.callback_query(F.data.startswith("admin_user:"))
async def admin_user(call: MessageCallback, state: FSMContext):
    await state.clear()

    if call.from_user.id not in get_admins():
        await call.message.answer(
            "<b>❗ This action is available to administrators only.</b>",
            reply_markup=await back_to_user_menu_kb(),
        )
        return

    try:
        user_id = int(call.data.partition(":")[2])
    except ValueError:
        return await call.answer("Invalid user ID.", show_alert=True)
    if not 0 < user_id < 2**63:
        return await call.answer("Invalid user ID.", show_alert=True)

    user = await db.get_user(id=user_id)
    if user is None:
        return await call.answer("User not found.", show_alert=True)

    usertag = f"<a href='tg://user?id={user['id']}'>{user['username']}</a>"
    rating = await get_rate(user_id)

    msg = f"""🦈 Profile for {usertag}:

    📟 Username: <code>{user["username"]}</code> | <code>{user_id}</code>
    ⭐ Rating: <code>{rating}</code>

    🛍 Purchases: <code>{user["total_buy"]}</code>, totaling <code>${user["total_buy_sum"]}</code>
    💼 Sales: <code>{user["total_sell"]}</code>, totaling <code>${user["total_sell_sum"]}</code>
    """
    photos = await bot.get_user_profile_photos(user_id, limit=1)
    photo = profile_photo(photos)

    await call.message.delete()
    await bot.send_photo(
        chat_id=call.from_user.id,
        caption=msg,
        photo=photo,
        reply_markup=await admin_user_kb(user_id),
    )


@router.callback_query(F.data.startswith("ban:"))
async def ban(call: MessageCallback, state: FSMContext):
    await state.clear()

    if call.from_user.id not in get_admins():
        await call.message.answer(
            "<b>❗ This action is available to administrators only.</b>",
            reply_markup=await back_to_user_menu_kb(),
        )
        return

    user_id = int(call.data.split(":")[1])

    await db.update_user(id=user_id, is_ban=True)
    await bot.send_message(
        chat_id=user_id, text="❗ An administrator blocked you from using this bot."
    )


@router.callback_query(F.data.startswith("unban:"))
async def unban(call: MessageCallback, state: FSMContext):
    await state.clear()

    if call.from_user.id not in get_admins():
        await call.message.answer(
            "<b>❗ This action is available to administrators only.</b>",
            reply_markup=await back_to_user_menu_kb(),
        )
        return

    user_id = int(call.data.split(":")[1])

    await db.update_user(id=user_id, is_ban=False)
    await bot.send_message(
        chat_id=user_id, text="❗ An administrator restored your access to this bot."
    )


@router.callback_query(F.data.startswith("user_deals:"))
async def user_deals(call: MessageCallback, state: FSMContext):
    await state.clear()

    if call.from_user.id not in get_admins():
        await call.message.answer(
            "<b>❗ This action is available to administrators only.</b>",
            reply_markup=await back_to_user_menu_kb(),
        )
        return

    user_id = int(call.data.split(":")[1])
    user = await db.get_user(id=user_id)

    page = call.data.split(":")[2]

    await call.message.delete()
    await call.message.answer(
        f"""📊 <b>Deals for {user["username"]}</b> | Page {page}""",
        reply_markup=await user_deals_kb(page, user_id),
    )


@router.callback_query(F.data.startswith("judged_deals:"))
async def judge_deals(call: MessageCallback, state: FSMContext):
    await state.clear()

    if call.from_user.id not in get_admins():
        await call.message.answer(
            "<b>❗ This action is available to administrators only.</b>",
            reply_markup=await back_to_user_menu_kb(),
        )
        return

    page = call.data.split(":")[1]

    await call.message.delete()
    await call.message.answer(
        f"""📊 <b>Deals in dispute</b> | Page {page}""", reply_markup=await judge_deals_kb(page)
    )
