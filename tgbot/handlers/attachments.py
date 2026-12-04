import logging
from html import escape

from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, ContentType, Message
from aiogram.utils.exceptions import TelegramAPIError

from tgbot.data.loader import dp, transactions
from tgbot.keyboards.deals import back_to_deal
from tgbot.services.deal_transactions import AttachmentKind, Attachments, DealError
from tgbot.states.user_states import UserDeal
from tgbot.utils.utils_functions import get_admins

logger = logging.getLogger(__name__)


async def send_deal_attachments(message: Message, contents: Attachments) -> None:
    attachment_messages = (
        (message.answer_photo, contents.get("photos", [])),
        (message.answer_document, contents.get("documents", [])),
        (
            message.answer,
            (f"<blockquote>{escape(text)}</blockquote>" for text in contents.get("text", [])),
        ),
        (message.answer_video, contents.get("videos", [])),
    )
    for send, values in attachment_messages:
        for value in values:
            try:
                await send(value)
            except TelegramAPIError:
                logger.warning("Telegram could not deliver a deal attachment.")


@dp.callback_query_handler(text_startswith="add_attachments:", state="*")
async def add_attachments(call: CallbackQuery, state: FSMContext):
    deal_id = call.data.split(":", 1)[1]
    try:
        contents = await transactions.begin_attachment_upload(deal_id, call.from_user.id)
    except DealError as error:
        return await call.answer(str(error), show_alert=True)

    await state.finish()
    await send_deal_attachments(call.message, contents)
    await call.message.delete()
    await call.message.answer(
        "Send a file or message to attach to the deal.", reply_markup=await back_to_deal(deal_id)
    )
    await state.update_data(deal_id=deal_id)
    await UserDeal.here_add_attachments.set()


@dp.message_handler(
    content_types=[ContentType.PHOTO, ContentType.DOCUMENT, ContentType.TEXT, ContentType.VIDEO],
    state=UserDeal.here_add_attachments,
)
async def here_add_attachments(message: Message, state: FSMContext):
    deal_id = (await state.get_data()).get("deal_id")
    if deal_id is None:
        await state.finish()
        return await message.answer("Open the deal again to add an attachment.")

    kind: AttachmentKind
    if message.photo:
        kind, value = "photos", message.photo[-1].file_id
    elif message.document:
        kind, value = "documents", message.document.file_id
    elif message.video:
        kind, value = "videos", message.video.file_id
    elif message.text:
        kind, value = "text", message.text
    else:
        return await message.answer("Send a photo, document, video, or text message.")

    try:
        await transactions.add_attachment(deal_id, message.from_user.id, kind, value)
    except DealError as error:
        await state.finish()
        return await message.answer(str(error))

    await message.delete()
    await message.answer(
        "Your attachment was added to the deal.", reply_markup=await back_to_deal(deal_id)
    )


@dp.callback_query_handler(text_startswith="attachments:", state="*")
async def attachments(call: CallbackQuery, state: FSMContext):
    deal_id = call.data.split(":", 1)[1]
    try:
        contents = await transactions.view_attachments(deal_id, call.from_user.id, get_admins())
    except DealError as error:
        return await call.answer(str(error), show_alert=True)

    await state.finish()
    await call.message.delete()
    await send_deal_attachments(call.message, contents)
    await call.message.answer(
        text=f"Attachments for deal #<code>{deal_id}</code>",
        reply_markup=await back_to_deal(deal_id),
    )
