import asyncio
from datetime import UTC, datetime
from types import ModuleType
from unittest.mock import AsyncMock

import pytest
from aiogram.methods import AnswerCallbackQuery, SendMessage
from aiogram.types import CallbackQuery, Chat, InaccessibleMessage, Message, PhotoSize, Update, User

ACTOR_ID = 5_000_000_001


@pytest.mark.parametrize("participant", [True, False], ids=["participant", "outsider"])
def test_legacy_deal_link_checks_access_and_clears_the_draft(
    handler_modules: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    participant: bool,
) -> None:
    from tgbot.data.loader import bot, db
    from tgbot.states.user_states import UserDeal

    actor_id = ACTOR_ID + int(not participant)
    private_terms = "Private test deal terms"
    deal = {
        "seller_id": 2,
        "client_id": ACTOR_ID,
        "status": "active",
        "description": private_terms,
    }
    monkeypatch.setattr(db, "register_user", AsyncMock())
    lookup = AsyncMock(return_value=deal)
    monkeypatch.setattr(db, "get_deal", lookup)
    get_details = AsyncMock(return_value="Deal card")
    monkeypatch.setattr(handler_modules.start, "get_deal_details", get_details)

    async def verify() -> None:
        dp = handler_modules.dp
        send = AsyncMock()
        monkeypatch.setattr(bot.session, "make_request", send)
        chat = Chat(id=actor_id, type="private")
        user = User(id=actor_id, is_bot=False, first_name="Test")
        state = dp.fsm.get_context(bot=bot, chat_id=actor_id, user_id=actor_id)
        await state.set_state(UserDeal.here_deal_terms)
        await state.set_data({"deal_target": 42, "user_role": "buyer"})

        photo = Message(
            message_id=1,
            date=datetime.now(UTC),
            chat=chat,
            from_user=user,
            photo=[PhotoSize(file_id="photo", file_unique_id="unique", width=100, height=100)],
        )
        await dp.feed_update(bot, Update(update_id=1, message=photo))
        send.assert_not_awaited()
        assert await state.get_state() == UserDeal.here_deal_terms.state

        message = Message(
            message_id=2,
            date=datetime.now(UTC),
            chat=chat,
            from_user=user,
            text="/start b2xkZXItZGVhbA",  # v2 payload for older-deal
        )
        await dp.feed_update(bot, Update(update_id=2, message=message))

        lookup.assert_any_await(deal_id="older-deal")
        if participant:
            send.assert_awaited_once()
            assert send.await_args is not None
            assert send.await_args.args[1].text == "Deal card"
        else:
            send.assert_not_awaited()
            get_details.assert_not_awaited()
        assert await state.get_state() is None
        assert await state.get_data() == {}

    asyncio.run(verify())
    captured = capsys.readouterr()
    assert private_terms not in captured.out + captured.err


@pytest.mark.parametrize("case", ["resolve", "banned", "inaccessible"])
def test_old_dispute_button_routes_only_when_allowed(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    from tgbot.data.loader import bot, db, settings
    from tgbot.utils import utils_functions

    admin_ids = (ACTOR_ID,) if case != "banned" else ()
    monkeypatch.setattr(
        utils_functions, "settings", settings.model_copy(update={"admin_ids": admin_ids})
    )
    monkeypatch.setattr(db, "register_user", AsyncMock())
    monkeypatch.setattr(
        db, "get_user", AsyncMock(return_value={"id": ACTOR_ID, "is_ban": case == "banned"})
    )
    resolve = AsyncMock(return_value={"seller_id": 10, "client_id": 20})
    monkeypatch.setattr(handler_modules.disputes.transactions, "resolve_unpaid_dispute", resolve)
    send = AsyncMock()
    monkeypatch.setattr(bot.session, "make_request", send)

    async def verify() -> None:
        dp = handler_modules.dp
        state = dp.fsm.get_context(bot=bot, chat_id=ACTOR_ID, user_id=ACTOR_ID)
        await state.set_data({"judge_deal_id": "old-deal", "judge": "Broker decision"})
        chat = Chat(id=ACTOR_ID, type="private")
        message = (
            InaccessibleMessage(message_id=3, chat=chat, date=0)
            if case == "inaccessible"
            else Message(message_id=3, chat=chat, date=datetime.now(UTC), text="Choose a decision")
        )
        callback = CallbackQuery(
            id="old-button",
            chat_instance="test-chat",
            from_user=User(id=ACTOR_ID, is_bot=False, first_name="Test"),
            message=message,
            data="confrim_judge_no_refill:old-deal:continue",
        )
        await dp.feed_update(bot, Update(update_id=3, callback_query=callback))
        methods = [request.args[1] for request in send.await_args_list]
        if case == "resolve":
            resolve.assert_awaited_once_with("old-deal", ACTOR_ID, [ACTOR_ID], "continue")
            notifications = [method for method in methods if isinstance(method, SendMessage)]
            assert len(notifications) == 2
            assert {notification.chat_id for notification in notifications} == {10, 20}
            assert all("Broker decision" in notification.text for notification in notifications)
        else:
            resolve.assert_not_awaited()
            alert = (
                "You are blocked from using this bot."
                if case == "banned"
                else "This message is unavailable. Open the bot again."
            )
            assert [
                method.text for method in methods if isinstance(method, AnswerCallbackQuery)
            ] == [alert]
        await state.clear()

    asyncio.run(verify())
