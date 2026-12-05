from pathlib import Path

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import FSInputFile, Message, UserProfilePhotos

from tgbot.data.loader import bot, db
from tgbot.handlers.callbacks import MessageCallback
from tgbot.keyboards.navigation import back_to_user_menu_kb
from tgbot.keyboards.profiles import profile_kb, profile_user_kb, user_profile_kb
from tgbot.states.user_states import UserSearch
from tgbot.utils.other_functions import get_rate

DEFAULT_PROFILE_PHOTO = Path(__file__).resolve().parents[1] / "assets" / "default_profile.png"


def profile_photo(photos: UserProfilePhotos) -> str | FSInputFile:
    if photos.photos and photos.photos[0]:
        return photos.photos[0][-1].file_id
    return FSInputFile(DEFAULT_PROFILE_PHOTO)


router = Router(name=__name__)


@router.callback_query(F.data == "profile")
async def profile(call: MessageCallback, state: FSMContext):
    await state.clear()

    user_id = call.from_user.id
    user = await db.get_user(id=user_id)

    usertag = call.from_user.mention_html()
    rating = await get_rate(user_id)

    msg = f"""🌴 {usertag}, here is your profile:

📟 Username: <code>{call.from_user.username}</code> | <code>{user_id}</code>
⭐ Your rating: <code>{rating}</code>

🛍 Purchases: <code>{user["total_buy"]}</code>, totaling <code>${user["total_buy_sum"]}</code>
💼 Sales: <code>{user["total_sell"]}</code>, totaling <code>${user["total_sell_sum"]}</code>
"""

    photos = await call.from_user.get_profile_photos(limit=1)
    photo = profile_photo(photos)

    await call.message.delete()
    await bot.send_photo(
        chat_id=call.from_user.id, caption=msg, photo=photo, reply_markup=await profile_kb()
    )


@router.callback_query(F.data == "search")
async def search(call: MessageCallback, state: FSMContext):
    await state.clear()
    await call.message.delete()
    await call.message.answer(
        "<b>🔎 Enter the @username of the person you want to find.</b>",
        reply_markup=await back_to_user_menu_kb(),
    )
    await state.set_state(UserSearch.here_search_tag)


@router.message(UserSearch.here_search_tag, F.text)
async def entered_search_tag(message: Message, state: FSMContext):
    text = message.text
    if text is None:
        return
    await state.clear()

    if not text.startswith("@"):
        return await message.answer(f"<code>{text}</code> is not a valid @username.")
    else:
        user = await db.get_user(username=text.split("@")[1].lower())
        if user is None or user["is_ban"]:
            return await message.answer(
                f"❗ User <code>{text}</code> was not found.",
                reply_markup=await back_to_user_menu_kb(),
            )
        else:
            await message.answer(
                f"<b>User <code>{user['username']}</code> found.</b>",
                reply_markup=await user_profile_kb(user["id"]),
            )


@router.callback_query(F.data.startswith("user_profile"))
async def user_profile(call: MessageCallback, state: FSMContext):
    await state.clear()

    user_id = int(call.data.split(":")[1])
    user = await db.get_user(id=user_id)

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
        reply_markup=await profile_user_kb(user_id),
    )
