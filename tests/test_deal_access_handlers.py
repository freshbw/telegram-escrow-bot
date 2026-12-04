import asyncio
from base64 import urlsafe_b64encode
from datetime import UTC, datetime
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from tgbot.services.deal_transactions import DealError

ACTOR = 5_000_000_003
ADMIN = 5_000_000_004
DEAL = "demo"


def callback(data: str) -> SimpleNamespace:
    return SimpleNamespace(
        data=data,
        from_user=SimpleNamespace(id=ACTOR),
        answer=AsyncMock(),
        message=SimpleNamespace(
            answer=AsyncMock(),
            answer_photo=AsyncMock(),
            answer_document=AsyncMock(),
            answer_video=AsyncMock(),
            delete=AsyncMock(),
            edit_text=AsyncMock(),
        ),
    )


@pytest.mark.parametrize(
    ("module_name", "handler", "service_method", "extra_args"),
    [
        ("deals", "delete_deal", "delete_unclaimed", ()),
        ("attachments", "attachments", "view_attachments", ((ADMIN,),)),
        ("attachments", "add_attachments", "begin_attachment_upload", ()),
        ("disputes", "deal_judge", "review_dispute", ((ADMIN,),)),
        ("admin", "deal_dates", "get_deal_dates", ((ADMIN,),)),
    ],
)
def test_deal_callbacks_only_change_ui_after_service_authorizes(
    handler_modules: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    module_name: str,
    handler: str,
    service_method: str,
    extra_args: tuple[tuple[int, ...], ...],
) -> None:
    handlers = getattr(handler_modules, module_name)
    call = callback(f"{handler}:{DEAL}")
    state = SimpleNamespace(finish=AsyncMock(), update_data=AsyncMock())
    operation = AsyncMock(side_effect=DealError("Access denied."))
    monkeypatch.setattr(handlers, "transactions", SimpleNamespace(**{service_method: operation}))
    monkeypatch.setattr(handlers, "get_admins", lambda: (ADMIN,))

    asyncio.run(getattr(handlers, handler)(call, state))

    operation.assert_awaited_once_with(DEAL, ACTOR, *extra_args)
    call.answer.assert_awaited_once_with("Access denied.", show_alert=True)
    state.finish.assert_not_awaited()
    state.update_data.assert_not_awaited()
    call.message.delete.assert_not_awaited()
    call.message.answer.assert_not_awaited()
    call.message.answer_photo.assert_not_awaited()
    call.message.answer_document.assert_not_awaited()
    call.message.answer_video.assert_not_awaited()


@pytest.mark.parametrize("paid", [False, True])
def test_deal_dates_shows_the_admin_creation_and_payment_times(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch, paid: bool
) -> None:
    handlers = handler_modules.admin
    call = callback(f"deal_dates:{DEAL}")
    call.from_user.id = ADMIN
    state = SimpleNamespace(finish=AsyncMock())
    created_at = datetime(2026, 12, 4, 9, 0, tzinfo=UTC)
    paid_at = datetime(2026, 12, 4, 10, 0, tzinfo=UTC) if paid else None
    get_dates = AsyncMock(return_value=(created_at, paid_at))
    monkeypatch.setattr(handlers, "transactions", SimpleNamespace(get_deal_dates=get_dates))
    monkeypatch.setattr(handlers, "get_admins", lambda: (ADMIN,))
    monkeypatch.setattr(handlers, "back_to_deal", AsyncMock(return_value=None))

    asyncio.run(handlers.deal_dates(call, state))

    get_dates.assert_awaited_once_with(DEAL, ADMIN, (ADMIN,))
    call.message.delete.assert_awaited_once()
    content = call.message.answer.await_args_list[0].args[0]
    assert "2026-12-04 09:00 UTC" in content
    expected = "2026-12-04 10:00 UTC" if paid else "No payment recorded"
    assert expected in content


@pytest.mark.parametrize("participant", [False, True])
def test_deal_deep_link_never_prints_the_deal_record(
    handler_modules: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    participant: bool,
) -> None:
    handlers = handler_modules.start
    payload = urlsafe_b64encode(DEAL.encode()).decode().rstrip("=")
    message = SimpleNamespace(
        get_args=Mock(return_value=payload),
        from_user=SimpleNamespace(id=ACTOR),
        answer=AsyncMock(),
    )
    state = SimpleNamespace(finish=AsyncMock())
    deal = {
        "seller_id": 1,
        "client_id": ACTOR if participant else 2,
        "status": "active",
        "description": "Private test deal terms",
    }
    get_details = AsyncMock(return_value="Deal preview")
    monkeypatch.setattr(handlers, "db", SimpleNamespace(get_deal=AsyncMock(return_value=deal)))
    monkeypatch.setattr(handlers, "get_deal_details", get_details)
    monkeypatch.setattr(handlers, "open_deal_kb", AsyncMock(return_value=None))

    asyncio.run(handlers.main_start(message, state))

    assert capsys.readouterr().out == ""
    if participant:
        get_details.assert_awaited_once_with(DEAL)
        message.answer.assert_awaited_once_with("Deal preview", reply_markup=None)
    else:
        get_details.assert_not_awaited()
        message.answer.assert_not_awaited()


