from datetime import datetime

from aiogram.types import InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder

from tgbot.data.loader import db
from tgbot.services.deal_transactions import ruling_deadline_id, utc_now
from tgbot.utils.utils_functions import get_admins


async def search_or_link_kb():
    keyboard = InlineKeyboardBuilder()

    keyboard.row(InlineKeyboardButton(text="🔍 Find a user", callback_data="search"))
    keyboard.row(InlineKeyboardButton(text="📜 Create a deal", callback_data="create_deal_now"))
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu"))

    return keyboard.as_markup()


async def choose_deal_role_kb():
    keyboard = InlineKeyboardBuilder()

    keyboard.row(
        InlineKeyboardButton(text="I'm the seller", callback_data="create_deal_now:seller")
    )
    keyboard.row(InlineKeyboardButton(text="I'm the buyer", callback_data="create_deal_now:buyer"))
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu"))

    return keyboard.as_markup()


async def create_deal_kb():
    keyboard = InlineKeyboardBuilder()

    keyboard.row(InlineKeyboardButton(text="✔ Create a deal", callback_data="confirm_deal_create"))
    keyboard.row(InlineKeyboardButton(text="❌ Cancel", callback_data="back_to_start_menu"))

    return keyboard.as_markup()


async def target_deal_kb(deal_id, user_role):
    keyboard = InlineKeyboardBuilder()

    keyboard.row(
        InlineKeyboardButton(text="✅ Accept deal", callback_data=f"accept_deal_confirm:{deal_id}")
    )
    keyboard.row(
        InlineKeyboardButton(
            text="❌ Decline deal", callback_data=f"decline_deal_confirm:{deal_id}"
        )
    )

    return keyboard.as_markup()


def cancel_ruling_button(deal_id: str, deadline: datetime) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text="↩ Cancel decision",
        callback_data=f"cancel_ruling:{deal_id}:{ruling_deadline_id(deadline)}",
    )


async def open_deal_kb(deal_id, user_id):
    keyboard = InlineKeyboardBuilder()

    deal = await db.get_deal(deal_id=deal_id)
    payout = await db.get_payout(deal_id) if deal["status"] == "unpaid" else None
    ruled_payout = payout if payout and payout["dispute_winner"] is not None else None

    if user_id in get_admins():
        keyboard.row(
            InlineKeyboardButton(
                text="🗓 Deal and payment dates", callback_data=f"deal_dates:{deal_id}"
            )
        )
        if deal["status"] == "disputed":
            keyboard.row(
                InlineKeyboardButton(
                    text="⚖ Resolve dispute", callback_data=f"deal_judge:{deal_id}"
                )
            )
            keyboard.row(
                InlineKeyboardButton(text="📎 Attachments", callback_data=f"attachments:{deal_id}")
            )
        elif deal["status"] in ("claimed", "active", "completed", "unpaid"):
            if ruled_payout is None:
                keyboard.row(
                    InlineKeyboardButton(
                        text="❄ Place on hold", callback_data=f"admin_judge:{deal_id}"
                    )
                )
            elif ruled_payout["status"] == "pending" and utc_now() < ruled_payout["due_at"]:
                keyboard.row(cancel_ruling_button(deal_id, ruled_payout["due_at"]))
            keyboard.row(
                InlineKeyboardButton(text="📎 Attachments", callback_data=f"attachments:{deal_id}")
            )
        keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu"))
    else:
        if user_id == deal["seller_id"]:
            if deal["status"] in ("completed", "unpaid", "claimed"):
                if ruled_payout is None:
                    keyboard.row(
                        InlineKeyboardButton(
                            text="⚖ Open a dispute", callback_data=f"judge:{deal_id}"
                        )
                    )
                keyboard.row(
                    InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu")
                )
            elif deal["status"] == "closed" or deal["status"] == "disputed":
                keyboard.row(
                    InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu")
                )
            elif deal["status"] == "unclaimed" and deal["creator_id"] != user_id:
                keyboard.row(
                    InlineKeyboardButton(
                        text="✅ Accept deal", callback_data=f"accept_deal_confirm:{deal_id}"
                    )
                )
            elif (
                deal["status"] == "unclaimed"
                and user_id == (deal["client_id"] or deal["seller_id"])
                and deal["creator_id"] != user_id
            ):
                keyboard.row(
                    InlineKeyboardButton(
                        text="✅ Accept deal", callback_data=f"accept_deal_confirm:{deal_id}"
                    )
                )
                keyboard.row(
                    InlineKeyboardButton(
                        text="❌ Decline deal", callback_data=f"decline_deal_confirm:{deal_id}"
                    )
                )
            elif deal["status"] == "unclaimed" and deal["creator_id"] == user_id:
                keyboard.row(
                    InlineKeyboardButton(
                        text="🗑 Delete deal", callback_data=f"delete_deal:{deal_id}"
                    )
                )
            elif deal["status"] == "active":
                keyboard.row(
                    InlineKeyboardButton(text="⚖ Open a dispute", callback_data=f"judge:{deal_id}")
                )
                keyboard.row(
                    InlineKeyboardButton(
                        text="📎 Add attachments", callback_data=f"add_attachments:{deal_id}"
                    )
                )
                keyboard.row(
                    InlineKeyboardButton(
                        text="✅ Mark as complete", callback_data=f"deal_completed:{deal_id}"
                    )
                )
                keyboard.row(
                    InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu")
                )
        if user_id == deal["client_id"]:
            if deal["status"] == "unpaid":
                if ruled_payout is None:
                    keyboard.row(
                        InlineKeyboardButton(
                            text="⚖ Open a dispute", callback_data=f"judge:{deal_id}"
                        )
                    )
                keyboard.row(
                    InlineKeyboardButton(
                        text="📎 Attachments", callback_data=f"attachments:{deal_id}"
                    )
                )
                keyboard.row(
                    InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu")
                )
            elif deal["status"] == "closed" and await db.get_feedback(deal_id=deal_id) is None:
                keyboard.row(
                    InlineKeyboardButton(
                        text="⭐ Leave a review", callback_data=f"add_feedback:{deal_id}"
                    )
                )
                keyboard.row(
                    InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu")
                )
            elif deal["status"] == "closed":
                keyboard.row(
                    InlineKeyboardButton(
                        text="📎 Attachments", callback_data=f"attachments:{deal_id}"
                    )
                )
                keyboard.row(
                    InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu")
                )
            elif deal["status"] == "disputed" or deal["status"] == "closed":
                keyboard.row(
                    InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu")
                )
            elif deal["status"] == "claimed":
                keyboard.row(
                    InlineKeyboardButton(text="💳 Pay", callback_data=f"fetch_pay_link:{deal_id}")
                )
                keyboard.row(
                    InlineKeyboardButton(text="⚖ Open a dispute", callback_data=f"judge:{deal_id}")
                )
                keyboard.row(
                    InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu")
                )
            elif deal["status"] == "active" or deal["status"] == "completed":
                keyboard.row(
                    InlineKeyboardButton(
                        text="✅ Confirm completion", callback_data=f"deal_done:{deal_id}"
                    )
                )
                keyboard.row(
                    InlineKeyboardButton(text="⚖ Open a dispute", callback_data=f"judge:{deal_id}")
                )
                keyboard.row(
                    InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu")
                )
            elif deal["status"] == "unclaimed" and deal["creator_id"] == user_id:
                keyboard.row(
                    InlineKeyboardButton(
                        text="🗑 Delete deal", callback_data=f"delete_deal:{deal_id}"
                    )
                )
            elif deal["status"] == "unclaimed" and deal["creator_id"] != user_id:
                keyboard.row(
                    InlineKeyboardButton(
                        text="✅ Accept deal", callback_data=f"accept_deal_confirm:{deal_id}"
                    )
                )
            elif (
                deal["status"] == "unclaimed"
                and user_id == (deal["client_id"] or deal["seller_id"])
                and deal["creator_id"] != user_id
            ):
                keyboard.row(
                    InlineKeyboardButton(
                        text="✅ Accept deal", callback_data=f"accept_deal_confirm:{deal_id}"
                    )
                )
                keyboard.row(
                    InlineKeyboardButton(
                        text="❌ Decline deal", callback_data=f"decline_deal_confirm:{deal_id}"
                    )
                )
            elif deal["status"] == "closed" or deal["status"] == "disputed":
                keyboard.row(
                    InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu")
                )

    return keyboard.as_markup()


