import asyncio
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from tgbot.services.crypto_bot import CryptoBot, ProviderCheck, ProviderInvoice, ProviderRejected
from tgbot.services.deal_transactions import total_due


def test_check_request_is_pinned_to_recipient(monkeypatch: pytest.MonkeyPatch) -> None:
    client = CryptoBot("test-token")
    request = AsyncMock(
        side_effect=[
            [{"source": "USDT", "target": "USD", "rate": "1"}],
            {
                "check_id": 1001,
                "bot_check_url": "https://example.test/check",
                "amount": "9.50",
                "asset": "USDT",
                "status": "active",
            },
        ]
    )
    monkeypatch.setattr(client, "_request", request)

    quote = asyncio.run(client.quote_check(Decimal("9.50"), "USDT"))
    issue = asyncio.run(client.create_check(quote, "USDT", 5_000_000_001))

    assert issue == ProviderCheck(1001, "https://example.test/check", Decimal("9.50"), "USDT")
    request.assert_awaited_with(
        "createCheck", amount="9.50000000", asset="USDT", pin_to_user_id=5_000_000_001
    )


@pytest.mark.parametrize("check_id", [1001, 2002])
def test_check_lookup_requires_the_requested_provider_id(
    monkeypatch: pytest.MonkeyPatch, check_id: int
) -> None:
    client = CryptoBot("test-token")
    response = {
        "check_id": check_id,
        "bot_check_url": "https://example.test/check",
        "amount": "9.50",
        "asset": "USDT",
        "status": "activated",
    }
    request = AsyncMock(return_value={"items": [response]})
    monkeypatch.setattr(client, "_request", request)

    if check_id == 1001:
        assert asyncio.run(client.get_check(1001)) == ProviderCheck(
            1001, "https://example.test/check", Decimal("9.50"), "USDT"
        )
    else:
        with pytest.raises(ValueError, match="different check"):
            asyncio.run(client.get_check(1001))
    request.assert_awaited_once_with("getChecks", check_ids="1001", count=1)


@pytest.mark.parametrize("rate", ["0", None])
def test_invoice_without_a_valid_rate_never_calls_create_invoice(
    monkeypatch: pytest.MonkeyPatch, rate: str | None
) -> None:
    client = CryptoBot("test-token")
    rates = [] if rate is None else [{"source": "USDT", "target": "USD", "rate": rate}]
    request = AsyncMock(return_value=rates)
    monkeypatch.setattr(client, "_request", request)

    with pytest.raises(ProviderRejected, match="No exchange rate"):
        asyncio.run(client.create_bill(Decimal("9.50"), "USDT", payload="tracked-invoice"))
    request.assert_awaited_once_with("getExchangeRates")


@pytest.fixture
def invoice_response() -> dict[str, str | int]:
    return {
        "invoice_id": 7_000_000_001,
        "currency_type": "crypto",
        "status": "paid",
        "asset": "USDT",
        "amount": "19.95",
        "bot_invoice_url": "https://example.test/invoice",
        "payload": "tracked-invoice",
    }


def test_paid_crypto_invoice_uses_its_fixed_amount_and_asset(
    invoice_response: dict[str, str | int],
) -> None:
    assert ProviderInvoice.from_response(invoice_response) == ProviderInvoice(
        7_000_000_001,
        "USDT",
        Decimal("19.95"),
        "paid",
        "https://example.test/invoice",
        "tracked-invoice",
    )


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("currency_type", "fiat", "fixed-amount crypto invoice"),
        ("paid_asset", "TON", "settlement terms"),
        ("paid_amount", "19.94", "settlement terms"),
        ("amount", "NaN", "amount or asset"),
        ("invoice_id", "7000000001", "invoice ID"),
    ],
)
def test_crypto_invoice_rejects_unexpected_payment_terms(
    invoice_response: dict[str, str | int], field: str, value: str, error: str
) -> None:
    with pytest.raises(ValueError, match=error):
        ProviderInvoice.from_response(invoice_response | {field: value})


@pytest.mark.parametrize("returned_payload", ["tracked-invoice", "wrong-invoice"])
def test_create_invoice_verifies_the_provider_echoed_its_payload(
    monkeypatch: pytest.MonkeyPatch,
    invoice_response: dict[str, str | int],
    returned_payload: str,
) -> None:
    client = CryptoBot("test-token")
    request = AsyncMock(
        side_effect=[
            [{"source": "USDT", "target": "USD", "rate": "1"}],
            invoice_response | {"status": "active", "payload": returned_payload},
        ]
    )
    monkeypatch.setattr(client, "_request", request)

    if returned_payload == "tracked-invoice":
        created = asyncio.run(
            client.create_bill(Decimal("19.95"), "USDT", payload="tracked-invoice")
        )
        assert created.payload == "tracked-invoice"
    else:
        with pytest.raises(ValueError, match="Unexpected invoice details"):
            asyncio.run(client.create_bill(Decimal("19.95"), "USDT", payload="tracked-invoice"))

    request.assert_awaited_with(
        "createInvoice",
        currency_type="crypto",
        amount="19.95000000",
        asset="USDT",
        payload="tracked-invoice",
        allow_anonymous=False,
    )


def test_invoice_lookup_rejects_a_different_provider_id(
    monkeypatch: pytest.MonkeyPatch, invoice_response: dict[str, str | int]
) -> None:
    client = CryptoBot("test-token")
    request = AsyncMock(return_value={"items": [invoice_response]})
    monkeypatch.setattr(client, "_request", request)

    with pytest.raises(ValueError, match="returned a different invoice"):
        asyncio.run(client.get_invoice(7_000_000_002))

    request.assert_awaited_once_with("getInvoices", invoice_ids="7000000002", count=1)


@pytest.mark.parametrize(
    ("price", "commission", "expected"), [("5.01", 0.05, "5.41"), ("5.50", Decimal("0"), "5.67")]
)
def test_total_due_applies_fees_and_rounds_half_up(
    price: str, commission: float | Decimal, expected: str
) -> None:
    assert total_due(Decimal(price), commission) == Decimal(expected)
