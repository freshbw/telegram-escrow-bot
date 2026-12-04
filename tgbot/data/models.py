from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class CryptoPayEnvironment(Base):
    __tablename__ = "crypto_pay_environment"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_crypto_pay_environment_singleton"),
        CheckConstraint(
            "network IN ('testnet', 'mainnet')", name="ck_crypto_pay_environment_network"
        ),
    )

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, autoincrement=False)
    network: Mapped[str] = mapped_column(String(7))


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    username: Mapped[str] = mapped_column(index=True)
    first_name: Mapped[str]
    is_ban: Mapped[bool] = mapped_column(server_default=text("false"))
    reg_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deposit: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    total_buy: Mapped[int] = mapped_column(server_default="0")
    total_sell: Mapped[int] = mapped_column(server_default="0")
    total_buy_sum: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    total_sell_sum: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")


class Deal(Base):
    __tablename__ = "deals"
    __table_args__ = (
        CheckConstraint("price > 0", name="ck_deals_price"),
        CheckConstraint(
            "status IN ('unclaimed', 'claimed', 'active', 'completed', 'disputed', 'unpaid', 'closed')",
            name="ck_deals_status",
        ),
        CheckConstraint(
            "seller_id IS NULL OR client_id IS NULL OR seller_id <> client_id",
            name="ck_deals_parties",
        ),
        CheckConstraint(
            "creator_id IS NOT DISTINCT FROM seller_id OR creator_id IS NOT DISTINCT FROM client_id",
            name="ck_deals_creator_party",
        ),
    )

    deal_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    seller_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    client_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    creator_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), index=True)
    price: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    invoice_operation: Mapped[str | None] = mapped_column(String(12))
    attachments: Mapped[str] = mapped_column(Text, server_default="-")
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint("amount > 0 AND amount_usd > 0", name="ck_invoices_amount"),
        CheckConstraint("status IN ('active', 'paid', 'cancelled')", name="ck_invoices_status"),
        UniqueConstraint("provider_payload", name="uq_invoices_provider_payload"),
        Index(
            "ux_invoices_active_deal",
            "deal_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.deal_id"), index=True)
    buyer_id: Mapped[int] = mapped_column(ForeignKey("users.id", name="fk_invoices_buyer_id_users"))
    provider_payload: Mapped[str | None] = mapped_column(String(64))
    asset: Mapped[str] = mapped_column(String(12))
    amount: Mapped[Decimal] = mapped_column(Numeric(38, 18))
    amount_usd: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    url: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), server_default="active")


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (CheckConstraint("amount > 0 AND amount_usd > 0", name="ck_payments_amount"),)

    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"), primary_key=True)
    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.deal_id"), unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(38, 18))
    amount_usd: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    asset: Mapped[str] = mapped_column(String(12))
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Payout(Base):
    __tablename__ = "payouts"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_payouts_amount"),
        CheckConstraint(
            "status IN ('pending', 'paused', 'processing', 'issued', 'needs_review')",
            name="ck_payouts_status",
        ),
        CheckConstraint("requested_amount > 0", name="ck_payouts_requested_amount"),
        CheckConstraint("dispute_winner IN ('buyer', 'seller')", name="ck_payouts_dispute_winner"),
        Index("ix_payouts_status_due_at", "status", "due_at"),
    )

    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.deal_id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    asset: Mapped[str] = mapped_column(String(12))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    check_id: Mapped[int | None] = mapped_column(BigInteger, unique=True)
    check_url: Mapped[str | None] = mapped_column(Text)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notify_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    other_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    other_notify_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    requested_amount: Mapped[Decimal | None] = mapped_column(Numeric(38, 18))
    reconcile_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    dispute_winner: Mapped[str | None] = mapped_column(String(6))
    dispute_decision: Mapped[str | None] = mapped_column(Text)


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (CheckConstraint("rate >= 1 AND rate <= 5", name="ck_feedback_rate"),)

    deal_id: Mapped[str] = mapped_column(ForeignKey("deals.deal_id"), primary_key=True)
    seller_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    text: Mapped[str] = mapped_column(Text)
    rate: Mapped[Decimal] = mapped_column(Numeric)
    date: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
