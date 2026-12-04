# - *- coding: utf- 8 - *-
from aiogram import Bot, Dispatcher
from aiogram.contrib.fsm_storage.memory import MemoryStorage
from aiogram.types import ParseMode
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy.ext.asyncio import create_async_engine

from tgbot.data.config import Settings
from tgbot.services.db import DB
from tgbot.services.deal_transactions import DealTransactions

settings = Settings()
bot = Bot(token=settings.bot_token.get_secret_value(), parse_mode=ParseMode.HTML)
dp = Dispatcher(bot, storage=MemoryStorage())
scheduler = AsyncIOScheduler()
db = DB(
    create_async_engine(
        settings.sqlalchemy_url(),
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"server_settings": {"timezone": "UTC"}},
    )
)
transactions = DealTransactions(db.sessions)
