import asyncio
import logging

import colorama
from apscheduler.triggers.interval import IntervalTrigger

from tgbot.data.config import BOT_NAME
from tgbot.data.loader import bot, db, scheduler, settings
from tgbot.data.migrations import require_current_schema
from tgbot.handlers import dp
from tgbot.handlers.payments import make_all_payments

logging.basicConfig(
    format="%(filename)s [LINE:%(lineno)d] #%(levelname)-8s [%(asctime)s]  %(message)s",
    level=logging.INFO,
)
colorama.init()


async def main() -> None:
    try:
        await require_current_schema(db.engine)
        await db.require_crypto_pay_network(settings.crypto_pay_network)
        await bot.delete_webhook(drop_pending_updates=True)
        scheduler.add_job(make_all_payments, IntervalTrigger(minutes=1))
        scheduler.start()
        print(colorama.Fore.GREEN + "=======================")
        print(colorama.Fore.RED + f"{BOT_NAME} started")
        print(colorama.Fore.RESET)
        await dp.start_polling(bot, close_bot_session=False, tasks_shutdown_timeout=25)
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)
        try:
            await bot.session.close()
        finally:
            await db.close()


if __name__ == "__main__":
    asyncio.run(main())
