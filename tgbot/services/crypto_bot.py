import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Self

import aiohttp

from tgbot.data.config import CryptoPayNetwork

MAX_INVOICE_ID = 2**63 - 1


class ProviderRejected(Exception):
    """Crypto Pay explicitly rejected the request."""


@dataclass(frozen=True)
class ProviderInvoice:
    id: int
    asset: str
    amount: Decimal
    status: str
    url: str
    payload: str | None = None

    @classmethod
    def from_response(cls, result: Mapping[str, Any]) -> Self:
        if result.get("currency_type") != "crypto":
            raise ValueError("Expected a fixed-amount crypto invoice from Crypto Pay.")

        invoice_id = result["invoice_id"]
        if isinstance(invoice_id, bool) or not isinstance(invoice_id, int):
            raise ValueError("Invalid invoice ID from Crypto Pay.")
        if not 0 < invoice_id <= MAX_INVOICE_ID:
            raise ValueError("Invalid invoice ID from Crypto Pay.")

        status = result["status"]
        asset = result["asset"]
        amount = Decimal(str(result["amount"]))
        if not isinstance(asset, str) or not asset or not amount.is_finite() or amount <= 0:
            raise ValueError("Invalid invoice amount or asset from Crypto Pay.")
        if status == "paid":
            # Crypto invoices settle in the asset and amount quoted on the invoice.
            # If settlement fields are present, they must agree with the quote.
            paid_asset, paid_amount = result.get("paid_asset"), result.get("paid_amount")
            if (paid_asset is not None and paid_asset != asset) or (
                paid_amount is not None and Decimal(str(paid_amount)) != amount
            ):
                raise ValueError("Unexpected settlement terms from Crypto Pay.")

        payload = result.get("payload")
        if payload is not None and not isinstance(payload, str):
            raise ValueError("Invalid invoice payload from Crypto Pay.")
        return cls(
            invoice_id,
            asset,
            amount,
            status,
            result.get("bot_invoice_url") or result.get("pay_url") or "",
            payload,
        )


@dataclass(frozen=True)
class ProviderCheck:
    id: int
    url: str
    amount: Decimal
    asset: str

    @classmethod
    def from_response(cls, result: Mapping[str, Any]) -> Self:
        check_id = result["check_id"]
        url = result["bot_check_url"]
        asset = result["asset"]
        amount = Decimal(str(result["amount"]))
        if (
            isinstance(check_id, bool)
            or not isinstance(check_id, int)
            or not 0 < check_id < 2**63
            or not isinstance(url, str)
            or not url
            or not isinstance(asset, str)
            or not asset
            or not amount.is_finite()
            or amount <= 0
            or result["status"] not in ("active", "activated")
        ):
            raise ValueError("Unexpected check details from Crypto Pay.")
        return cls(check_id, url, amount, asset)


class CryptoBot:
    def __init__(
        self, api_token: str, *, network: CryptoPayNetwork = CryptoPayNetwork.TESTNET
    ) -> None:
        self.token = api_token
        self.base_url = {
            CryptoPayNetwork.TESTNET: "https://testnet-pay.crypt.bot/api",
            CryptoPayNetwork.MAINNET: "https://pay.crypt.bot/api",
        }[network]
        self.timeout = aiohttp.ClientTimeout(total=25)

    async def _request(self, method: str, **params: str | int) -> Any:
        async with aiohttp.ClientSession(
            headers={"Crypto-Pay-API-Token": self.token},
            timeout=self.timeout,
        ) as session:
            async with session.post(f"{self.base_url}/{method}", json=params) as response:
                # A gateway or server error does not tell us whether a write happened.
                if response.status >= 500:
                    response.raise_for_status()
                result = await response.json()
                if result["ok"] is False:
                    error = result.get("error")
                    if isinstance(error, Mapping):
                        error = error.get("name")
                    code = "unknown error code"
                    if isinstance(error, str) and re.fullmatch(r"[A-Z][A-Z0-9_]{2,63}", error):
                        code = error
                    raise ProviderRejected(
                        f"Crypto Pay rejected {method}: HTTP {response.status}, {code}"
                    )
                response.raise_for_status()
                return result["result"]

    async def _convert_usd(self, amount: Decimal, asset: str) -> str:
        currencies = await self._request("getExchangeRates")
        rate = next(
            (
                item["rate"]
                for item in currencies
                if item["source"] == asset
                and item["target"] == "USD"
                and item.get("is_valid", True)
            ),
            None,
        )
        if rate is None or Decimal(rate) <= 0:
            raise ProviderRejected("No exchange rate is available for this asset.")
        value = (amount / Decimal(rate)).quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)
        if value <= 0:
            raise ProviderRejected("The converted amount is too small.")
        return format(value, "f")

    async def create_bill(self, amount: Decimal, asset: str, *, payload: str) -> ProviderInvoice:
        converted = await self._convert_usd(amount, asset)
        result = await self._request(
            "createInvoice",
            currency_type="crypto",
            amount=converted,
            asset=asset,
            payload=payload,
            allow_anonymous=False,
        )
        invoice = ProviderInvoice.from_response(result)
        if (
            not invoice.url
            or invoice.status != "active"
            or invoice.asset != asset
            or invoice.amount != Decimal(converted)
            or invoice.payload != payload
        ):
            raise ValueError("Unexpected invoice details from Crypto Pay.")
        return invoice

    async def get_invoice(self, invoice_id: int) -> ProviderInvoice:
        result = await self._request("getInvoices", invoice_ids=str(invoice_id), count=1)
        if not result["items"]:
            raise ProviderRejected("Crypto Pay could not find this invoice.")
        invoice = ProviderInvoice.from_response(result["items"][0])
        if invoice.id != invoice_id:
            raise ValueError("Crypto Pay returned a different invoice.")
        return invoice

    async def delete_invoice(self, invoice_id: int) -> None:
        if await self._request("deleteInvoice", invoice_id=invoice_id) is not True:
            raise ValueError("Crypto Pay did not confirm invoice cancellation.")

    async def quote_check(self, amount_usd: Decimal, asset: str) -> Decimal:
        return Decimal(await self._convert_usd(amount_usd, asset))

    async def create_check(self, amount: Decimal, asset: str, recipient_id: int) -> ProviderCheck:
        result = await self._request(
            "createCheck", amount=format(amount, "f"), asset=asset, pin_to_user_id=recipient_id
        )
        return ProviderCheck.from_response(result)

    async def get_check(self, check_id: int) -> ProviderCheck:
        result = await self._request("getChecks", check_ids=str(check_id), count=1)
        checks = result if isinstance(result, list) else result["items"]
        if not checks:
            raise ProviderRejected("Crypto Pay could not find this check.")
        check = ProviderCheck.from_response(checks[0])
        if check.id != check_id:
            raise ValueError("Crypto Pay returned a different check.")
        return check
