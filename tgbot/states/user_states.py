from aiogram.dispatcher.filters.state import State, StatesGroup


class UserRefill(StatesGroup):
    here_deposit_sum = State()


class UserSearch(StatesGroup):
    here_search_tag = State()


class UserDeal(StatesGroup):
    here_deal_target = State()
    here_deal_sum = State()
    here_deal_terms = State()
    here_add_attachments = State()
    here_add_feedback = State()
    here_add_feedback_number = State()


class Admin(StatesGroup):
    here_deposit = State()
    here_judge = State()
