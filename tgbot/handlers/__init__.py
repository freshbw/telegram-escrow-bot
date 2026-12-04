from tgbot.data.loader import dp

# Register /start and the ban check before any state-specific handlers.
from . import errors as errors
from . import start as start

# isort: split

# Import the remaining modules to register their handlers on the shared dispatcher.
from . import admin as admin
from . import attachments as attachments
from . import deal_creation as deal_creation
from . import deals as deals
from . import disputes as disputes
from . import payments as payments
from . import profiles as profiles
from . import reviews as reviews

__all__ = ["dp"]