def test_attachment_callback_sends_only_the_authorized_snapshot(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    handlers = handler_modules.attachments
    call = callback(f"attachments:{DEAL}")
    state = SimpleNamespace(finish=AsyncMock())
    view = AsyncMock(return_value={"photos": ["approved-photo"], "text": ["a < b"]})
    monkeypatch.setattr(handlers, "transactions", SimpleNamespace(view_attachments=view))
    monkeypatch.setattr(handlers, "back_to_deal", AsyncMock(return_value=None))

    asyncio.run(handlers.attachments(call, state))

    call.message.answer_photo.assert_awaited_once_with("approved-photo")
    assert "a &lt; b" in call.message.answer.await_args_list[0].args[0]
    state.finish.assert_awaited_once()


def test_rejected_attachment_upload_never_reports_success(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    handlers = handler_modules.attachments
    message = SimpleNamespace(
        from_user=SimpleNamespace(id=ACTOR),
        text="Test message",
        photo=None,
        document=None,
        video=None,
        answer=AsyncMock(),
        delete=AsyncMock(),
    )
    state = SimpleNamespace(get_data=AsyncMock(return_value={"deal_id": DEAL}), finish=AsyncMock())
    store = AsyncMock(
        side_effect=DealError("Only the seller can add attachments to an active deal.")
    )
    monkeypatch.setattr(handlers, "transactions", SimpleNamespace(add_attachment=store))

    asyncio.run(handlers.here_add_attachments(message, state))

    store.assert_awaited_once_with(DEAL, ACTOR, "text", "Test message")
    state.finish.assert_awaited_once()
    message.delete.assert_not_awaited()
    message.answer.assert_awaited_once_with(
        "Only the seller can add attachments to an active deal."
    )


def test_stale_dispute_draft_cannot_open_a_decision_menu(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    handlers = handler_modules.disputes
    message = SimpleNamespace(
        from_user=SimpleNamespace(id=ADMIN),
        text="Example decision",
        delete=AsyncMock(),
        answer=AsyncMock(),
    )
    state = SimpleNamespace(
        get_data=AsyncMock(return_value={"judge_deal_id": DEAL}),
        update_data=AsyncMock(),
        finish=AsyncMock(),
    )
    review = AsyncMock(side_effect=DealError("This deal is no longer in dispute."))
    monkeypatch.setattr(handlers, "transactions", SimpleNamespace(review_dispute=review))
    monkeypatch.setattr(handlers, "get_admins", lambda: (ADMIN,))

    asyncio.run(handlers.here_judge(message, state))

    review.assert_awaited_once_with(DEAL, ADMIN, (ADMIN,))
    message.answer.assert_awaited_once_with("This deal is no longer in dispute.")
    message.delete.assert_not_awaited()
    state.update_data.assert_not_awaited()


@pytest.mark.parametrize("winner", ["buyer", "seller"])
def test_dispute_button_preserves_the_deal_id_and_the_selected_winner(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch, winner: str
) -> None:
    handlers = handler_modules.disputes
    keyboard = asyncio.run(handlers.confrim_judge(DEAL))
    callback_data = next(
        button.callback_data
        for row in keyboard.inline_keyboard
        for button in row
        if button.callback_data.endswith(f":{winner}")
    )
    call = callback(callback_data)
    call.from_user.id = ADMIN
    state = SimpleNamespace(
        get_data=AsyncMock(return_value={"judge_deal_id": DEAL, "judge": "Example decision"}),
        finish=AsyncMock(),
    )
    resolve = AsyncMock(
        return_value={"seller_id": 1, "client_id": 2, "payout_due_at": datetime.now(UTC)}
    )
    send = AsyncMock()
    monkeypatch.setattr(handlers, "transactions", SimpleNamespace(resolve_dispute=resolve))
    monkeypatch.setattr(handlers, "get_admins", lambda: (ADMIN,))
    monkeypatch.setattr(handlers, "bot", SimpleNamespace(send_message=send))

    asyncio.run(handlers.confirm_judge(call, state))

    resolve.assert_awaited_once_with(DEAL, ADMIN, (ADMIN,), winner, "Example decision")
    assert send.await_count == 2
    call.answer.assert_awaited_once_with("Dispute resolved.")


@pytest.mark.parametrize(
    ("handler", "action", "service_method"),
    [
        ("confirm_judge", "seller", "resolve_dispute"),
        ("confrim_judge_no_refill", "delete", "resolve_unpaid_dispute"),
    ],
)
def test_current_actor_is_checked_when_submitting_a_dispute_decision(
    handler_modules: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    handler: str,
    action: str,
    service_method: str,
) -> None:
    handlers = handler_modules.disputes
    call = callback(f"{handler}:{DEAL}:{action}")
    state = SimpleNamespace(
        get_data=AsyncMock(return_value={"judge_deal_id": DEAL, "judge": "Example decision"}),
        finish=AsyncMock(),
    )
    resolve = AsyncMock(side_effect=DealError("This action is available to administrators only."))
    send = AsyncMock()
    monkeypatch.setattr(handlers, "transactions", SimpleNamespace(**{service_method: resolve}))
    monkeypatch.setattr(handlers, "get_admins", lambda: (ADMIN,))
    monkeypatch.setattr(handlers, "bot", SimpleNamespace(send_message=send))

    asyncio.run(getattr(handlers, handler)(call, state))

    args = (DEAL, ACTOR, (ADMIN,), action)
    if service_method == "resolve_dispute":
        resolve.assert_awaited_once_with(*args, "Example decision")
    else:
        resolve.assert_awaited_once_with(*args)
    call.answer.assert_awaited_once_with(
        "This action is available to administrators only.", show_alert=True
    )
    state.finish.assert_not_awaited()
    send.assert_not_awaited()
