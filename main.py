import logging

import colorama
from aiogram import Dispatcher, executor
from apscheduler.triggers.interval import IntervalTrigger

from tgbot.data.config import BOT_NAME
from tgbot.data.loader import db, scheduler, settings
from tgbot.data.migrations import require_current_schema
from tgbot.handlers import dp
from tgbot.handlers.payments import make_all_payments
from tgbot.middlewares import setup_middlewares

logging.basicConfig(
    format="%(filename)s [LINE:%(lineno)d] #%(levelname)-8s [%(asctime)s]  %(message)s",
    level=logging.INFO,
)
colorama.init()


async def scheduler_start():
    scheduler.add_job(make_all_payments, IntervalTrigger(minutes=1))
    scheduler.start()


# Run when the bot starts.
async def on_startup(dp: Dispatcher):
    try:
        await require_current_schema(db.engine)
        await db.require_crypto_pay_network(settings.crypto_pay_network)
    except Exception:
        await db.close()
        raise
    setup_middlewares(dp)
    await scheduler_start()

    print(colorama.Fore.GREEN + "=======================")
    print(colorama.Fore.RED + f"{BOT_NAME} started")
    print(colorama.Fore.RESET)


# Run when the bot shuts down.
async def on_shutdown(dp: Dispatcher):
    if scheduler.running:
        scheduler.shutdown(wait=False)
    try:
        await dp.storage.close()
        await dp.storage.wait_closed()
        await (await dp.bot.get_session()).close()
    finally:
        await db.close()


if __name__ == "__main__":
    executor.start_polling(dp, on_startup=on_startup, on_shutdown=on_shutdown, skip_updates=True)
