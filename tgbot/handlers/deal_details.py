from html import escape

from aiogram.utils import deep_linking

from tgbot.data.config import DEAL_STATUS_LABELS
from tgbot.data.loader import bot, db, settings
from tgbot.services.deal_transactions import total_due
from tgbot.utils.other_functions import get_rate


async def get_deal_details(deal_id):
    deal = await db.get_deal(deal_id=deal_id)
    buyer_profile = await db.get_user(id=deal["client_id"])
    rating = await get_rate(deal["seller_id"])
    seller_profile = await db.get_user(id=deal["seller_id"])
    deal_terms = escape(deal["description"])
    deal_sum = deal["price"]
    deal_id = deal["deal_id"]

    if seller_profile is not None:
        seller = f"<code>{seller_profile['username']}</code> | <code>{seller_profile['id']}</code>"
        seller_rating = f"<code>{rating}</code>"
        seller_sells = f"<code>{seller_profile['total_sell']}</code> (<code>${seller_profile['total_sell_sum']}</code>)"
    else:
        seller = "-"
        seller_rating = "-"
        seller_sells = "-"
    if buyer_profile is not None:
        buyer = f"<code>{buyer_profile['username']}</code> | <code>{buyer_profile['id']}</code>"
        buyer_buys = f"<code>{buyer_profile['total_buy']}</code> (<code>${buyer_profile['total_buy_sum']}</code>)"
    else:
        buyer = "-"
        buyer_buys = "-"

    link_to_deal = await deep_linking.create_start_link(bot, deal_id, encode=True)
    status = DEAL_STATUS_LABELS.get(deal["status"], "")

    sum_to_pay = total_due(deal["price"], settings.commission)
    return f"""🧊 <b>Deal #<code>{deal_id}</code></b>
⚙ Status: {status}

📑 Deal terms:
<blockquote>{deal_terms}</blockquote>

💰 Deal amount: <code>${deal_sum}</code> (<code>${sum_to_pay}</code> including fees)


<b>👥 Participants:</b>
💼 Seller: {seller}
○ ⭐ Rating: {seller_rating}
○ 💼 Sales: {seller_sells}

🛍 Buyer: {buyer}
○ 🛍 Purchases: {buyer_buys}

🔗 Deal link: {link_to_deal}
"""
