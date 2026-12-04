from tgbot.data.loader import dp

from .filters import IsAdmin

if __name__ == "filters":
    dp.filters_factory.bind(IsAdmin)
