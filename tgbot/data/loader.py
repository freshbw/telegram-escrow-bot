# - *- coding: utf- 8 - *-
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy.ext.asyncio import create_async_engine

from tgbot.data.config import Settings
from tgbot.services.db import DB
from tgbot.services.deal_transactions import DealTransactions

settings = Settings()
bot = Bot(
    token=settings.bot_token.get_secret_value(),
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
dp = Dispatcher(storage=MemoryStorage())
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
