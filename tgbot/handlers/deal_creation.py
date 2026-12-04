from decimal import ROUND_HALF_UP, Decimal
from html import escape

from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils import deep_linking

from tgbot.data.loader import bot, db, dp, settings
from tgbot.keyboards.deals import (
    choose_deal_role_kb,
    create_deal_kb,
    search_or_link_kb,
    target_deal_kb,
)
from tgbot.keyboards.navigation import back_to_user_menu_kb
from tgbot.services.deal_transactions import total_due
from tgbot.states.user_states import UserDeal
from tgbot.utils.other_functions import get_rate, is_number, random_key
from tgbot.utils.utils_functions import get_admins


def deal_creation_heading() -> str:
    heading = "🧊 <b>Create a deal</b>"
    if settings.description_link:
        link = escape(settings.description_link)
        heading += f'\n❔ <a href="{link}">How does escrow work?</a>'
    return heading


@dp.callback_query_handler(text="create_deal", state="*")
async def sell(call: CallbackQuery, state: FSMContext):
    await state.finish()
    active_deals = await db.user_deals_with_status(
        call.from_user.id, ["unclaimed", "claimed", "disputed", "unpaid", "completed", "active"]
    )
    if call.from_user.id in get_admins():
        await call.message.delete()
        return await call.message.answer(
            "❗ Administrators cannot create deals.", reply_markup=await back_to_user_menu_kb()
        )
    if len(active_deals) >= settings.max_active_deals:
        await call.message.delete()
        return await call.message.answer(
            f"❗ You can have no more than <code>{settings.max_active_deals}</code> active deals.",
            reply_markup=await back_to_user_menu_kb(),
        )
    else:
        await call.message.delete()
        await call.message.answer(
            f"""{deal_creation_heading()}

✨ Search for a user to send them a deal request.
✨ You can also create the deal now and share the invitation link later.

""",
            reply_markup=await search_or_link_kb(),
        )


@dp.callback_query_handler(text="create_deal_now", state="*")
async def create_deal_now_choose(call: CallbackQuery, state: FSMContext):
    await state.finish()

    await call.message.delete()
    if call.from_user.id in get_admins():
        await call.message.delete()
        return await call.message.answer(
            "❗ Administrators cannot create deals.", reply_markup=await back_to_user_menu_kb()
        )
    await call.message.answer(
        f"""{deal_creation_heading()}

✨ Choose your role in this deal.

    """,
        reply_markup=await choose_deal_role_kb(),
    )


@dp.callback_query_handler(text_startswith="create_deal_now:", state="*")
async def create_deal_now(call: CallbackQuery, state: FSMContext):
    async with state.proxy() as data:
        deal_target = data.get("deal_target")
    await state.finish()

    user_role = call.data.split(":")[1]

    active_deals = await db.user_deals_with_status(
        call.from_user.id, ["unclaimed", "claimed", "disputed", "unpaid", "completed", "active"]
    )
    if len(active_deals) >= settings.max_active_deals:
        await call.message.delete()
        return await call.message.answer(
            f"❗ You can have no more than <code>{settings.max_active_deals}</code> active deals.",
            reply_markup=await back_to_user_menu_kb(),
        )
    else:
        await call.message.delete()
        await call.message.answer(
            f"""{deal_creation_heading()}

💎 Describe the terms of the deal in detail.
‼ <b>If a dispute is opened, the administrator will review these terms first. Be specific about what each party has agreed to.</b>
""",
            reply_markup=await back_to_user_menu_kb(),
        )

        await UserDeal.here_deal_terms.set()
        await state.update_data(user_role=user_role)
        await state.update_data(deal_target=deal_target)


@dp.message_handler(state=UserDeal.here_deal_terms)
async def entered_deal_terms(message: Message, state: FSMContext):
    async with state.proxy() as data:
        user_role = data["user_role"]
        deal_target = data["deal_target"]
    await state.finish()
    await message.answer(
        f"""{deal_creation_heading()}

💎 Enter the deal amount in US dollars.
    """,
        reply_markup=await back_to_user_menu_kb(),
    )
    await state.update_data(deal_terms=message.text)
    await UserDeal.here_deal_sum.set()
    await state.update_data(user_role=user_role)
    await state.update_data(deal_target=deal_target)