async def open_deal_unclaimed_kb(deal_id):
    keyboard = InlineKeyboardBuilder()

    keyboard.row(
        InlineKeyboardButton(text="✅ Accept deal", callback_data=f"accept_deal_confirm:{deal_id}")
    )
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu"))

    return keyboard.as_markup()


async def decline_deal_confirm_kb(deal_id):
    keyboard = InlineKeyboardBuilder()

    keyboard.row(
        InlineKeyboardButton(text="❌ Decline deal", callback_data=f"decline_deal:{deal_id}")
    )
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data=f"open_deal:{deal_id}"))

    return keyboard.as_markup()


async def accept_deal_confirm_kb(deal_id):
    keyboard = InlineKeyboardBuilder()

    keyboard.row(
        InlineKeyboardButton(text="✅ Accept deal", callback_data=f"accept_deal:{deal_id}")
    )
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data=f"open_deal:{deal_id}"))

    return keyboard.as_markup()


async def back_to_deal(deal_id):
    keyboard = InlineKeyboardBuilder()

    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data=f"open_deal:{deal_id}"))

    return keyboard.as_markup()


async def confirm_deal_done_kb(deal_id):
    keyboard = InlineKeyboardBuilder()

    keyboard.row(
        InlineKeyboardButton(
            text="✅ Confirm completion", callback_data=f"confirm_deal_done:{deal_id}"
        )
    )
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data=f"open_deal:{deal_id}"))

    return keyboard.as_markup()


async def deals_kb(user_id):
    keyboard = InlineKeyboardBuilder()

    deals = await db.user_deals(user_id)

    deal_emojis = {
        "unpaid": "⌚",
        "claimed": "✅",
        "active": "👷‍♀️",
        "completed": "👜",
        "closed": "❌",
        "disputed": "⚖",
        "unclaimed": "🎭",
    }

    for deal in deals:
        if deal["status"] == "closed":
            continue
        status = deal_emojis.get(deal["status"], "🧊")
        keyboard.row(
            InlineKeyboardButton(
                text=f"{status} Deal #{deal['deal_id']}",
                callback_data=f"open_deal:{deal['deal_id']}",
            )
        )

    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu"))

    return keyboard.as_markup()


async def deal_closed_kb(deal_id):
    keyboard = InlineKeyboardBuilder()

    keyboard.row(
        InlineKeyboardButton(text="⭐ Leave a review", callback_data=f"add_feedback:{deal_id}")
    )
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data="back_to_start_menu"))

    return keyboard.as_markup()
