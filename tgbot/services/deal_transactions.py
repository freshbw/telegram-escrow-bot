import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal, TypedDict, cast

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from tgbot.data.models import Deal, Invoice, Payment, Payout, User
from tgbot.services.crypto_bot import ProviderCheck, ProviderInvoice
from tgbot.services.db import deal_participant, record

PAYOUT_DELAY = timedelta(minutes=30)
DISPUTE_PAYOUT_DELAY_MINUTES = 5
PROCESSING_TIMEOUT = timedelta(minutes=5)
NOTIFICATION_LEASE = timedelta(minutes=1)
RECONCILIATION_RETRY = timedelta(minutes=5)
OPEN_STATUSES = ("unclaimed", "claimed", "active", "completed", "disputed", "unpaid")
ADMIN_ATTACHMENT_STATUSES = ("claimed", "active", "completed", "disputed", "unpaid")
AttachmentKind = Literal["photos", "documents", "text", "videos"]
Attachments = dict[str, list[str]]


def utc_now() -> datetime:
    return datetime.now(UTC)


def ruling_deadline_id(deadline: datetime) -> int:
    # Bind the button to this ruling's exact deadline, including subseconds.
    return (deadline - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1)


def total_due(price: Decimal | float | str, commission: Decimal | float) -> Decimal:
    return (Decimal(str(price)) * (Decimal("1.03") + Decimal(str(commission)))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )


class DealError(Exception):
    """A rejected deal operation that can be explained to a user."""


@dataclass(frozen=True)
class PaymentResult:
    seller_id: int
    already_recorded: bool


class InvoiceData(TypedDict):
    id: int
    asset: str
    amount: Decimal
    amount_usd: Decimal
    url: str
    provider_payload: str


class PayoutWork(TypedDict):
    deal_id: str
    user_id: int
    amount: Decimal
    asset: str


class PayoutReconciliation(TypedDict):
    deal_id: str
    check_id: int


class PayoutNotice(PayoutWork):
    check_url: str
    notify_until: datetime


