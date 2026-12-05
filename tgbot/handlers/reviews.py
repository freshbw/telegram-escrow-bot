from decimal import Decimal
from html import escape

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from aiogram.types import LinkPreviewOptions, Message

from tgbot.data.loader import bot, db
from tgbot.handlers.callbacks import MessageCallback
from tgbot.keyboards.navigation import back_to_user_menu_kb
from tgbot.keyboards.profiles import review_pages_kb
from tgbot.states.user_states import UserDeal
from tgbot.utils.other_functions import is_number


def format_review_pages(reviews) -> list[str]:
    body_limit = 3800  # Leave room for the heading under Telegram's 4096-character limit.
    pages: list[str] = []
    entries: list[str] = []
    body_length = 0
    for review in reviews:
        rating = f"⭐ {review['rate']:g}/5"
        text = review["text"]
        chunk_size = body_limit - len(rating) - 3
        for offset in range(0, len(text) or 1, chunk_size):
            chunk = text[offset : offset + chunk_size]
            entry_length = len(rating) + len(chunk) + 3  # Newline and entry separator.
            if body_length + entry_length > body_limit:
                pages.append("\n\n".join(entries))
                entries = []
                body_length = 0
            entries.append(f"<b>{rating}</b>\n{escape(chunk)}")
            body_length += entry_length
    if entries:
        pages.append("\n\n".join(entries))
    return pages


router = Router(name=__name__)


@router.callback_query(F.data.startswith("open_feedback:"))
async def open_feedback(call: MessageCallback, state: FSMContext):
    target, separator, requested_page = call.data.removeprefix("open_feedback:").partition(":")
    try:
        user_id = int(target)
        page = int(requested_page) if separator else 1
    except ValueError:
        return await call.answer("Invalid review link.", show_alert=True)
    if not 0 < user_id < 2**63 or page < 1:
        return await call.answer("Invalid review link.", show_alert=True)

    user = await db.get_user(id=user_id)
    if user is None:
        return await call.answer("User not found.", show_alert=True)

    pages = format_review_pages(await db.user_feedback(user_id)) or ["No reviews yet."]
    if page > len(pages):
        return await call.answer("This review page is unavailable.", show_alert=True)

    username = escape(user["username"] or str(user_id))
    heading = f"✍️ <b>Reviews for {username}</b>"
    if len(pages) > 1:
        heading += f" ({page}/{len(pages)})"
    text = f"{heading}\n\n{pages[page - 1]}"
    keyboard = review_pages_kb(user_id, page, len(pages))
    preview = LinkPreviewOptions(is_disabled=True)

    await state.clear()
    if separator:
        try:
            await call.message.edit_text(text, reply_markup=keyboard, link_preview_options=preview)
        except TelegramBadRequest as error:
            if "message is not modified" not in error.message.lower():
                raise
    else:
        await call.message.answer(text, reply_markup=keyboard, link_preview_options=preview)
        await call.message.delete()
    await call.answer()


@router.callback_query(F.data.startswith("add_feedback:"))
async def add_feedback(call: MessageCallback, state: FSMContext):
    await state.clear()
    deal_id = call.data.split(":")[1]
    await call.message.delete()

    if await db.get_feedback(deal_id=deal_id) is not None:
        await call.message.answer(
            f"<b>🧊 You have already reviewed deal #</b><code>{deal_id}</code>",
            reply_markup=await back_to_user_menu_kb(),
        )

    await call.message.answer(
        f"<b>✍️ Write a review for deal #</b><code>{deal_id}</code>",
        reply_markup=await back_to_user_menu_kb(),
    )
    await state.update_data(deal_id=deal_id)
    await state.set_state(UserDeal.here_add_feedback)


@router.message(UserDeal.here_add_feedback, F.text)
async def here_add_feedback(message: Message, state: FSMContext):
    await message.delete()
    data = await state.get_data()
    deal_id = data["deal_id"]
    await state.clear()
    await message.answer(
        f"<b>🧊 Rate the seller from 1 to 5 for deal #</b><code>{deal_id}</code>",
        reply_markup=await back_to_user_menu_kb(),
    )
    await state.update_data(deal_id=deal_id)
    await state.update_data(feedback=message.text)
    await state.set_state(UserDeal.here_add_feedback_number)


@router.message(UserDeal.here_add_feedback_number, F.text)
async def here_add_feedback_number(message: Message, state: FSMContext):
    user, text = message.from_user, message.text
    if user is None or text is None:
        return
    await message.delete()
    data = await state.get_data()
    deal_id = data["deal_id"]
    feedback = data["feedback"]

    await state.clear()

    if not is_number(text):
        await message.answer(
            "<b>❗ Enter a rating from 1 to 5 and try again.</b>",
            reply_markup=await back_to_user_menu_kb(),
        )
        await state.update_data(deal_id=deal_id)
        await state.update_data(feedback=feedback)
        await state.set_state(UserDeal.here_add_feedback_number)
        return

    rating = Decimal(text)
    if 1 <= rating <= 5:
        deal = await db.get_deal(deal_id=deal_id)
        if deal is None or not await db.register_feedback(
            deal_id=deal_id,
            seller_id=deal["seller_id"],
            text=feedback,
            rate=rating,
            author_id=user.id,
        ):
            return await message.answer("This deal cannot be reviewed or already has a review.")
        await message.answer(
            f"<b>⭐ You reviewed deal #</b><code>{deal_id}</code> | {feedback} | ⭐ {text}/5",
            reply_markup=await back_to_user_menu_kb(),
        )

        await bot.send_message(
            chat_id=deal["seller_id"],
            text=f"<b>⭐ {user.mention_html()}"
            f" reviewed deal #</b><code>{deal_id}</code>"
            f" |✍️ {feedback} | ⭐ {text}/5",
        )
    else:
        await message.answer(
            "<b>❗ Enter a rating from 1 to 5 and try again.</b>",
            reply_markup=await back_to_user_menu_kb(),
        )
        await state.update_data(deal_id=deal_id)
        await state.update_data(feedback=feedback)
        await state.set_state(UserDeal.here_add_feedback_number)
