from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


async def need_to_pay_kb(deal_id):
    keyboard = InlineKeyboardMarkup()

    keyboard.add(InlineKeyboardButton("💳 Pay", callback_data=f"pay_for_deal:{deal_id}"))
    keyboard.add(InlineKeyboardButton("⚖ Open a dispute", callback_data=f"judge:{deal_id}"))

    return keyboard


async def payment_kb(deal_id):
    keyboard = InlineKeyboardMarkup()
    kb = [
        InlineKeyboardButton("USDT", callback_data=f"deal_payment:{deal_id}:USDT"),
        InlineKeyboardButton("BTC", callback_data=f"deal_payment:{deal_id}:BTC"),
        InlineKeyboardButton("USDC", callback_data=f"deal_payment:{deal_id}:USDC"),
        InlineKeyboardButton("ETH", callback_data=f"deal_payment:{deal_id}:ETH"),
        InlineKeyboardButton("TON", callback_data=f"deal_payment:{deal_id}:TON"),
    ]
    keyboard.add(kb[0], kb[1])
    keyboard.add(kb[2], kb[3])
    keyboard.add(kb[4])
    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data=f"open_deal:{deal_id}"))

    return keyboard


async def deal_payment_kb(id, link, deal_id):
    keyboard = InlineKeyboardMarkup()

    keyboard.add(InlineKeyboardButton("💳 Pay with Crypto Bot", url=link))
    keyboard.add(
        InlineKeyboardButton("🔄 Check payment", callback_data=f"check_refill:{id}:{deal_id}")
    )

    return keyboard


async def fetch_pay_link_kb(deal_id, link, invoice_id):
    keyboard = InlineKeyboardMarkup()

    keyboard.add(InlineKeyboardButton("💳 Pay with Crypto Bot", url=link))
    keyboard.add(
        InlineKeyboardButton(
            "🔄 Check payment", callback_data=f"check_refill:{invoice_id}:{deal_id}"
        )
    )
    keyboard.add(
        InlineKeyboardButton("💳 Pay in another currency", callback_data=f"new_pay_link:{deal_id}")
    )
    keyboard.add(InlineKeyboardButton("🔙 Back", callback_data=f"open_deal:{deal_id}"))

    return keyboard