@dp.message_handler(state=UserDeal.here_deal_sum)
async def entered_deal_sum(message: Message, state: FSMContext):
    async with state.proxy() as data:
        deal_terms = data["deal_terms"]
        deal_target = data.get("deal_target")
        user_role = data["user_role"]
    deal_sum = message.text
    if not is_number(deal_sum):
        return await message.answer(
            f"<code>{deal_sum}</code> is not a number.", reply_markup=await back_to_user_menu_kb()
        )
    elif Decimal(deal_sum) < Decimal(str(settings.min_price)):
        return await message.answer(
            f"<code>{deal_sum}</code> is below the minimum deal amount. "
            f"Enter at least ${settings.min_price}.",
            reply_markup=await back_to_user_menu_kb(),
        )
    elif Decimal(deal_sum) > Decimal(str(settings.max_price)):
        return await message.answer(
            f"<code>{deal_sum}</code> is above the maximum deal amount. "
            f"Enter no more than ${settings.max_price}.",
            reply_markup=await back_to_user_menu_kb(),
        )
    else:
        await state.finish()
        deal_sum = Decimal(deal_sum).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    user_id = message.from_user.id

    user = await db.get_user(id=user_id)
    seller_rating = "-"
    seller_sells = "-"
    buyer_buys = "-"
    seller = "-"
    buyer = "-"
    if not deal_target:
        if user_role == "seller":
            rating = await get_rate(user_id)
            seller = (
                f"<code>{message.from_user.username}</code> | <code>{message.from_user.id}</code>"
            )
            seller_rating = f"<code>{rating}</code>"
            seller_sells = (
                f"<code>{user['total_sell']}</code> (<code>${user['total_sell_sum']}</code>)"
            )
        else:
            buyer = (
                f"<code>{message.from_user.username}</code> | <code>{message.from_user.id}</code>"
            )
            buyer_buys = f"<code>{user['total_buy']}</code> (<code>${user['total_buy_sum']}</code>)"
    else:
        if user_role == "seller":
            rating = await get_rate(user_id)
            seller = (
                f"<code>{message.from_user.username}</code> | <code>{message.from_user.id}</code>"
            )
            seller_rating = f"<code>{rating}</code>"
            seller_sells = (
                f"<code>{user['total_sell']}</code> (<code>${user['total_sell_sum']}</code>)"
            )
            target = await db.get_user(id=int(deal_target))
            buyer = f"<code>{target['username']}</code> | <code>{deal_target}</code>"
            buyer_buys = (
                f"<code>{target['total_buy']}</code> (<code>${target['total_buy_sum']}</code>)"
            )
        else:
            buyer = (
                f"<code>{message.from_user.username}</code> | <code>{message.from_user.id}</code>"
            )
            buyer_buys = f"<code>{user['total_buy']}</code> (<code>${user['total_buy_sum']}</code>)"
            target = await db.get_user(id=int(deal_target))
            rating = await get_rate(int(deal_target))
            seller = f"<code>{target['username']}</code> | <code>{deal_target}</code>"
            seller_rating = f"<code>{rating}</code>"
            seller_sells = (
                f"<code>{target['total_sell']}</code> (<code>${target['total_sell_sum']}</code>)"
            )

    sum_to_pay = total_due(deal_sum, settings.commission)
    msg = f"""📦 Deal preview:

🧊 <b>Deal #<code>ID</code></b>
⚙ Status: Draft

📑 Deal terms:
<blockquote>{deal_terms}</blockquote>

💰 Deal amount: <code>${deal_sum}</code> (<code>${sum_to_pay}</code> including fees)


<b>👥 Participants:</b>
💼 Seller: {seller}
○ ⭐ Rating: {seller_rating}
○ 💼 Sales: {seller_sells}

🛍 Buyer: {buyer}
○ 🛍 Purchases: {buyer_buys}
"""
    await state.update_data(user_role=user_role)
    await state.update_data(deal_sum=deal_sum)
    await state.update_data(deal_target=deal_target)
    await state.update_data(deal_terms=deal_terms)
    await message.answer(msg, reply_markup=await create_deal_kb())


