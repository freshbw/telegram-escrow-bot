import asyncio
import logging
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Protocol

from tgbot.services.crypto_bot import ProviderCheck, ProviderRejected
from tgbot.services.deal_transactions import DealTransactions, PayoutNotice

logger = logging.getLogger(__name__)


class PayoutProvider(Protocol):
    async def quote_check(self, amount_usd: Decimal, asset: str, /) -> Decimal: ...

    async def create_check(
        self, amount: Decimal, asset: str, recipient_id: int, /
    ) -> ProviderCheck: ...

    async def get_check(self, check_id: int, /) -> ProviderCheck: ...


async def process_payouts(
    transactions: DealTransactions,
    provider: PayoutProvider,
    notify_recipient: Callable[[PayoutNotice], Awaitable[None]],
    notify_other_party: Callable[[PayoutNotice], Awaitable[None]] | None = None,
) -> None:
    for deal_id in await transactions.expire_payout_attempts():
        logger.error("Payout request was interrupted and requires review, deal %s.", deal_id)

    for _ in range(20):
        review = await transactions.claim_payout_reconciliation()
        if review is None:
            break
        deal_id = review["deal_id"]
        try:
            check = await provider.get_check(review["check_id"])
            await transactions.issue_payout(deal_id, check)
        except Exception as error:
            logger.warning(
                "Payout reconciliation will be retried, deal %s (%s).",
                deal_id,
                type(error).__name__,
            )

    for _ in range(20):
        payout = await transactions.claim_payout()
        if payout is None:
            break
        deal_id = payout["deal_id"]
        issued_check: ProviderCheck | None = None
        try:
            amount = await provider.quote_check(payout["amount"], payout["asset"])
            await transactions.prepare_payout_request(deal_id, amount)
            issued_check = await provider.create_check(amount, payout["asset"], payout["user_id"])
            await transactions.issue_payout(deal_id, issued_check)
        except asyncio.CancelledError:
            if issued_check is not None:
                await asyncio.shield(transactions.flag_payout_for_review(deal_id, issued_check))
            raise
        except Exception as error:
            details = str(error) if isinstance(error, ProviderRejected) else type(error).__name__
            logger.error("Payout requires review, deal %s (%s).", deal_id, details)
            await transactions.flag_payout_for_review(deal_id, issued_check)

    await _deliver_notifications(transactions, notify_recipient, other_party=False)
    if notify_other_party is not None:
        await _deliver_notifications(transactions, notify_other_party, other_party=True)


async def _deliver_notifications(
    transactions: DealTransactions,
    notify: Callable[[PayoutNotice], Awaitable[None]],
    *,
    other_party: bool,
) -> None:
    for _ in range(20):
        notice = await transactions.claim_payout_notification(other_party=other_party)
        if notice is None:
            break
        try:
            await asyncio.wait_for(notify(notice), timeout=30)
        except Exception as error:
            logger.warning(
                "Payout notification will be retried, deal %s (%s).",
                notice["deal_id"],
                type(error).__name__,
            )
            continue
        await transactions.finish_payout_notification(
            notice["deal_id"], notice["notify_until"], other_party=other_party
        )
