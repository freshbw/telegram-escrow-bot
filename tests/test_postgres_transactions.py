import asyncio
import os
import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from typing import TypeVar
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import event, select, text, update
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from tgbot.data.config import PROJECT_ROOT, CryptoPayNetwork
from tgbot.data.migrations import require_current_schema
from tgbot.data.models import Base, Deal, Invoice, Payment, Payout
from tgbot.services.crypto_bot import ProviderCheck, ProviderInvoice
from tgbot.services.db import DB
from tgbot.services.deal_transactions import (
    DealError,
    DealTransactions,
    ruling_deadline_id,
    utc_now,
)
from tgbot.services.payout_worker import process_payouts

SELLER, BUYER, OTHER, ADMIN = 5000000001, 5000000002, 5000000003, 5000000004
INVOICE_ID = 7000000001
CHECK = ProviderCheck(1001, "https://example.test/check", Decimal("3.80000000"), "USDT")
DECISION = "Evidence supports this ruling."
Model = TypeVar("Model", bound=Base)


def payout_provider() -> AsyncMock:
    provider = AsyncMock()
    provider.quote_check.return_value = CHECK.amount
    provider.create_check.return_value = CHECK
    provider.get_check.return_value = CHECK
    return provider


@pytest.mark.integration
class PostgresTransactionsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        url = os.getenv("TEST_DATABASE_URL")
        if not url:
            pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests.")
        self.schema = f"telegram_escrow_bot_test_{uuid4().hex}"
        control_engine = create_async_engine(url)
        self.addAsyncCleanup(control_engine.dispose)
        async with control_engine.begin() as connection:
            await connection.execute(CreateSchema(self.schema))
        self.addAsyncCleanup(self.drop_schema, control_engine)
        engine = create_async_engine(
            url,
            connect_args={
                "server_settings": {"search_path": self.schema, "timezone": "UTC"},
            },
        )
        self.db = DB(engine)
        self.addAsyncCleanup(self.db.close)
        self.transactions = DealTransactions(self.db.sessions)

        async with engine.begin() as connection:
            await connection.run_sync(self.upgrade)
        for user_id in (SELLER, BUYER, OTHER, ADMIN):
            await self.db.register_user(user_id, f"user{user_id}", "Test")

    async def drop_schema(self, engine: AsyncEngine) -> None:
        async with engine.begin() as connection:
            await connection.execute(DropSchema(self.schema, cascade=True))

    @staticmethod
    def upgrade(connection: Connection) -> None:
        config = Config(str(PROJECT_ROOT / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, "head")

    async def row(self, model: type[Model]) -> Model:
        async with self.db.sessions() as session:
            return (await session.scalars(select(model))).one()

    async def invoice(self, deal_id: str = "deal", invoice_id: int = INVOICE_ID) -> ProviderInvoice:
        await self.db.register_deal(
            deal_id, SELLER, BUYER, "Test terms", "unclaimed", Decimal("9.50"), SELLER
        )
        await self.transactions.accept(deal_id, BUYER, 3)
        await self.transactions.begin_invoice(deal_id, BUYER)
        payload = f"binding-{invoice_id}"
        await self.transactions.finish_invoice(
            deal_id,
            BUYER,
            {
                "id": invoice_id,
                "asset": "USDT",
                "amount": Decimal("10.26"),
                "amount_usd": Decimal("10.26"),
                "url": "https://example.test/invoice",
                "provider_payload": payload,
            },
        )
        return ProviderInvoice(
            invoice_id, "USDT", Decimal("10.26"), "paid", "https://example.test/invoice", payload
        )

    async def paid_deal(self) -> None:
        invoice = await self.invoice()
        await self.transactions.confirm_payment("deal", BUYER, INVOICE_ID, invoice)

    async def due_payout(self) -> None:
        await self.paid_deal()
        await self.transactions.confirm_completion("deal", BUYER)
        await self.make_payout_due()

    async def make_payout_due(self) -> None:
        async with self.db.sessions.begin() as session:
            await session.execute(update(Payout).values(due_at=utc_now() - timedelta(seconds=1)))

    async def test_unused_database_can_bind_to_mainnet(self):
        await self.db.require_crypto_pay_network(CryptoPayNetwork.MAINNET)
        await self.db.require_crypto_pay_network(CryptoPayNetwork.MAINNET)

        with pytest.raises(RuntimeError, match="bound to Crypto Pay mainnet"):
            await self.db.require_crypto_pay_network(CryptoPayNetwork.TESTNET)

    async def test_migration_binds_existing_provider_activity_to_testnet(self):
        await self.invoice()

        def downgrade(connection: Connection) -> None:
            config = Config(str(PROJECT_ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.downgrade(config, "0003")

        async with self.db.engine.begin() as connection:
            await connection.run_sync(downgrade)

        with pytest.raises(RuntimeError, match="schema is out of date"):
            await require_current_schema(self.db.engine)

        async with self.db.engine.begin() as connection:
            await connection.run_sync(self.upgrade)
            await connection.run_sync(self.upgrade)
        await require_current_schema(self.db.engine)

        with pytest.raises(RuntimeError, match="bound to Crypto Pay testnet"):
            await self.db.require_crypto_pay_network(CryptoPayNetwork.MAINNET)
        await self.db.require_crypto_pay_network(CryptoPayNetwork.TESTNET)

    async def test_only_an_administrator_can_read_deal_dates(self):
        invoice = await self.invoice()

        with pytest.raises(DealError, match="administrators only"):
            await self.transactions.get_deal_dates("deal", BUYER, [ADMIN])
        with pytest.raises(DealError, match="Deal not found"):
            await self.transactions.get_deal_dates("missing", ADMIN, [ADMIN])

        created_at = (await self.row(Deal)).date
        assert await self.transactions.get_deal_dates("deal", ADMIN, [ADMIN]) == (created_at, None)

        await self.transactions.confirm_payment("deal", BUYER, invoice.id, invoice)
        paid_at = (await self.row(Payment)).date
        assert await self.transactions.get_deal_dates("deal", ADMIN, [ADMIN]) == (
            created_at,
            paid_at,
        )

    async def test_only_the_creator_can_delete_an_unclaimed_deal(self):
        await self.db.register_deal(
            "deal", SELLER, BUYER, "Test terms", "unclaimed", Decimal("9.50"), SELLER
        )

        for actor in (OTHER, BUYER, ADMIN):
            with pytest.raises(DealError, match="available for deletion"):
                await self.transactions.delete_unclaimed("deal", actor)
        assert (await self.row(Deal)).status == "unclaimed"

        await self.transactions.delete_unclaimed("deal", SELLER)
        async with self.db.sessions() as session:
            assert await session.get(Deal, "deal") is None

    async def test_creator_cannot_delete_a_deal_after_acceptance(self):
        await self.db.register_deal(
            "deal", SELLER, BUYER, "Test terms", "unclaimed", Decimal("9.50"), SELLER
        )
        await self.transactions.accept("deal", BUYER, 3)

        with pytest.raises(DealError, match="available for deletion"):
            await self.transactions.delete_unclaimed("deal", SELLER)
        assert (await self.row(Deal)).status == "claimed"

    async def test_attachment_upload_checks_role_and_current_state(self):
        await self.paid_deal()

        for actor in (OTHER, BUYER, ADMIN):
            with pytest.raises(DealError, match="Only the seller"):
                await self.transactions.begin_attachment_upload("deal", actor)
            with pytest.raises(DealError, match="Only the seller"):
                await self.transactions.add_attachment("deal", actor, "text", "Denied")
        assert await self.transactions.begin_attachment_upload("deal", SELLER) == {}

        await asyncio.gather(
            self.transactions.add_attachment("deal", SELLER, "text", "First"),
            self.transactions.add_attachment("deal", SELLER, "text", "Second"),
        )
        await self.transactions.mark_complete("deal", SELLER)

        with pytest.raises(DealError, match="active deal"):
            await self.transactions.begin_attachment_upload("deal", SELLER)
        with pytest.raises(DealError, match="active deal"):
            await self.transactions.add_attachment("deal", SELLER, "text", "Too late")
        contents = await self.transactions.view_attachments("deal", ADMIN, [ADMIN])
        assert sorted(contents["text"]) == ["First", "Second"]

    async def test_attachment_reads_check_access_after_a_dispute_is_opened(self):
        await self.paid_deal()
        await self.transactions.add_attachment("deal", SELLER, "documents", "test-document")
        await self.transactions.confirm_completion("deal", BUYER)
        expected = {"documents": ["test-document"]}

        with pytest.raises(DealError, match="not available"):
            await self.transactions.view_attachments("deal", OTHER, [ADMIN])
        assert await self.transactions.view_attachments("deal", BUYER, [ADMIN]) == expected
        await self.transactions.open_dispute("deal", BUYER, [ADMIN])

        with pytest.raises(DealError, match="not available"):
            await self.transactions.view_attachments("deal", BUYER, [ADMIN])
        assert await self.transactions.view_attachments("deal", ADMIN, [ADMIN]) == expected

    async def test_unpaid_dispute_requires_admin_and_rejects_stale_decisions(self):
        await self.db.register_deal(
            "deal", SELLER, BUYER, "Test terms", "unclaimed", Decimal("9.50"), SELLER
        )
        await self.transactions.accept("deal", BUYER, 3)
        await self.transactions.open_dispute("deal", BUYER, [ADMIN])

        with pytest.raises(DealError, match="administrators only"):
            await self.transactions.review_dispute("deal", BUYER, [ADMIN])
        with pytest.raises(DealError, match="administrators only"):
            await self.transactions.resolve_unpaid_dispute("deal", BUYER, [ADMIN], "delete")
        assert not await self.transactions.review_dispute("deal", ADMIN, [ADMIN])
        result = await self.transactions.resolve_unpaid_dispute("deal", ADMIN, [ADMIN], "continue")
        assert result["status"] == "claimed"

        with pytest.raises(DealError, match="no longer in dispute"):
            await self.transactions.review_dispute("deal", ADMIN, [ADMIN])
        with pytest.raises(DealError, match="no longer in dispute"):
            await self.transactions.resolve_unpaid_dispute("deal", ADMIN, [ADMIN], "delete")

        await self.transactions.open_dispute("deal", BUYER, [ADMIN])
        await self.transactions.resolve_unpaid_dispute("deal", ADMIN, [ADMIN], "delete")
        async with self.db.sessions() as session:
            assert await session.get(Deal, "deal") is None

    async def test_only_one_user_can_accept_an_open_deal(self):
        await self.db.register_deal(
            "deal", SELLER, None, "Test terms", "unclaimed", Decimal("9.50"), SELLER
        )
        results = await asyncio.gather(
            self.transactions.accept("deal", BUYER, 3),
            self.transactions.accept("deal", OTHER, 3),
            return_exceptions=True,
        )
        assert sum(isinstance(result, DealError) for result in results) == 1
        deal = await self.db.get_deal(deal_id="deal")
        assert deal["client_id"] in (BUYER, OTHER)
        assert deal["status"] == "claimed"

    async def test_targeted_invitation_cannot_be_claimed_by_another_user(self):
        await self.db.register_deal(
            "deal", SELLER, BUYER, "Test terms", "unclaimed", Decimal("9.50"), SELLER
        )
        with pytest.raises(DealError):
            await self.transactions.accept("deal", OTHER, 3)
        assert (await self.db.get_deal(deal_id="deal"))["status"] == "unclaimed"

    async def test_payment_is_recorded_once_and_wrong_terms_are_rejected(self):
        invoice = await self.invoice()
        for invalid_invoice in (
            replace(invoice, asset="TON"),
            replace(invoice, amount=invoice.amount - Decimal("0.01")),
        ):
            with pytest.raises(DealError, match="amount or asset"):
                await self.transactions.confirm_payment("deal", BUYER, INVOICE_ID, invalid_invoice)
        for unbound_invoice in (replace(invoice, payload=None), replace(invoice, payload="wrong")):
            with pytest.raises(DealError, match="does not match"):
                await self.transactions.confirm_payment("deal", BUYER, INVOICE_ID, unbound_invoice)
        with pytest.raises(DealError, match="not been confirmed"):
            await self.transactions.confirm_payment(
                "deal", BUYER, INVOICE_ID, replace(invoice, status="active")
            )
        with pytest.raises(DealError, match="Only the buyer"):
            await self.transactions.confirm_payment("deal", SELLER, INVOICE_ID, invoice)
        with pytest.raises(DealError, match="Only the buyer"):
            await self.transactions.recorded_payment("deal", OTHER, INVOICE_ID)
        results = await asyncio.gather(
            *(
                self.transactions.confirm_payment("deal", BUYER, INVOICE_ID, invoice)
                for _ in range(2)
            )
        )
        assert sorted(result.already_recorded for result in results) == [False, True]
        recorded = await self.transactions.recorded_payment("deal", BUYER, INVOICE_ID)
        assert recorded is not None
        assert recorded.already_recorded
        receipt = await self.row(Payment)
        assert (receipt.user_id, receipt.amount) == (BUYER, Decimal("10.26"))
        assert (await self.row(Invoice)).status == "paid"
        assert (await self.row(Deal)).status == "active"

    async def test_buyer_cannot_confirm_with_another_deals_invoice(self):
        own_invoice = await self.invoice()
        other_invoice = await self.invoice("other-deal", INVOICE_ID + 1)

        with pytest.raises(DealError, match="no longer active"):
            await self.transactions.recorded_payment("deal", BUYER, other_invoice.id)
        with pytest.raises(DealError, match="does not match"):
            await self.transactions.confirm_payment("deal", BUYER, own_invoice.id, other_invoice)
        await self.transactions.confirm_payment(
            "other-deal", BUYER, other_invoice.id, other_invoice
        )
        with pytest.raises(DealError, match="does not match"):
            await self.transactions.recorded_payment("deal", BUYER, other_invoice.id)

        assert (await self.row(Payment)).deal_id == "other-deal"
        assert (await self.db.get_deal(deal_id="deal"))["status"] == "claimed"

    async def test_confirmation_requires_the_same_buyer_on_the_deal_and_invoice(self):
        invoice = await self.invoice()
        assert (await self.row(Invoice)).buyer_id == BUYER

        async with self.db.sessions.begin() as session:
            await session.execute(
                update(Deal).where(Deal.deal_id == "deal").values(client_id=OTHER)
            )

        with pytest.raises(DealError, match="Only the buyer"):
            await self.transactions.recorded_payment("deal", BUYER, invoice.id)
        with pytest.raises(DealError, match="no longer active"):
            await self.transactions.confirm_payment("deal", OTHER, invoice.id, invoice)
        async with self.db.sessions() as session:
            assert await session.get(Payment, invoice.id) is None
        assert (await self.row(Deal)).status == "claimed"

    async def test_migration_binds_an_existing_invoice_to_the_buyer(self):
        await self.db.register_deal(
            "deal", SELLER, BUYER, "Test terms", "claimed", Decimal("9.50"), SELLER
        )

        def downgrade(connection: Connection) -> None:
            config = Config(str(PROJECT_ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.downgrade(config, "0001")

        async with self.db.engine.begin() as connection:
            await connection.run_sync(downgrade)
            await connection.execute(
                text(
                    "INSERT INTO invoices (id, deal_id, asset, amount, amount_usd, url) "
                    "VALUES (:id, 'deal', 'USDT', 10.26, 10.26, 'https://example.test/invoice')"
                ),
                {"id": INVOICE_ID},
            )
            await connection.run_sync(self.upgrade)

        invoice = await self.row(Invoice)
        assert invoice.buyer_id == BUYER
        assert invoice.provider_payload is None
        remote = ProviderInvoice(INVOICE_ID, invoice.asset, invoice.amount, "paid", invoice.url)
        payment = await self.transactions.confirm_payment("deal", BUYER, INVOICE_ID, remote)
        assert not payment.already_recorded
        assert (await self.row(Payment)).user_id == BUYER

    async def test_cancellation_blocks_confirmation_and_retires_invoice(self):
        invoice = await self.invoice()

        assert await self.transactions.begin_invoice_cancellation("deal", BUYER) == INVOICE_ID
        with pytest.raises(DealError, match="being cancelled"):
            await self.transactions.confirm_payment("deal", BUYER, INVOICE_ID, invoice)

        await self.transactions.finish_invoice_cancellation("deal", INVOICE_ID)
        assert (await self.row(Invoice)).status == "cancelled"
        with pytest.raises(DealError, match="no longer active"):
            await self.transactions.recorded_payment("deal", BUYER, INVOICE_ID)
        assert await self.transactions.begin_invoice("deal", BUYER) is None

    async def test_payment_and_deal_status_roll_back_together(self):
        invoice = await self.invoice()

        def fail_after_flush(session: Session) -> None:
            session.flush()
            raise RuntimeError("Simulated interruption after writing both rows")

        factory = self.db.sessions.class_.sync_session_class
        event.listen(factory, "before_commit", fail_after_flush)
        try:
            with pytest.raises(RuntimeError, match="Simulated interruption"):
                await self.transactions.confirm_payment("deal", BUYER, INVOICE_ID, invoice)
        finally:
            event.remove(factory, "before_commit", fail_after_flush)
        async with self.db.sessions() as session:
            assert await session.get(Payment, INVOICE_ID) is None
        assert (await self.row(Invoice)).status == "active"
        assert (await self.db.get_deal(deal_id="deal"))["status"] == "claimed"

    async def test_dispute_pauses_payout_and_buyer_ruling_reassigns_it(self):
        await self.due_payout()
        assert (await self.row(Payout)).user_id == SELLER
        await self.transactions.open_dispute("deal", BUYER, [ADMIN])
        assert (await self.row(Payout)).status == "paused"
        assert await self.transactions.claim_payout() is None
        with pytest.raises(DealError, match="administrators only"):
            await self.transactions.resolve_dispute("deal", BUYER, [ADMIN], "buyer", DECISION)
        assert await self.transactions.review_dispute("deal", ADMIN, [ADMIN])
        with pytest.raises(DealError, match="no longer valid"):
            await self.transactions.resolve_unpaid_dispute("deal", ADMIN, [ADMIN], "delete")
        await self.transactions.resolve_dispute("deal", ADMIN, [ADMIN], "buyer", DECISION)
        payout = await self.row(Payout)
        assert (payout.user_id, payout.status) == (BUYER, "pending")
        assert payout.due_at > utc_now()
        assert (payout.dispute_winner, payout.dispute_decision) == ("buyer", DECISION)

        await self.make_payout_due()
        provider, notify = payout_provider(), AsyncMock()
        await process_payouts(self.transactions, provider, notify)
        provider.create_check.assert_awaited_once_with(CHECK.amount, "USDT", BUYER)
        notify.assert_awaited_once()
        assert notify.await_args_list[0].args[0]["user_id"] == BUYER
        assert (await self.row(Payout)).check_id == CHECK.id

    async def test_seller_ruling_schedules_one_payout(self):
        await self.paid_deal()
        await self.transactions.open_dispute("deal", BUYER, [ADMIN])
        await self.transactions.resolve_dispute("deal", ADMIN, [ADMIN], "seller", DECISION)
        with pytest.raises(DealError, match="no longer in dispute"):
            await self.transactions.resolve_dispute("deal", ADMIN, [ADMIN], "seller", DECISION)
        payout = await self.row(Payout)
        assert (payout.user_id, payout.dispute_winner, payout.dispute_decision) == (
            SELLER,
            "seller",
            DECISION,
        )
        await self.make_payout_due()
        provider, notify = payout_provider(), AsyncMock()
        await process_payouts(self.transactions, provider, notify)
        await process_payouts(self.transactions, provider, notify)
        provider.create_check.assert_awaited_once_with(CHECK.amount, "USDT", SELLER)
        notify.assert_awaited_once()
        assert notify.await_args_list[0].args[0]["user_id"] == SELLER

    async def test_admin_can_cancel_a_paid_ruling_only_before_its_payout_deadline(self):
        await self.paid_deal()
        await self.transactions.open_dispute("deal", BUYER, [ADMIN])
        ruled_at = utc_now()
        with patch("tgbot.services.deal_transactions.utc_now", return_value=ruled_at):
            await self.transactions.resolve_dispute("deal", ADMIN, [ADMIN], "seller", DECISION)

        deadline = (await self.row(Payout)).due_at
        assert deadline == ruled_at + timedelta(minutes=5)
        token = ruling_deadline_id(deadline)
        before_deadline = deadline - timedelta(microseconds=1)
        with patch("tgbot.services.deal_transactions.utc_now", return_value=before_deadline):
            assert await self.transactions.claim_payout() is None
            with pytest.raises(DealError, match="already resolved"):
                await self.transactions.open_dispute("deal", BUYER, [ADMIN])
            with pytest.raises(DealError, match="already resolved"):
                await self.transactions.open_dispute("deal", ADMIN, [ADMIN], admin_action=True)
            with pytest.raises(DealError, match="administrators only"):
                await self.transactions.cancel_dispute_resolution("deal", BUYER, [ADMIN], token)
            deal = await self.transactions.cancel_dispute_resolution("deal", ADMIN, [ADMIN], token)

        assert deal["status"] == "disputed"
        assert (await self.row(Payout)).status == "paused"
        with patch("tgbot.services.deal_transactions.utc_now", return_value=deadline):
            assert await self.transactions.claim_payout() is None
            new_ruling = await self.transactions.resolve_dispute(
                "deal", ADMIN, [ADMIN], "buyer", DECISION
            )
            with pytest.raises(DealError, match="no longer be cancelled"):
                await self.transactions.cancel_dispute_resolution("deal", ADMIN, [ADMIN], token)

        new_deadline = new_ruling["payout_due_at"]
        with patch("tgbot.services.deal_transactions.utc_now", return_value=new_deadline):
            with pytest.raises(DealError, match="window has ended"):
                await self.transactions.cancel_dispute_resolution(
                    "deal", ADMIN, [ADMIN], ruling_deadline_id(new_deadline)
                )
            payout_work = await self.transactions.claim_payout()
        assert payout_work is not None
        assert payout_work["user_id"] == BUYER

    async def test_concurrent_workers_issue_one_check_and_retry_delivery(self):
        await self.due_payout()
        provider = payout_provider()
        entered = asyncio.Event()
        release = asyncio.Event()

        async def create_check(*args):
            entered.set()
            await release.wait()
            return CHECK

        provider.create_check.side_effect = create_check
        notify = AsyncMock(side_effect=[RuntimeError("Telegram unavailable"), None])
        notify_other = AsyncMock(side_effect=[RuntimeError("Telegram unavailable"), None])
        worker = asyncio.create_task(
            process_payouts(self.transactions, provider, notify, notify_other)
        )
        try:
            await asyncio.wait_for(entered.wait(), 5)
            with pytest.raises(DealError):
                await self.transactions.open_dispute("deal", BUYER, [ADMIN])
            await process_payouts(self.transactions, provider, notify, notify_other)
        finally:
            release.set()
            await worker

        provider.quote_check.assert_awaited_once_with(Decimal("9.50"), "USDT")
        provider.create_check.assert_awaited_once_with(CHECK.amount, "USDT", SELLER)
        payout = await self.row(Payout)
        assert (payout.check_id, payout.status) == (1001, "issued")
        assert payout.notified_at is None
        notify_other.assert_not_awaited()
        assert (await self.db.get_deal(deal_id="deal"))["status"] == "closed"
        async with self.db.sessions.begin() as session:
            await session.execute(
                update(Payout).values(notify_until=utc_now() - timedelta(seconds=1))
            )
        await process_payouts(self.transactions, provider, notify, notify_other)
        assert notify.await_count == 2
        assert notify.await_args_list[-1].args[0]["check_url"] == CHECK.url
        notify_other.assert_awaited_once()
        assert (await self.row(Payout)).other_notified_at is None

        async with self.db.sessions.begin() as session:
            await session.execute(
                update(Payout).values(other_notify_until=utc_now() - timedelta(seconds=1))
            )
        await process_payouts(self.transactions, provider, notify, notify_other)
        assert notify.await_count == 2
        assert notify_other.await_count == 2
        assert provider.create_check.await_count == 1
        payout = await self.row(Payout)
        assert payout.notified_at is not None
        assert payout.other_notified_at is not None

    async def test_known_check_is_reconciled_after_finalization_fails(self):
        await self.due_payout()
        provider, notify = payout_provider(), AsyncMock()
        provider.get_check.side_effect = [replace(CHECK, amount=Decimal("3.81")), CHECK]

        def fail_finalization(session: Session) -> None:
            if any(isinstance(row, Payout) and row.status == "issued" for row in session.dirty):
                session.flush()
                raise RuntimeError("Simulated database error after check creation")

        factory = self.db.sessions.class_.sync_session_class
        event.listen(factory, "before_commit", fail_finalization)
        try:
            await process_payouts(self.transactions, provider, notify)
        finally:
            event.remove(factory, "before_commit", fail_finalization)

        payout = await self.row(Payout)
        assert (payout.status, payout.check_id, payout.check_url, payout.requested_amount) == (
            "needs_review",
            CHECK.id,
            CHECK.url,
            CHECK.amount,
        )
        assert (await self.row(Deal)).status == "unpaid"
        notify.assert_not_awaited()

        await process_payouts(self.transactions, provider, notify)
        await process_payouts(self.transactions, provider, notify)
        provider.get_check.assert_awaited_once_with(CHECK.id)
        assert (await self.row(Payout)).status == "needs_review"
        notify.assert_not_awaited()

        async with self.db.sessions.begin() as session:
            await session.execute(
                update(Payout).values(reconcile_after=utc_now() - timedelta(seconds=1))
            )
        await asyncio.gather(
            process_payouts(self.transactions, provider, notify),
            process_payouts(self.transactions, provider, notify),
        )

        assert provider.get_check.await_count == 2
        provider.create_check.assert_awaited_once_with(CHECK.amount, "USDT", SELLER)
        notify.assert_awaited_once()
        assert notify.await_args_list[-1].args[0]["check_url"] == CHECK.url
        assert (await self.row(Payout)).status == "issued"
        assert (await self.row(Deal)).status == "closed"

    async def test_closed_deal_supports_one_buyer_review(self):
        await self.due_payout()
        claimed = await self.transactions.claim_payout()
        assert claimed is not None
        await self.transactions.prepare_payout_request(claimed["deal_id"], CHECK.amount)
        await self.transactions.issue_payout(claimed["deal_id"], CHECK)
        assert not await self.db.register_feedback(
            SELLER, "deal", "Outsider", Decimal("4.5"), author_id=OTHER
        )
        assert await self.db.register_feedback(
            SELLER, "deal", "Recommended", Decimal("4.5"), author_id=BUYER
        )
        assert not await self.db.register_feedback(
            SELLER, "deal", "Duplicate", Decimal("5"), author_id=BUYER
        )
        assert (await self.db.get_feedback(deal_id="deal"))["rate"] == Decimal("4.5")

    async def test_lost_check_response_requires_review_without_retry(self):
        await self.due_payout()
        provider = payout_provider()
        provider.create_check.side_effect = TimeoutError
        notify = AsyncMock()
        with self.assertLogs("tgbot.services.payout_worker", level="ERROR"):
            await process_payouts(self.transactions, provider, notify)
        await process_payouts(self.transactions, provider, notify)
        provider.create_check.assert_awaited_once()
        provider.get_check.assert_not_awaited()
        notify.assert_not_awaited()
        payout = await self.row(Payout)
        assert (payout.status, payout.check_id, payout.requested_amount) == (
            "needs_review",
            None,
            CHECK.amount,
        )
        assert (await self.db.get_deal(deal_id="deal"))["status"] == "unpaid"

    async def test_migration_keeps_legacy_notification_history(self):
        await self.due_payout()
        claimed = await self.transactions.claim_payout()
        assert claimed is not None
        await self.transactions.prepare_payout_request(claimed["deal_id"], CHECK.amount)
        await self.transactions.issue_payout(claimed["deal_id"], CHECK)
        notice = await self.transactions.claim_payout_notification()
        assert notice is not None
        await self.transactions.finish_payout_notification("deal", notice["notify_until"])

        def downgrade(connection: Connection) -> None:
            config = Config(str(PROJECT_ROOT / "alembic.ini"))
            config.attributes["connection"] = connection
            command.downgrade(config, "0002")

        async with self.db.engine.begin() as connection:
            await connection.run_sync(downgrade)
            await connection.run_sync(self.upgrade)

        payout = await self.row(Payout)
        assert payout.check_id == CHECK.id
        assert payout.notified_at is not None
        assert payout.other_notified_at == payout.notified_at
        assert await self.transactions.claim_payout_notification() is None
        assert await self.transactions.claim_payout_notification(other_party=True) is None

    async def test_stale_processing_attempt_is_never_reclaimed(self):
        await self.due_payout()
        await self.transactions.claim_payout()
        async with self.db.sessions.begin() as session:
            await session.execute(
                update(Payout).values(started_at=utc_now() - timedelta(minutes=10))
            )
        provider, notify = AsyncMock(), AsyncMock()
        with self.assertLogs("tgbot.services.payout_worker", level="ERROR"):
            await process_payouts(self.transactions, provider, notify)
        provider.create_check.assert_not_awaited()
        assert (await self.row(Payout)).status == "needs_review"
