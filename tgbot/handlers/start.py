from aiogram import F, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from aiogram.utils import deep_linking

from tgbot.data.config import BOT_NAME
from tgbot.data.loader import db, settings
from tgbot.filters.filters import IsBan
from tgbot.handlers.callbacks import MessageCallback
from tgbot.keyboards.deals import open_deal_kb, open_deal_unclaimed_kb
from tgbot.keyboards.navigation import back_to_user_menu_kb, user_menu
from tgbot.utils.utils_functions import get_admins

from .deal_details import get_deal_details

router = Router(name=__name__)


@router.callback_query(IsBan())
async def is_ban(call: MessageCallback, state: FSMContext):
    await state.clear()
    await call.answer("You are blocked from using this bot.")


@router.message(CommandStart(), F.text)
async def main_start(message: Message, state: FSMContext, command: CommandObject):
    user = message.from_user
    if user is None:
        return
    await state.clear()

    try:
        deal_id = deep_linking.decode_payload(command.args or "")
    except ValueError:
        deal_id = ""
    if deal_id:
        linked_deal = await db.get_deal(deal_id=deal_id)
        if linked_deal is None:
            await message.answer("❗ Deal not found.", reply_markup=await back_to_user_menu_kb())
        elif (
            user.id in (linked_deal["seller_id"], linked_deal["client_id"])
            or user.id in get_admins()
        ):
            await message.answer(
                await get_deal_details(deal_id), reply_markup=await open_deal_kb(deal_id, user.id)
            )
        elif linked_deal["status"] == "unclaimed" and None in (
            linked_deal["client_id"],
            linked_deal["seller_id"],
        ):
            await message.answer(
                await get_deal_details(deal_id), reply_markup=await open_deal_unclaimed_kb(deal_id)
            )
    else:
        if settings.start_photo == "-":
            await message.answer(
                f"🧊 Welcome to {BOT_NAME}!",
                reply_markup=await user_menu(user.id),
            )
        else:
            await message.answer_photo(
                photo=settings.start_photo,
                caption=f"🧊 Welcome to {BOT_NAME}! Service fee: {settings.commission * 100:g}%.",
                reply_markup=await user_menu(user.id),
            )


@router.callback_query(F.data == "back_to_start_menu")
async def back_to_start_menu(call: MessageCallback, state: FSMContext):
    await state.clear()

    await call.message.delete()
    if settings.start_photo == "-":
        await call.message.answer(
            f"🧊 Welcome to {BOT_NAME}! Service fee: {settings.commission * 100:g}%.",
            reply_markup=await user_menu(call.from_user.id),
        )
    else:
        await call.message.answer_photo(
            photo=settings.start_photo,
            caption=f"🧊 Welcome to {BOT_NAME}!",
            reply_markup=await user_menu(call.from_user.id),
        )


@router.callback_query(F.data == "support")
async def support(call: MessageCallback, state: FSMContext):
    await state.clear()

    await call.message.delete()
    await call.message.answer(settings.support_message, reply_markup=await back_to_user_menu_kb())
