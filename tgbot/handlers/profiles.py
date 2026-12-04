from pathlib import Path

from aiogram.dispatcher import FSMContext
from aiogram.types import CallbackQuery, InputFile, Message, UserProfilePhotos

from tgbot.data.loader import bot, db, dp
from tgbot.keyboards.navigation import back_to_user_menu_kb
from tgbot.keyboards.profiles import profile_kb, profile_user_kb, user_profile_kb
from tgbot.states.user_states import UserSearch
from tgbot.utils.other_functions import get_rate

DEFAULT_PROFILE_PHOTO = Path(__file__).resolve().parents[1] / "assets" / "default_profile.png"


def profile_photo(photos: UserProfilePhotos) -> str | InputFile:
    if photos.photos and photos.photos[0]:
        return photos.photos[0][-1].file_id
    return InputFile(DEFAULT_PROFILE_PHOTO)


@dp.callback_query_handler(text="profile", state="*")
async def profile(call: CallbackQuery, state: FSMContext):
    await state.finish()

    user_id = call.from_user.id
    user = await db.get_user(id=user_id)

    usertag = call.from_user.get_mention(as_html=True)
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


@dp.callback_query_handler(text="search", state="*")
async def search(call: CallbackQuery, state: FSMContext):
    await state.finish()
    await call.message.delete()
    await call.message.answer(
        "<b>🔎 Enter the @username of the person you want to find.</b>",
        reply_markup=await back_to_user_menu_kb(),
    )
    await UserSearch.here_search_tag.set()


@dp.message_handler(state=UserSearch.here_search_tag)
async def entered_search_tag(message: Message, state: FSMContext):
    await state.finish()

    if not message.text.startswith("@"):
        return await message.answer(f"<code>{message.text}</code> is not a valid @username.")
    else:
        user = await db.get_user(username=message.text.split("@")[1].lower())
        if user is None or user["is_ban"]:
            return await message.answer(
                f"❗ User <code>{message.text}</code> was not found.",
                reply_markup=await back_to_user_menu_kb(),
            )
        else:
            await message.answer(
                f"<b>User <code>{user['username']}</code> found.</b>",
                reply_markup=await user_profile_kb(user["id"]),
            )


@dp.callback_query_handler(text_startswith="user_profile", state="*")
async def user_profile(call: CallbackQuery, state: FSMContext):
    await state.finish()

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
