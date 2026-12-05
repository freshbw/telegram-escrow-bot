from aiogram.types import InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder


async def need_to_pay_kb(deal_id):
    keyboard = InlineKeyboardBuilder()

    keyboard.row(InlineKeyboardButton(text="💳 Pay", callback_data=f"pay_for_deal:{deal_id}"))
    keyboard.row(InlineKeyboardButton(text="⚖ Open a dispute", callback_data=f"judge:{deal_id}"))

    return keyboard.as_markup()


async def payment_kb(deal_id):
    keyboard = InlineKeyboardBuilder()
    kb = [
        InlineKeyboardButton(text="USDT", callback_data=f"deal_payment:{deal_id}:USDT"),
        InlineKeyboardButton(text="BTC", callback_data=f"deal_payment:{deal_id}:BTC"),
        InlineKeyboardButton(text="USDC", callback_data=f"deal_payment:{deal_id}:USDC"),
        InlineKeyboardButton(text="ETH", callback_data=f"deal_payment:{deal_id}:ETH"),
        InlineKeyboardButton(text="TON", callback_data=f"deal_payment:{deal_id}:TON"),
    ]
    keyboard.row(kb[0], kb[1])
    keyboard.row(kb[2], kb[3])
    keyboard.row(kb[4])
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data=f"open_deal:{deal_id}"))

    return keyboard.as_markup()


async def deal_payment_kb(id, link, deal_id):
    keyboard = InlineKeyboardBuilder()

    keyboard.row(InlineKeyboardButton(text="💳 Pay with Crypto Bot", url=link))
    keyboard.row(
        InlineKeyboardButton(text="🔄 Check payment", callback_data=f"check_refill:{id}:{deal_id}")
    )

    return keyboard.as_markup()


async def fetch_pay_link_kb(deal_id, link, invoice_id):
    keyboard = InlineKeyboardBuilder()

    keyboard.row(InlineKeyboardButton(text="💳 Pay with Crypto Bot", url=link))
    keyboard.row(
        InlineKeyboardButton(
            text="🔄 Check payment", callback_data=f"check_refill:{invoice_id}:{deal_id}"
        )
    )
    keyboard.row(
        InlineKeyboardButton(
            text="💳 Pay in another currency", callback_data=f"new_pay_link:{deal_id}"
        )
    )
    keyboard.row(InlineKeyboardButton(text="🔙 Back", callback_data=f"open_deal:{deal_id}"))

    return keyboard.as_markup()
