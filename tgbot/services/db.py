from decimal import Decimal
from typing import Any

from sqlalchemy import delete, inspect, literal, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from sqlalchemy.sql import ColumnElement

from tgbot.data.config import CryptoPayNetwork
from tgbot.data.models import (
    Base,
    CryptoPayEnvironment,
    Deal,
    Feedback,
    Invoice,
    Payment,
    Payout,
    User,
)

PAGE_SIZE = 20


def deal_participant(user_id: int) -> ColumnElement[bool]:
    return or_(Deal.seller_id == user_id, Deal.client_id == user_id)


def record(row: Base) -> dict[str, Any]:
    return {column.key: getattr(row, column.key) for column in inspect(type(row)).column_attrs}


class DB:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def close(self):
        await self.engine.dispose()

    async def require_crypto_pay_network(self, network: CryptoPayNetwork) -> None:
        async with self.sessions.begin() as session:
            await session.execute(
                insert(CryptoPayEnvironment)
                .values(id=1, network=network.value)
                .on_conflict_do_nothing(index_elements=[CryptoPayEnvironment.id])
            )
            saved_network = await session.scalar(
                select(CryptoPayEnvironment.network).where(CryptoPayEnvironment.id == 1)
            )
            if saved_network != network.value:
                raise RuntimeError(
                    f"The database is bound to Crypto Pay {saved_network}. "
                    f"Use a separate database for {network.value}."
                )

    async def _one(self, statement):
        async with self.sessions() as session:
            row = await session.scalar(statement)
            return record(row) if row is not None else None

    async def _many(self, statement):
        async with self.sessions() as session:
            return [record(row) for row in await session.scalars(statement)]

    async def _write(self, statement):
        async with self.sessions.begin() as session:
            await session.execute(statement)

    async def register_user(self, id, username, first_name):
        statement = insert(User).values(id=id, username=username, first_name=first_name)
        await self._write(
            statement.on_conflict_do_update(
                index_elements=[User.id],
                set_={
                    "username": statement.excluded.username,
                    "first_name": statement.excluded.first_name,
                },
                where=or_(User.username != username, User.first_name != first_name),
            )
        )

    async def get_user(self, **filters):
        return await self._one(select(User).filter_by(**filters).order_by(User.id))

    async def update_user(self, id, **values):
        if "is_ban" in values and isinstance(values["is_ban"], str):
            values["is_ban"] = values["is_ban"] == "True"
        await self._write(update(User).where(User.id == id).values(**values))

    async def delete_user(self, id):
        await self._write(delete(User).where(User.id == id))

    async def all_users(self):
        return await self._many(select(User).order_by(User.id))

    async def get_users_paginated(self, page_number):
        return await self._many(self._page(select(User).order_by(User.id), page_number))

    async def register_deal(
        self, deal_id, seller_id, client_id, description, status, price, creator_id, attachments="-"
    ):
        await self._write(
            insert(Deal).values(
                deal_id=deal_id,
                seller_id=seller_id or None,
                client_id=client_id or None,
                description=description,
                status=status,
                price=Decimal(str(price)),
                creator_id=creator_id,
                attachments=attachments,
            )
        )

    async def get_deal(self, **filters):
        return await self._one(select(Deal).filter_by(**filters).order_by(Deal.deal_id))

    async def get_payout(self, deal_id: str):
        return await self._one(select(Payout).where(Payout.deal_id == deal_id))

    async def all_deals(self):
        return await self._many(self._deals())

    async def all_active_deals(self):
        return await self._many(self._deals().where(Deal.status.not_in(("closed", "unclaimed"))))

    async def all_paid_deals(self):
        return await self._many(
            self._deals().where(Deal.status.not_in(("closed", "unclaimed", "claimed")))
        )

    async def all_status_deals(self, status):
        return await self._many(self._deals().where(Deal.status == status))

    async def user_deals(self, user_id):
        return await self._many(self._deals().where(deal_participant(user_id)))

    async def user_deals_with_status(self, user_id, statuses):
        return await self._many(
            self._deals().where(deal_participant(user_id), Deal.status.in_(statuses))
        )

    async def get_deals_paginated(self, page_number):
        return await self._many(self._page(self._deals(), page_number))

    async def get_deals_paginated_status(self, page_number, status):
        return await self._many(self._page(self._deals().where(Deal.status == status), page_number))

    async def get_deals_by_user_paginated(self, page_number, user_id):
        return await self._many(
            self._page(self._deals().where(deal_participant(user_id)), page_number)
        )

    async def register_feedback(self, seller_id, deal_id, text, rate, *, author_id):
        statement = insert(Feedback).from_select(
            ["deal_id", "seller_id", "author_id", "text", "rate"],
            select(
                Deal.deal_id,
                Deal.seller_id,
                Deal.client_id,
                literal(text),
                literal(Decimal(str(rate))),
            ).where(
                Deal.deal_id == deal_id,
                Deal.status == "closed",
                Deal.client_id == author_id,
                Deal.seller_id == seller_id,
            ),
        )
        async with self.sessions.begin() as session:
            result = await session.execute(
                statement.on_conflict_do_nothing(index_elements=[Feedback.deal_id]).returning(
                    Feedback.deal_id
                )
            )
            return result.scalar_one_or_none() is not None

    async def get_feedback(self, **filters):
        return await self._one(select(Feedback).filter_by(**filters).order_by(Feedback.deal_id))

    async def delete_feedback(self, deal_id):
        await self._write(delete(Feedback).where(Feedback.deal_id == deal_id))

    async def all_feedback(self):
        return await self._many(select(Feedback).order_by(Feedback.deal_id))

    async def user_feedback(self, user_id):
        return await self._many(
            select(Feedback)
            .where(Feedback.seller_id == user_id)
            .order_by(Feedback.date.desc(), Feedback.deal_id)
        )

    async def get_refill(self, receipt):
        return await self._one(select(Payment).where(Payment.invoice_id == int(receipt)))

    async def all_refills(self):
        return await self._many(select(Payment).order_by(Payment.date, Payment.invoice_id))

    async def all_refills_by_asset(self, asset):
        return await self._many(
            select(Payment).where(Payment.asset == asset).order_by(Payment.date, Payment.invoice_id)
        )

    async def get_active_invoice(self, deal_id):
        return await self._one(
            select(Invoice).where(Invoice.deal_id == deal_id, Invoice.status == "active")
        )

    @staticmethod
    def _deals():
        return select(Deal).order_by(Deal.date, Deal.deal_id)

    @staticmethod
    def _page(statement, page_number):
        return statement.offset((max(page_number, 1) - 1) * PAGE_SIZE).limit(PAGE_SIZE)
