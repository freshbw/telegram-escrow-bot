from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from tgbot.data.loader import bot, transactions
from tgbot.handlers.callbacks import MessageCallback
from tgbot.keyboards.admin import confrim_judge, confrim_judge_no_refill_kb
from tgbot.keyboards.deals import back_to_deal, cancel_ruling_button
from tgbot.services.deal_transactions import DISPUTE_PAYOUT_DELAY_MINUTES, DealError
from tgbot.states.user_states import Admin
from tgbot.utils.utils_functions import get_admins, send_admins

router = Router(name=__name__)


@router.callback_query(F.data.startswith("deal_judge:"))
async def deal_judge(call: MessageCallback, state: FSMContext):
    deal_id = call.data.split(":", 1)[1]
    try:
        await transactions.review_dispute(deal_id, call.from_user.id, get_admins())
    except DealError as error:
        return await call.answer(str(error), show_alert=True)
    await state.clear()
    await call.message.delete()
    await call.message.answer(
        f"Enter your decision for deal #<code>{deal_id}</code>:",
        reply_markup=await back_to_deal(deal_id),
    )
    await state.set_state(Admin.here_judge)
    await state.update_data(judge_deal_id=deal_id)


@router.message(Admin.here_judge, F.text)
async def here_judge(message: Message, state: FSMContext):
    user = message.from_user
    if user is None:
        return
    deal_id = (await state.get_data()).get("judge_deal_id")
    if deal_id is None:
        return await message.answer("Open the dispute again to record a decision.")
    try:
        paid = await transactions.review_dispute(deal_id, user.id, get_admins())
    except DealError as error:
        await state.clear()
        return await message.answer(str(error))
    if not message.text:
        return await message.answer("Enter a decision as a text message.")
    await state.clear()
    await state.update_data(judge=message.text, judge_deal_id=deal_id)
    await message.delete()
    if paid:
        await message.answer(
            "Choose who should receive the funds:", reply_markup=await confrim_judge(deal_id)
        )
    else:
        await message.answer(
            "No payment was recorded. How should this dispute be resolved?",
            reply_markup=await confrim_judge_no_refill_kb(deal_id),
        )


@router.callback_query(F.data.startswith("confirm_judge:"))
async def confirm_judge(call: MessageCallback, state: FSMContext):
    try:
        _, deal_id, winner = call.data.split(":")
    except ValueError:
        return await call.answer("Invalid dispute decision.", show_alert=True)
    data = await state.get_data()
    decision = data.get("judge")
    if (
        data.get("judge_deal_id") != deal_id
        or not isinstance(decision, str)
        or not decision.strip()
    ):
        return await call.answer("Open the dispute again to record a decision.", show_alert=True)
    try:
        deal = await transactions.resolve_dispute(
            deal_id, call.from_user.id, get_admins(), winner, decision
        )
    except DealError as error:
        return await call.answer(str(error), show_alert=True)
    await state.clear()
    await call.answer("Dispute resolved.")
    keyboard = InlineKeyboardBuilder.from_markup(await back_to_deal(deal_id))
    keyboard.row(cancel_ruling_button(deal_id, deal["payout_due_at"]))
    await call.message.edit_text(
        "Dispute resolved. "
        f"You can cancel this decision within {DISPUTE_PAYOUT_DELAY_MINUTES} minutes.",
        reply_markup=keyboard.as_markup(),
    )
    for recipient in (deal["seller_id"], deal["client_id"]):
        await bot.send_message(
            recipient,
            f"🧊 Dispute resolved for deal #<code>{deal_id}</code>.\n"
            f"Decision: {escape(decision.strip())}\n"
            f"The bot will send the payout check to the {winner} "
            f"after the {DISPUTE_PAYOUT_DELAY_MINUTES}-minute cancellation window.",
            reply_markup=await back_to_deal(deal_id),
        )


@router.callback_query(F.data.startswith("cancel_ruling:"))
async def cancel_ruling(call: MessageCallback):
    try:
        _, deal_id, deadline = call.data.split(":")
        deadline_id = int(deadline)
    except ValueError:
        return await call.answer("Invalid dispute decision.", show_alert=True)
    try:
        deal = await transactions.cancel_dispute_resolution(
            deal_id, call.from_user.id, get_admins(), deadline_id
        )
    except DealError as error:
        return await call.answer(str(error), show_alert=True)
    await call.answer("Decision cancelled.")
    text = (
        f"An administrator cancelled the decision for deal #<code>{escape(deal_id)}</code>. "
        "The dispute is open again and the payout is paused."
    )
    keyboard = await back_to_deal(deal_id)
    await call.message.edit_text(text, reply_markup=keyboard)
    for recipient in (deal["seller_id"], deal["client_id"]):
        if recipient is not None and recipient != call.from_user.id:
            await bot.send_message(recipient, text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("admin_judge:"))
@router.callback_query(F.data.startswith("judge:"))
async def open_dispute(call: MessageCallback, state: FSMContext):
    await state.clear()
    action, deal_id = call.data.split(":", 1)
    try:
        deal = await transactions.open_dispute(
            deal_id,
            call.from_user.id,
            get_admins(),
            admin_action=action == "admin_judge",
        )
    except DealError as error:
        return await call.answer(str(error), show_alert=True)
    await call.message.delete()
    await call.message.answer(
        f"Deal #<code>{deal_id}</code> is now in dispute.", reply_markup=await back_to_deal(deal_id)
    )
    for recipient in (deal["seller_id"], deal["client_id"]):
        if recipient is not None and recipient != call.from_user.id:
            await bot.send_message(
                recipient,
                f"Deal #<code>{deal_id}</code> is now in dispute.",
                reply_markup=await back_to_deal(deal_id),
            )
    await send_admins(f"Deal #<code>{deal_id}</code> is now in dispute.", channel=True)


@router.callback_query(F.data.startswith("confrim_judge_no_refill:"))
async def confrim_judge_no_refill(call: MessageCallback, state: FSMContext):
    try:
        _, deal_id, resolution = call.data.split(":")
    except ValueError:
        return await call.answer("Invalid dispute decision.", show_alert=True)
    data = await state.get_data()
    decision = data.get("judge")
    if (
        data.get("judge_deal_id") != deal_id
        or not isinstance(decision, str)
        or not decision.strip()
    ):
        return await call.answer("Open the dispute again to record a decision.", show_alert=True)
    try:
        deal = await transactions.resolve_unpaid_dispute(
            deal_id, call.from_user.id, get_admins(), resolution
        )
    except DealError as error:
        return await call.answer(str(error), show_alert=True)
    await state.clear()
    await call.answer("Dispute resolved.")
    outcome = "deleted" if resolution == "delete" else "reopened"
    heading = f"An administrator {outcome} deal #<code>{escape(deal_id)}</code>.\nDecision: "
    decision = decision.strip()
    chunk_size = 4096 - len(heading)
    messages = [escape(decision[i : i + chunk_size]) for i in range(0, len(decision), chunk_size)]
    messages[0] = heading + messages[0]
    for recipient in (deal["seller_id"], deal["client_id"]):
        if recipient is not None:
            for text in messages:
                await bot.send_message(recipient, text)
