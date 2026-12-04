from decimal import Decimal, InvalidOperation
from secrets import token_hex

from tgbot.data.loader import db


def random_key():
    return token_hex(8)


async def get_rate(id):
    feedbacks = await db.user_feedback(id)
    if feedbacks:
        rating = round(sum(feedback["rate"] for feedback in feedbacks) / len(feedbacks), 1)
        return f"{rating}/5.0({len(feedbacks)})"
    return "0.0/5.0(0)"


def is_number(value):
    try:
        return Decimal(value).is_finite()
    except (InvalidOperation, TypeError):
        return False