@dp.callback_query_handler(text="confirm_deal_create", state="*")
async def confirm_deal_create(call: CallbackQuery, state: FSMContext):
    async with state.proxy() as data:
        deal_target = data.get("deal_target")

        user_role = data["user_role"]
        deal_sum = data["deal_sum"]
        deal_terms = data["deal_terms"]

    await state.finish()

    deal_id = random_key()

    user_id = call.from_user.id

    user = await db.get_user(id=user_id)
    seller_rating = "-"
    seller_sells = "-"
    buyer_buys = "-"
    seller = "-"
    buyer = "-"
    if deal_target is None:
        if user_role == "seller":
            await db.register_deal(
                deal_id=deal_id,
                seller_id=call.from_user.id,
                client_id=None,
                description=deal_terms,
                status="unclaimed",
                price=deal_sum,
                creator_id=call.from_user.id,
            )
            rating = await get_rate(user_id)
            seller = f"<code>{call.from_user.username}</code> | <code>{call.from_user.id}</code>"
            seller_rating = f"<code>{rating}</code>"
            seller_sells = (
                f"<code>{user['total_sell']}</code> (<code>${user['total_sell_sum']}</code>)"
            )
        else:
            await db.register_deal(
                deal_id=deal_id,
                seller_id=None,
                client_id=call.from_user.id,
                description=deal_terms,
                status="unclaimed",
                price=deal_sum,
                creator_id=call.from_user.id,
            )
            buyer = f"<code>{call.from_user.username}</code> | <code>{call.from_user.id}</code>"
            buyer_buys = f"<code>{user['total_buy']}</code> (<code>${user['total_buy_sum']}</code>)"

    else:
        if user_role == "seller":
            await db.register_deal(
                deal_id=deal_id,
                seller_id=call.from_user.id,
                client_id=int(deal_target),
                description=deal_terms,
                status="unclaimed",
                price=deal_sum,
                creator_id=call.from_user.id,
            )
            rating = await get_rate(user_id)
            seller = f"<code>{call.from_user.username}</code> | <code>{call.from_user.id}</code>"
            seller_rating = f"<code>{rating}</code>"
            seller_sells = (
                f"<code>{user['total_sell']}</code> (<code>${user['total_sell_sum']}</code>)"
            )
            target = await db.get_user(id=int(deal_target))
            buyer = f"<code>{target['username']}</code> | <code>{deal_target}</code>"
            buyer_buys = (
                f"<code>{target['total_buy']}</code> (<code>${target['total_buy_sum']}</code>)"
            )

            await send_deal_request(user_id, int(deal_target), deal_id, user_role)
        else:
            await db.register_deal(
                deal_id=deal_id,
                seller_id=int(deal_target),
                client_id=call.from_user.id,
                description=deal_terms,
                status="unclaimed",
                price=deal_sum,
                creator_id=call.from_user.id,
            )
            buyer = f"<code>{call.from_user.username}</code> | <code>{call.from_user.id}</code>"
            buyer_buys = f"<code>{user['total_buy']}</code> (<code>${user['total_buy_sum']}</code>)"
            target = await db.get_user(id=int(deal_target))
            rating = await get_rate(int(deal_target))
            seller = f"<code>{target['username']}</code> | <code>{deal_target}</code>"
            seller_rating = f"<code>{rating}</code>"
            seller_sells = (
                f"<code>{target['total_sell']}</code> (<code>${target['total_sell_sum']}</code>)"
            )

            await send_deal_request(user_id, int(deal_target), deal_id, user_role)
    sum_to_pay = total_due(deal_sum, settings.commission)
    link_to_deal = await deep_linking.get_start_link(deal_id, True)
    await call.message.answer(
        f"""🧊 <b>Deal #<code>{deal_id}</code></b>
⚙ Status: Awaiting acceptance

📑 Deal terms:
<blockquote>{deal_terms}</blockquote>

💰 Deal amount: <code>${deal_sum}</code> (<code>${sum_to_pay}</code> including fees)


<b>👥 Participants:</b>
💼 Seller: {seller}
○ ⭐ Rating: {seller_rating}
○ 💼 Sales: {seller_sells}

🛍 Buyer: {buyer}
○ 🛍 Purchases: {buyer_buys}

🔗 Deal link: {link_to_deal}
""",
        reply_markup=await back_to_user_menu_kb(),
    )


async def send_deal_request(user_id, target, deal_id, user_role):
    deal = await db.get_deal(deal_id=deal_id)

    user = await db.get_user(id=user_id)
    usertag = f"<a href='tg://user?id={user['id']}'>{user['username']}</a>"
    rate = await get_rate(user_id)
    user_role = "💼 Seller" if user_role == "seller" else "🛍 Buyer"
    sum_to_pay = total_due(deal["price"], settings.commission)
    link_to_deal = await deep_linking.get_start_link(deal_id, True)
    await bot.send_message(
        text=f"""<b>🧊 New deal request</b>
👤 Requested by: {usertag} | <code>{user_id}</code> | Role: {user_role}
⭐ User rating: {rate}
🛍 Purchases: <code>{user["total_buy"]}</code> (<code>${user["total_buy_sum"]}</code>)
💼 Sales: <code>{user["total_sell"]}</code> (<code>${user["total_sell_sum"]}</code>)

📦 Deal preview:

🧊 <b>Deal #<code>{deal_id}</code></b>

📑 Deal terms:
<blockquote>{escape(deal["description"])}</blockquote>

💰 Deal amount: <code>${deal["price"]}</code> (<code>${sum_to_pay}</code> including fees)

🔗 Deal link: {link_to_deal}
""",
        reply_markup=await target_deal_kb(deal_id, user_role),
        chat_id=target,
    )


@dp.callback_query_handler(text_startswith="create_deal_user:", state="*")
async def create_deal_user(call: CallbackQuery, state: FSMContext):
    user_id = call.data.split(":")[1]
    await state.finish()

    await call.message.delete()
    active_deals = await db.user_deals_with_status(
        int(user_id), ["unclaimed", "claimed", "disputed", "unpaid", "completed", "active"]
    )
    if len(active_deals) >= settings.max_active_deals:
        await call.message.answer(
            "❗ This user has reached their active deal limit.",
            reply_markup=await back_to_user_menu_kb(),
        )
        return
    elif int(user_id) in get_admins():
        await call.message.answer(
            "❗ This user cannot accept deals.", reply_markup=await back_to_user_menu_kb()
        )
        return
    await call.message.answer(
        f"""{deal_creation_heading()}

    ✨ Choose your role in this deal.

        """,
        reply_markup=await choose_deal_role_kb(),
    )

    await state.update_data(deal_target=int(user_id))
