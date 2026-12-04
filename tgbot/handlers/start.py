from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils import deep_linking

from tgbot.data.config import BOT_NAME
from tgbot.data.loader import db, dp, settings
from tgbot.filters.filters import IsBan
from tgbot.keyboards.deals import open_deal_kb, open_deal_unclaimed_kb
from tgbot.keyboards.navigation import back_to_user_menu_kb, user_menu
from tgbot.utils.utils_functions import get_admins

from .deal_details import get_deal_details


@dp.callback_query_handler(IsBan(), state="*")
async def is_ban(call: CallbackQuery, state: FSMContext):
    await state.finish()
    await call.answer("You are blocked from using this bot.")


@dp.message_handler(commands=["start"], state="*")
async def main_start(message: Message, state: FSMContext):
    await state.finish()

    user = message.from_user

    try:
        deal_id = deep_linking.decode_payload(message.get_args() or "")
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


@dp.callback_query_handler(text="back_to_start_menu", state="*")
async def back_to_start_menu(call: CallbackQuery, state: FSMContext):
    await state.finish()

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


@dp.callback_query_handler(text="support", state="*")
async def support(call: CallbackQuery, state: FSMContext):
    await state.finish()

    await call.message.delete()
    await call.message.answer(settings.support_message, reply_markup=await back_to_user_menu_kb())
