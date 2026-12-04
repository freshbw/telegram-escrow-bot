import time
from datetime import UTC, datetime

from tgbot.data.loader import bot, settings


# Return the current Unix timestamp.
def get_unix(full=False):
    return time.time_ns() if full else int(time.time())


# Return the current date and time as a formatted string.
def get_date() -> str:
    return datetime.now(UTC).astimezone().strftime("%d.%m.%Y %H:%M:%S")


# Return the configured administrator IDs.
def get_admins() -> list[int]:
    return list(settings.admin_ids)


def convert_time(time, type):
    amount = int(time)
    if type in ("seconds", "hours", "days", "weeks", "months", "years"):
        return type.removesuffix("s") if abs(amount) == 1 else type


async def send_admins(msg, channel, photo=None, file=None):
    channel_id = settings.logs_channel_id
    recipients = (channel_id,) if channel_id is not None and channel else get_admins()
    for recipient in recipients:
        if photo:
            await bot.send_photo(chat_id=recipient, photo=photo, caption=msg)
        elif file:
            await bot.send_document(chat_id=recipient, document=file, caption=msg)
        else:
            await bot.send_message(chat_id=recipient, text=msg)
