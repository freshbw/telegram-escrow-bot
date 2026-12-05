import logging
from html import escape

from aiogram import F, Router
from aiogram.enums import ContentType
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from tgbot.data.loader import transactions
from tgbot.handlers.callbacks import MessageCallback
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


router = Router(name=__name__)


@router.callback_query(F.data.startswith("add_attachments:"))
async def add_attachments(call: MessageCallback, state: FSMContext):
    deal_id = call.data.split(":", 1)[1]
    try:
        contents = await transactions.begin_attachment_upload(deal_id, call.from_user.id)
    except DealError as error:
        return await call.answer(str(error), show_alert=True)

    await state.clear()
    await send_deal_attachments(call.message, contents)
    await call.message.delete()
    await call.message.answer(
        "Send a file or message to attach to the deal.", reply_markup=await back_to_deal(deal_id)
    )
    await state.update_data(deal_id=deal_id)
    await state.set_state(UserDeal.here_add_attachments)


@router.message(
    UserDeal.here_add_attachments,
    F.content_type.in_(
        {ContentType.PHOTO, ContentType.DOCUMENT, ContentType.TEXT, ContentType.VIDEO}
    ),
)
async def here_add_attachments(message: Message, state: FSMContext):
    user = message.from_user
    if user is None:
        return
    deal_id = (await state.get_data()).get("deal_id")
    if deal_id is None:
        await state.clear()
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
        await transactions.add_attachment(deal_id, user.id, kind, value)
    except DealError as error:
        await state.clear()
        return await message.answer(str(error))

    await message.delete()
    await message.answer(
        "Your attachment was added to the deal.", reply_markup=await back_to_deal(deal_id)
    )


@router.callback_query(F.data.startswith("attachments:"))
async def attachments(call: MessageCallback, state: FSMContext):
    deal_id = call.data.split(":", 1)[1]
    try:
        contents = await transactions.view_attachments(deal_id, call.from_user.id, get_admins())
    except DealError as error:
        return await call.answer(str(error), show_alert=True)

    await state.clear()
    await call.message.delete()
    await send_deal_attachments(call.message, contents)
    await call.message.answer(
        text=f"Attachments for deal #<code>{deal_id}</code>",
        reply_markup=await back_to_deal(deal_id),
    )
