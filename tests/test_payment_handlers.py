import asyncio
from decimal import Decimal
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from tgbot.services.crypto_bot import ProviderInvoice
from tgbot.services.deal_transactions import DealError, PaymentResult

BUYER = 5_000_000_002
SELLER = 5_000_000_001
INVOICE = 7_000_000_001


def payment_callback(data: str = f"check_refill:{INVOICE}:demo") -> SimpleNamespace:
    return SimpleNamespace(
        data=data,
        from_user=SimpleNamespace(id=BUYER, mention_html=Mock(return_value="Test buyer")),
        answer=AsyncMock(),
        message=SimpleNamespace(answer=AsyncMock(), delete=AsyncMock()),
    )


@pytest.mark.parametrize(
    ("data", "recorded", "expected"),
    [
        ("check_refill:not-a-number:demo", None, "Invalid invoice."),
        ("check_refill:9223372036854775808:demo", None, "Invalid invoice."),
        ("check_refill:0:demo", None, "Invalid invoice."),
        (
            f"check_refill:{INVOICE}:demo",
            PaymentResult(SELLER, True),
            "This payment has already been recorded.",
        ),
    ],
)
def test_callback_skips_provider_for_invalid_or_recorded_invoice(
    handler_modules: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    data: str,
    recorded: PaymentResult | None,
    expected: str,
) -> None:
    handlers = handler_modules.payments
    call = payment_callback(data)
    transactions = SimpleNamespace(
        recorded_payment=AsyncMock(return_value=recorded), confirm_payment=AsyncMock()
    )
    provider = SimpleNamespace(get_invoice=AsyncMock())
    state = SimpleNamespace(clear=AsyncMock())
    monkeypatch.setattr(handlers, "transactions", transactions)
    monkeypatch.setattr(handlers, "crypto", provider)

    asyncio.run(handlers.check_refill(call, state))

    call.answer.assert_awaited_once_with(expected, show_alert=True)
    provider.get_invoice.assert_not_awaited()
    transactions.confirm_payment.assert_not_awaited()
    call.message.answer.assert_not_awaited()
    if recorded is None:
        transactions.recorded_payment.assert_not_awaited()
    else:
        transactions.recorded_payment.assert_awaited_once_with("demo", BUYER, INVOICE)