class DealTransactions:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self.sessions = sessions

    @staticmethod
    async def _deal(session: AsyncSession, deal_id: str, *, for_update: bool = True) -> Deal:
        deal = await session.get(Deal, deal_id, with_for_update=for_update)
        if deal is None:
            raise DealError("Deal not found.")
        return deal

    @staticmethod
    async def _invoice(session: AsyncSession, deal_id: str) -> Invoice | None:
        invoices = await session.scalars(
            select(Invoice).where(
                Invoice.deal_id == deal_id,
                Invoice.status == "active",
            )
        )
        return invoices.one_or_none()

    @staticmethod
    def _buyer(deal: Deal, user_id: int) -> None:
        if deal.client_id != user_id:
            raise DealError("Only the buyer can manage this payment.")

    @staticmethod
    def _awaiting_payment(deal: Deal) -> None:
        if deal.status != "claimed":
            raise DealError("This deal is not awaiting payment.")

    @staticmethod
    def _admin(user_id: int, admin_ids: Collection[int]) -> None:
        if user_id not in admin_ids:
            raise DealError("This action is available to administrators only.")

    @staticmethod
    def _seller_id(deal: Deal) -> int:
        if deal.seller_id is None:
            raise DealError("This deal has no seller.")
        return deal.seller_id

    async def get_deal_dates(
        self, deal_id: str, actor_id: int, admin_ids: Collection[int]
    ) -> tuple[datetime, datetime | None]:
        self._admin(actor_id, admin_ids)
        async with self.sessions() as session:
            result = await session.execute(
                select(Deal.date, Payment.date)
                .outerjoin(Payment, Payment.deal_id == Deal.deal_id)
                .where(Deal.deal_id == deal_id)
            )
            dates = result.tuples().one_or_none()
            if dates is None:
                raise DealError("Deal not found.")
            created_at, paid_at = dates
            return created_at, paid_at

    async def delete_unclaimed(self, deal_id: str, actor_id: int) -> None:
        async with self.sessions.begin() as session:
            deleted = await session.scalars(
                delete(Deal)
                .where(
                    Deal.deal_id == deal_id,
                    Deal.creator_id == actor_id,
                    Deal.status == "unclaimed",
                    deal_participant(actor_id),
                )
                .returning(Deal.deal_id)
            )
            if deleted.one_or_none() is None:
                raise DealError("This deal is no longer available for deletion.")

    @staticmethod
    def _attachment_contents(deal: Deal) -> Attachments:
        return {} if deal.attachments == "-" else cast(Attachments, json.loads(deal.attachments))

    @staticmethod
    def _require_attachment_upload(deal: Deal, actor_id: int) -> None:
        if deal.seller_id != actor_id or deal.status != "active":
            raise DealError("Only the seller can add attachments to an active deal.")

    async def view_attachments(
        self, deal_id: str, actor_id: int, admin_ids: Collection[int]
    ) -> Attachments:
        async with self.sessions() as session:
            deal = await self._deal(session, deal_id, for_update=False)
            if (actor_id in admin_ids and deal.status in ADMIN_ATTACHMENT_STATUSES) or (
                deal.client_id == actor_id and deal.status in ("unpaid", "closed")
            ):
                return self._attachment_contents(deal)
            raise DealError("Attachments are not available to you for this deal.")

    async def begin_attachment_upload(self, deal_id: str, actor_id: int) -> Attachments:
        async with self.sessions() as session:
            deal = await self._deal(session, deal_id, for_update=False)
            self._require_attachment_upload(deal, actor_id)
            return self._attachment_contents(deal)

    async def add_attachment(
        self, deal_id: str, actor_id: int, kind: AttachmentKind, value: str
    ) -> None:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            self._require_attachment_upload(deal, actor_id)
            attachments = self._attachment_contents(deal)
            attachments.setdefault(kind, []).append(value)
            deal.attachments = json.dumps(attachments)

    async def accept(self, deal_id: str, user_id: int, max_active_deals: int) -> dict[str, Any]:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            user = await session.scalar(
                select(User).where(User.id == user_id).with_for_update(key_share=True)
            )
            if user is None or user.is_ban:
                raise DealError("You cannot accept deals.")
            if deal.status != "unclaimed":
                raise DealError("This deal has already been accepted.")
            if user_id == deal.creator_id:
                raise DealError("You cannot accept your own deal.")
            other_party = deal.seller_id if deal.client_id == deal.creator_id else deal.client_id
            if other_party is not None and other_party != user_id:
                raise DealError("This invitation is intended for another user.")
            count = await session.scalar(
                select(func.count())
                .select_from(Deal)
                .where(
                    Deal.deal_id != deal_id,
                    deal_participant(user_id),
                    Deal.status.in_(OPEN_STATUSES),
                )
            )
            if count is not None and count >= max_active_deals:
                raise DealError("You have reached your active deal limit.")
            if deal.client_id == deal.creator_id:
                deal.seller_id = user_id
            else:
                deal.client_id = user_id
            deal.status = "claimed"
            return record(deal)

    async def begin_invoice(self, deal_id: str, buyer_id: int) -> dict[str, Any] | None:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            self._buyer(deal, buyer_id)
            self._awaiting_payment(deal)
            if deal.invoice_operation is not None:
                raise DealError("A payment request is in progress or needs review.")
            invoice = await self._invoice(session, deal_id)
            if invoice is not None:
                return record(invoice)
            deal.invoice_operation = "creating"
            return None

    async def finish_invoice(
        self, deal_id: str, buyer_id: int, invoice: InvoiceData
    ) -> dict[str, Any]:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            self._buyer(deal, buyer_id)
            self._awaiting_payment(deal)
            if deal.invoice_operation != "creating" or not invoice["provider_payload"]:
                raise DealError("The payment request needs review.")
            row = Invoice(deal_id=deal_id, buyer_id=buyer_id, status="active", **invoice)
            session.add(row)
            deal.invoice_operation = None
            return record(row)

    async def begin_invoice_cancellation(self, deal_id: str, buyer_id: int) -> int | None:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            self._buyer(deal, buyer_id)
            self._awaiting_payment(deal)
            if deal.invoice_operation is not None:
                raise DealError("A payment request is in progress or needs review.")
            invoice = await self._invoice(session, deal_id)
            if invoice is not None:
                deal.invoice_operation = "cancelling"
                return invoice.id
            return None

    async def finish_invoice_cancellation(self, deal_id: str, invoice_id: int) -> None:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            invoice = await self._invoice(session, deal_id)
            if (
                deal.invoice_operation != "cancelling"
                or invoice is None
                or invoice.id != invoice_id
            ):
                raise DealError("The payment request needs review.")
            invoice.status = "cancelled"
            deal.invoice_operation = None

    async def fail_invoice_operation(
        self, deal_id: str, operation: str, *, uncertain: bool
    ) -> None:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            if deal.invoice_operation == operation:
                deal.invoice_operation = "review" if uncertain else None

    async def _saved_payment(
        self, session: AsyncSession, deal: Deal, buyer_id: int, invoice_id: int
    ) -> PaymentResult | None:
        payment = await session.get(Payment, invoice_id)
        if payment is None:
            return None
        if payment.deal_id != deal.deal_id or payment.user_id != buyer_id:
            raise DealError("The invoice does not match this deal.")
        return PaymentResult(self._seller_id(deal), True)

    async def _expected_invoice(
        self, session: AsyncSession, deal: Deal, buyer_id: int, invoice_id: int
    ) -> Invoice:
        self._awaiting_payment(deal)
        if deal.invoice_operation == "cancelling":
            raise DealError("The invoice is being cancelled. Try again shortly.")
        invoice = await self._invoice(session, deal.deal_id)
        if invoice is None or invoice.id != invoice_id or invoice.buyer_id != buyer_id:
            raise DealError("This invoice is no longer active for this deal.")
        return invoice

    async def recorded_payment(
        self, deal_id: str, buyer_id: int, invoice_id: int
    ) -> PaymentResult | None:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            self._buyer(deal, buyer_id)
            previous = await self._saved_payment(session, deal, buyer_id, invoice_id)
            if previous is not None:
                return previous
            await self._expected_invoice(session, deal, buyer_id, invoice_id)
            return None

    async def confirm_payment(
        self, deal_id: str, buyer_id: int, invoice_id: int, provider_invoice: ProviderInvoice
    ) -> PaymentResult:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            self._buyer(deal, buyer_id)
            previous = await self._saved_payment(session, deal, buyer_id, invoice_id)
            if previous is not None:
                return previous
            invoice = await self._expected_invoice(session, deal, buyer_id, invoice_id)
            if provider_invoice.id != invoice.id or (
                invoice.provider_payload is not None
                and provider_invoice.payload != invoice.provider_payload
            ):
                raise DealError("The invoice does not match this deal.")
            if provider_invoice.status != "paid":
                raise DealError("Payment has not been confirmed yet.")
            if provider_invoice.asset != invoice.asset or provider_invoice.amount != invoice.amount:
                raise DealError("The invoice amount or asset does not match.")
            session.add(
                Payment(
                    invoice_id=invoice_id,
                    deal_id=deal_id,
                    user_id=invoice.buyer_id,
                    amount=invoice.amount,
                    amount_usd=invoice.amount_usd,
                    asset=invoice.asset,
                )
            )
            invoice.status = "paid"
            deal.invoice_operation = None
            deal.status = "active"
            return PaymentResult(self._seller_id(deal), False)

    async def mark_complete(self, deal_id: str, seller_id: int) -> dict[str, Any]:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            if seller_id != deal.seller_id or deal.status != "active":
                raise DealError("Only the seller can mark an active deal complete.")
            deal.status = "completed"
            return record(deal)

    async def _schedule(
        self,
        session: AsyncSession,
        deal: Deal,
        recipient_id: int,
        *,
        delay: timedelta = PAYOUT_DELAY,
    ) -> Payout:
        payment = await session.scalar(select(Payment).where(Payment.deal_id == deal.deal_id))
        if payment is None:
            raise DealError("No payment has been recorded for this deal.")
        payout = await session.get(Payout, deal.deal_id, with_for_update=True)
        if payout is None:
            payout = Payout(deal_id=deal.deal_id, amount=deal.price, asset=payment.asset)
            session.add(payout)
        elif payout.status != "paused":
            raise DealError("A payout has already been scheduled or processed.")
        payout.user_id = recipient_id
        payout.due_at = utc_now() + delay
        payout.status = "pending"
        deal.status = "unpaid"
        return payout

    async def confirm_completion(self, deal_id: str, buyer_id: int) -> dict[str, Any]:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            self._buyer(deal, buyer_id)
            if deal.status not in ("active", "completed"):
                raise DealError("This deal is not awaiting completion.")
            await self._schedule(session, deal, self._seller_id(deal))
            return record(deal)

    async def open_dispute(
        self, deal_id: str, actor_id: int, admin_ids: Collection[int], *, admin_action: bool = False
    ) -> dict[str, Any]:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            if admin_action:
                self._admin(actor_id, admin_ids)
            elif actor_id not in (deal.seller_id, deal.client_id):
                raise DealError("Only participants can open a dispute.")
            if deal.status not in ("claimed", "active", "completed", "unpaid"):
                raise DealError("A dispute cannot be opened in the current deal state.")
            payout = await session.get(Payout, deal_id, with_for_update=True)
            if payout is not None:
                if payout.dispute_winner is not None:
                    raise DealError("An administrator has already resolved this dispute.")
                if payout.status != "pending":
                    raise DealError("Payout processing has already started.")
                payout.status = "paused"
            if deal.invoice_operation is not None:
                raise DealError("Wait until the current payment request is resolved.")
            deal.status = "disputed"
            return record(deal)

    async def _admin_dispute(
        self, session: AsyncSession, deal_id: str, actor_id: int, admin_ids: Collection[int]
    ) -> Deal:
        self._admin(actor_id, admin_ids)
        deal = await self._deal(session, deal_id)
        if deal.status != "disputed":
            raise DealError("This deal is no longer in dispute.")
        return deal

    async def review_dispute(self, deal_id: str, actor_id: int, admin_ids: Collection[int]) -> bool:
        async with self.sessions() as session:
            await self._admin_dispute(session, deal_id, actor_id, admin_ids)
            payment = await session.scalar(
                select(Payment.invoice_id).where(Payment.deal_id == deal_id)
            )
            return payment is not None

    async def resolve_dispute(
        self, deal_id: str, admin_id: int, admin_ids: Collection[int], winner: str, decision: str
    ) -> dict[str, Any]:
        async with self.sessions.begin() as session:
            deal = await self._admin_dispute(session, deal_id, admin_id, admin_ids)
            if winner not in ("buyer", "seller") or not decision.strip():
                raise DealError("This dispute decision is no longer valid.")
            recipient_id = deal.client_id if winner == "buyer" else self._seller_id(deal)
            if recipient_id is None:
                raise DealError("This deal has no buyer.")
            payout = await self._schedule(
                session, deal, recipient_id, delay=timedelta(minutes=DISPUTE_PAYOUT_DELAY_MINUTES)
            )
            payout.dispute_winner = winner
            payout.dispute_decision = decision.strip()
            return {**record(deal), "payout_due_at": payout.due_at}

    async def cancel_dispute_resolution(
        self, deal_id: str, admin_id: int, admin_ids: Collection[int], deadline_id: int
    ) -> dict[str, Any]:
        self._admin(admin_id, admin_ids)
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            payout = await session.get(Payout, deal_id, with_for_update=True)
            if (
                deal.status != "unpaid"
                or payout is None
                or payout.status != "pending"
                or payout.dispute_winner is None
                or ruling_deadline_id(payout.due_at) != deadline_id
            ):
                raise DealError("This dispute decision can no longer be cancelled.")
            if utc_now() >= payout.due_at:
                raise DealError("The cancellation window has ended.")
            payout.status = "paused"
            deal.status = "disputed"
            return record(deal)

    async def resolve_unpaid_dispute(
        self, deal_id: str, admin_id: int, admin_ids: Collection[int], decision: str
    ) -> dict[str, Any]:
        async with self.sessions.begin() as session:
            deal = await self._admin_dispute(session, deal_id, admin_id, admin_ids)
            payment = await session.scalar(
                select(Payment.invoice_id).where(Payment.deal_id == deal_id)
            )
            if payment is not None:
                raise DealError("This dispute decision is no longer valid.")
            if decision == "continue":
                deal.status = "claimed"
            elif decision == "delete":
                # Keep the deal while a provider invoice can still receive a payment.
                if await self._invoice(session, deal_id) is not None:
                    raise DealError(
                        "This deal still has an active invoice. Reopen it before cancelling the invoice."
                    )
                await session.execute(delete(Invoice).where(Invoice.deal_id == deal_id))
                await session.delete(deal)
            else:
                raise DealError("Unknown dispute decision.")
            return record(deal)

    async def expire_payout_attempts(self) -> Sequence[str]:
        async with self.sessions.begin() as session:
            result = await session.scalars(
                update(Payout)
                .where(
                    Payout.status == "processing",
                    Payout.started_at <= utc_now() - PROCESSING_TIMEOUT,
                )
                .values(status="needs_review")
                .returning(Payout.deal_id)
            )
            return result.all()

    async def claim_payout(self) -> PayoutWork | None:
        async with self.sessions.begin() as session:
            # Disputes and the scheduler both acquire the deal lock before the payout lock.
            deal = await session.scalar(
                select(Deal)
                .join(Payout, Payout.deal_id == Deal.deal_id)
                .where(
                    Deal.status == "unpaid",
                    Payout.status == "pending",
                    Payout.due_at <= utc_now(),
                )
                .order_by(Payout.due_at, Deal.deal_id)
                .limit(1)
                .with_for_update(of=Deal, skip_locked=True)
            )
            if deal is None:
                return None
            payout = await session.get(Payout, deal.deal_id, with_for_update=True)
            if payout is None or payout.status != "pending" or payout.due_at > utc_now():
                return None
            payout.started_at = utc_now()
            payout.status = "processing"
            return {
                "deal_id": payout.deal_id,
                "user_id": payout.user_id,
                "amount": payout.amount,
                "asset": payout.asset,
            }

    async def prepare_payout_request(self, deal_id: str, amount: Decimal) -> None:
        async with self.sessions.begin() as session:
            payout = await session.get(Payout, deal_id, with_for_update=True)
            if (
                payout is None
                or payout.status != "processing"
                or payout.requested_amount is not None
            ):
                raise DealError("This payout is no longer being processed.")
            payout.requested_amount = amount

    async def issue_payout(self, deal_id: str, check: ProviderCheck) -> None:
        async with self.sessions.begin() as session:
            deal = await self._deal(session, deal_id)
            payout = await session.get(Payout, deal_id, with_for_update=True)
            if payout is None:
                raise DealError("This payout is no longer being processed.")
            known_check = (payout.check_id, payout.check_url) == (check.id, check.url)
            if payout.status == "issued" and deal.status == "closed" and known_check:
                return
            if deal.status != "unpaid" or not (
                payout.status == "processing" or (payout.status == "needs_review" and known_check)
            ):
                raise DealError("This payout is no longer being processed.")
            if check.amount != payout.requested_amount or check.asset != payout.asset:
                raise DealError("Crypto Pay returned different payout terms.")
            payout.check_id = check.id
            payout.check_url = check.url
            payout.status = "issued"
            payout.reconcile_after = None
            deal.status = "closed"

    async def flag_payout_for_review(
        self, deal_id: str, check: ProviderCheck | None = None
    ) -> None:
        async with self.sessions.begin() as session:
            payout = await session.get(Payout, deal_id, with_for_update=True)
            if payout is None or payout.status not in ("processing", "needs_review"):
                return
            payout.status = "needs_review"
            if check is not None and payout.check_id is None:
                payout.check_id = check.id
                payout.check_url = check.url

    async def claim_payout_reconciliation(self) -> PayoutReconciliation | None:
        async with self.sessions.begin() as session:
            now = utc_now()
            payout = await session.scalar(
                select(Payout)
                .where(
                    Payout.status == "needs_review",
                    Payout.check_id.is_not(None),
                    Payout.requested_amount.is_not(None),
                    (Payout.reconcile_after.is_(None) | (Payout.reconcile_after <= now)),
                )
                .order_by(Payout.due_at, Payout.deal_id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if payout is None or payout.check_id is None:
                return None
            payout.reconcile_after = now + RECONCILIATION_RETRY
            return {"deal_id": payout.deal_id, "check_id": payout.check_id}

    async def claim_payout_notification(self, *, other_party: bool = False) -> PayoutNotice | None:
        notified = Payout.other_notified_at if other_party else Payout.notified_at
        lease_until = Payout.other_notify_until if other_party else Payout.notify_until
        async with self.sessions.begin() as session:
            now = utc_now()
            query = select(Payout).where(
                Payout.status == "issued",
                notified.is_(None),
                (lease_until.is_(None) | (lease_until <= now)),
            )
            if other_party:
                query = query.where(Payout.notified_at.is_not(None))
            payout = await session.scalar(
                query.order_by(Payout.due_at, Payout.deal_id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if payout is None:
                return None
            if payout.check_url is None:
                raise DealError("The issued payout has no check URL.")
            lease = now + NOTIFICATION_LEASE
            setattr(payout, lease_until.key, lease)
            return {
                "deal_id": payout.deal_id,
                "user_id": payout.user_id,
                "amount": payout.amount,
                "asset": payout.asset,
                "check_url": payout.check_url,
                "notify_until": lease,
            }

    async def finish_payout_notification(
        self, deal_id: str, lease: datetime, *, other_party: bool = False
    ) -> None:
        notified = Payout.other_notified_at if other_party else Payout.notified_at
        lease_until = Payout.other_notify_until if other_party else Payout.notify_until
        async with self.sessions.begin() as session:
            await session.execute(
                update(Payout)
                .where(Payout.deal_id == deal_id, lease_until == lease, notified.is_(None))
                .values({notified.key: utc_now(), lease_until.key: None})
            )
