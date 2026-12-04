from html import escape

from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery

from tgbot.data.loader import bot, db, dp, settings, transactions
from tgbot.keyboards.deals import (
    accept_deal_confirm_kb,
    back_to_deal,
    confirm_deal_done_kb,
    deals_kb,
    decline_deal_confirm_kb,
    open_deal_kb,
    open_deal_unclaimed_kb,
)
from tgbot.keyboards.navigation import back_to_user_menu_kb
from tgbot.keyboards.payments import need_to_pay_kb
from tgbot.services.deal_transactions import DealError, total_due
from tgbot.utils.utils_functions import get_admins

from .deal_details import get_deal_details


@dp.callback_query_handler(text_startswith="accept_deal_confirm:", state="*")
async def accept_deal_confirm(call: CallbackQuery, state: FSMContext):
    await state.finish()

    deal_id = call.data.split(":")[1]

    await call.message.delete()
    await call.message.answer(
        "⁉ Accept this deal?", reply_markup=await accept_deal_confirm_kb(deal_id)
    )


@dp.callback_query_handler(text_startswith="decline_deal_confirm:", state="*")
async def decline_deal_confirm(call: CallbackQuery, state: FSMContext):
    await state.finish()

    deal_id = call.data.split(":")[1]

    await call.message.delete()
    await call.message.answer(
        "⁉ Decline this deal?", reply_markup=await decline_deal_confirm_kb(deal_id)
    )


@dp.callback_query_handler(text_startswith="accept_deal:", state="*")
async def accept_deal(call: CallbackQuery, state: FSMContext):
    await state.finish()
    deal_id = call.data.split(":")[1]
    try:
        deal = await transactions.accept(deal_id, call.from_user.id, settings.max_active_deals)
    except DealError as error:
        return await call.answer(str(error), show_alert=True)

    amount_due = total_due(deal["price"], settings.commission)
    await call.message.delete()
    title = f"✅ Deal #<code>{deal_id}</code> accepted."
    terms = f"\n\n📑 Deal terms:\n<blockquote>{escape(deal['description'])}</blockquote>"
    await bot.send_message(
        deal["seller_id"], title + terms, reply_markup=await back_to_deal(deal_id)
    )
    await bot.send_message(
        deal["client_id"],
        title + terms + f"\n\n💲 Total due, including fees: <code>${amount_due}</code>",
        reply_markup=await need_to_pay_kb(deal_id),
    )


@dp.callback_query_handler(text_startswith="decline_deal:", state="*")
async def decline_deal(call: CallbackQuery, state: FSMContext):
    await state.finish()
    deal_id = call.data.split(":")[1]

    deal = await db.get_deal(deal_id=deal_id)

    await call.message.delete()
    if deal["status"] != "unclaimed":
        await call.message.answer(
            "❗ This deal has already been accepted.", reply_markup=await back_to_user_menu_kb()
        )
        return

    await call.message.answer("✅ Deal declined.", reply_markup=await back_to_user_menu_kb())


@dp.callback_query_handler(text_startswith="delete_deal:", state="*")
async def delete_deal(call: CallbackQuery, state: FSMContext):
    deal_id = call.data.split(":", 1)[1]
    try:
        await transactions.delete_unclaimed(deal_id, call.from_user.id)
    except DealError as error:
        return await call.answer(str(error), show_alert=True)
    await state.finish()
    await call.message.delete()
    await call.message.answer(
        f"Deal #<code>{deal_id}</code> was deleted.", reply_markup=await back_to_user_menu_kb()
    )


@dp.callback_query_handler(text_startswith="deal_completed:", state="*")
async def deal_completed(call: CallbackQuery, state: FSMContext):
    await state.finish()
    deal_id = call.data.split(":")[1]
    try:
        deal = await transactions.mark_complete(deal_id, call.from_user.id)
    except DealError as error:
        return await call.answer(str(error), show_alert=True)
    await call.answer("Deal marked complete.")
    await bot.send_message(
        deal["client_id"],
        f"The seller marked deal #<code>{deal_id}</code> complete.",
        reply_markup=await back_to_deal(deal_id),
    )


@dp.callback_query_handler(text_startswith="open_deal:", state="*")
async def open_deal(call: CallbackQuery, state: FSMContext):
    await state.finish()
    deal_id = call.data.split(":")[1]

    user = call.from_user

    await call.message.delete()

    linked_deal = await db.get_deal(deal_id=deal_id)
    if linked_deal is not None:
        msg = await get_deal_details(deal_id)
        if (
            linked_deal["seller_id"] == user.id
            or linked_deal["client_id"] == user.id
            or user.id in get_admins()
        ):
            await call.message.answer(msg, reply_markup=await open_deal_kb(deal_id, user.id))
        else:
            if linked_deal["status"] == "unclaimed" and None in (
                linked_deal["client_id"],
                linked_deal["seller_id"],
            ):
                await call.message.answer(msg, reply_markup=await open_deal_unclaimed_kb(deal_id))
    else:
        await call.message.answer("❗ Deal not found.", reply_markup=await back_to_user_menu_kb())


@dp.callback_query_handler(text_startswith="deal_done:", state="*")
async def deal_done(call: CallbackQuery, state: FSMContext):
    await state.finish()
    deal_id = call.data.split(":")[1]

    deal = await db.get_deal(deal_id=deal_id)
    await call.message.delete()

    if deal["status"] == "completed" or deal["status"] == "active":
        await call.message.answer(
            f"❓ Confirm completion of deal #<code>{deal_id}</code>? "
            f"\n❗ The payout is scheduled for 30 minutes after confirmation."
            f"\n❗ During that time, "
            f"you can open a dispute if anything is wrong.",
            reply_markup=await confirm_deal_done_kb(deal_id),
        )
    else:
        await call.message.answer(
            "❗ This deal is not active.", reply_markup=await back_to_deal(deal_id)
        )


@dp.callback_query_handler(text_startswith="confirm_deal_done:", state="*")
async def confirm_deal_done(call: CallbackQuery, state: FSMContext):
    await state.finish()
    deal_id = call.data.split(":")[1]
    try:
        deal = await transactions.confirm_completion(deal_id, call.from_user.id)
    except DealError as error:
        return await call.answer(str(error), show_alert=True)
    await call.message.delete()
    text = (
        f"Completion confirmed for deal #<code>{deal_id}</code>.\n"
        "The payout is scheduled for 30 minutes after confirmation. "
        "You can open a dispute during that time."
    )
    await call.message.answer(text, reply_markup=await back_to_deal(deal_id))
    await bot.send_message(deal["seller_id"], text, reply_markup=await back_to_deal(deal_id))


@dp.callback_query_handler(text="deals", state="*")
async def deals(call: CallbackQuery, state: FSMContext):
    await state.finish()
    await call.message.delete()
    user = call.from_user
    await call.message.answer(
        "<b>🧊 Your active deals and requests:</b>", reply_markup=await deals_kb(user.id)
    )
