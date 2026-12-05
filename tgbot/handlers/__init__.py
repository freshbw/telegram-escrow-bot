from tgbot.data.loader import bot, dp
from tgbot.middlewares import setup_middlewares

from . import admin, attachments, deal_creation, deals, disputes, errors, payments, profiles
from . import reviews as reviews
from . import start as start

# Match the order of the v2 dispatcher, with /start and banned callbacks first.
dp.include_routers(
    start.router,
    profiles.router,
    admin.router,
    attachments.router,
    deal_creation.router,
    deals.router,
    disputes.router,
    payments.router,
    reviews.router,
)
dp.errors.register(errors.errors_handler)
bot.session.middleware(errors.sanitize_polling_error)
setup_middlewares(dp)

__all__ = ["dp"]