def test_non_buyer_cannot_trigger_a_provider_lookup(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    handlers = handler_modules.payments
    call = payment_callback()
    state = SimpleNamespace(clear=AsyncMock())
    recorded = AsyncMock(side_effect=DealError("Only the buyer can manage this payment."))
    provider = AsyncMock()
    monkeypatch.setattr(handlers, "transactions", SimpleNamespace(recorded_payment=recorded))
    monkeypatch.setattr(handlers, "crypto", SimpleNamespace(get_invoice=provider))

    asyncio.run(handlers.check_refill(call, state))

    provider.assert_not_awaited()
    call.answer.assert_awaited_once_with("Only the buyer can manage this payment.", show_alert=True)


def test_invoice_creation_saves_the_buyer_and_payload_before_sending_the_link(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    handlers = handler_modules.payments
    call = payment_callback("deal_payment:demo:USDT")
    state = SimpleNamespace(clear=AsyncMock())
    invoice = ProviderInvoice(
        INVOICE, "USDT", Decimal("10.26"), "active", "https://example.test/invoice", "provider-key"
    )
    create = AsyncMock(return_value=invoice)
    finish = AsyncMock(
        return_value={"amount_usd": invoice.amount, "id": INVOICE, "url": invoice.url}
    )
    monkeypatch.setattr(handlers, "token_urlsafe", Mock(return_value="provider-key"))
    monkeypatch.setattr(handlers, "crypto", SimpleNamespace(create_bill=create))
    monkeypatch.setattr(
        handlers, "db", SimpleNamespace(get_deal=AsyncMock(return_value={"price": Decimal("9.50")}))
    )
    monkeypatch.setattr(
        handlers,
        "transactions",
        SimpleNamespace(begin_invoice=AsyncMock(return_value=None), finish_invoice=finish),
    )
    operations = Mock()
    operations.attach_mock(finish, "save")
    operations.attach_mock(call.message.answer, "send")

    asyncio.run(handlers.deal_payment(call, state))

    create.assert_awaited_once_with(Decimal("10.26"), "USDT", payload="provider-key")
    finish.assert_awaited_once_with(
        "demo",
        BUYER,
        {
            "id": INVOICE,
            "asset": invoice.asset,
            "amount": invoice.amount,
            "amount_usd": invoice.amount,
            "url": invoice.url,
            "provider_payload": "provider-key",
        },
    )
    assert [entry[0] for entry in operations.mock_calls] == ["save", "send"]


def test_provider_timeout_leaves_payment_unconfirmed(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    handlers = handler_modules.payments
    call = payment_callback()
    state = SimpleNamespace(clear=AsyncMock())
    transactions = SimpleNamespace(
        recorded_payment=AsyncMock(return_value=None), confirm_payment=AsyncMock()
    )
    provider = SimpleNamespace(get_invoice=AsyncMock(side_effect=TimeoutError))
    monkeypatch.setattr(handlers, "transactions", transactions)
    monkeypatch.setattr(handlers, "crypto", provider)

    asyncio.run(handlers.check_refill(call, state))

    provider.get_invoice.assert_awaited_once_with(INVOICE)
    transactions.confirm_payment.assert_not_awaited()
    call.answer.assert_awaited_once_with(
        "Could not check this payment. Try again later.", show_alert=True
    )


def test_confirmed_payment_notifies_the_seller(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    handlers = handler_modules.payments
    call = payment_callback()
    state = SimpleNamespace(clear=AsyncMock())
    invoice = ProviderInvoice(INVOICE, "USDT", Decimal("19.95"), "paid", "")
    confirm = AsyncMock(return_value=PaymentResult(SELLER, False))
    send = AsyncMock()
    monkeypatch.setattr(
        handlers,
        "transactions",
        SimpleNamespace(recorded_payment=AsyncMock(return_value=None), confirm_payment=confirm),
    )
    monkeypatch.setattr(
        handlers, "crypto", SimpleNamespace(get_invoice=AsyncMock(return_value=invoice))
    )
    monkeypatch.setattr(handlers, "bot", SimpleNamespace(send_message=send))
    monkeypatch.setattr(handlers, "back_to_deal", AsyncMock(return_value=None))
    monkeypatch.setattr(
        handlers.deep_linking,
        "create_start_link",
        AsyncMock(return_value="https://example.test/deal"),
    )

    asyncio.run(handlers.check_refill(call, state))

    confirm.assert_awaited_once_with("demo", BUYER, INVOICE, invoice)
    call.answer.assert_awaited_once_with("Payment confirmed.")
    call.message.answer.assert_awaited_once()
    send.assert_awaited_once()
    assert send.await_args is not None
    assert send.await_args.kwargs["chat_id"] == SELLER


def test_rejected_completion_keeps_message_and_does_not_notify_seller(
    handler_modules: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    handlers = handler_modules.deals
    call = payment_callback("confirm_deal_done:demo")
    state = SimpleNamespace(clear=AsyncMock())
    complete = AsyncMock(side_effect=DealError("This deal is not awaiting completion."))
    send = AsyncMock()
    monkeypatch.setattr(handlers, "transactions", SimpleNamespace(confirm_completion=complete))
    monkeypatch.setattr(handlers, "bot", SimpleNamespace(send_message=send))

    asyncio.run(handlers.confirm_deal_done(call, state))

    complete.assert_awaited_once_with("demo", BUYER)
    call.answer.assert_awaited_once_with("This deal is not awaiting completion.", show_alert=True)
    call.message.delete.assert_not_awaited()
    send.assert_not_awaited()
