"""initial PostgreSQL schema

Revision ID: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("username", sa.String(), nullable=False),
        sa.Column("first_name", sa.String(), nullable=False),
        sa.Column("is_ban", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "reg_date", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("deposit", sa.Numeric(precision=14, scale=2), server_default="0", nullable=False),
        sa.Column("total_buy", sa.Integer(), server_default="0", nullable=False),
        sa.Column("total_sell", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "total_buy_sum", sa.Numeric(precision=14, scale=2), server_default="0", nullable=False
        ),
        sa.Column(
            "total_sell_sum", sa.Numeric(precision=14, scale=2), server_default="0", nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_username"), "users", ["username"], unique=False)
    op.create_table(
        "deals",
        sa.Column("deal_id", sa.String(length=32), nullable=False),
        sa.Column("seller_id", sa.BigInteger(), nullable=True),
        sa.Column("client_id", sa.BigInteger(), nullable=True),
        sa.Column("creator_id", sa.BigInteger(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("invoice_operation", sa.String(length=12), nullable=True),
        sa.Column("attachments", sa.Text(), server_default="-", nullable=False),
        sa.Column(
            "date", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('unclaimed', 'claimed', 'active', 'completed', 'disputed', 'unpaid', 'closed')",
            name="ck_deals_status",
        ),
        sa.CheckConstraint(
            "creator_id IS NOT DISTINCT FROM seller_id OR creator_id IS NOT DISTINCT FROM client_id",
            name="ck_deals_creator_party",
        ),
        sa.CheckConstraint("price > 0", name="ck_deals_price"),
        sa.CheckConstraint(
            "seller_id IS NULL OR client_id IS NULL OR seller_id <> client_id",
            name="ck_deals_parties",
        ),
        sa.ForeignKeyConstraint(["client_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["creator_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["seller_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("deal_id"),
    )
    op.create_index(op.f("ix_deals_client_id"), "deals", ["client_id"], unique=False)
    op.create_index(op.f("ix_deals_seller_id"), "deals", ["seller_id"], unique=False)
    op.create_index(op.f("ix_deals_status"), "deals", ["status"], unique=False)
    op.create_table(
        "feedback",
        sa.Column("deal_id", sa.String(length=32), nullable=False),
        sa.Column("seller_id", sa.BigInteger(), nullable=False),
        sa.Column("author_id", sa.BigInteger(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("rate", sa.Numeric(), nullable=False),
        sa.Column(
            "date", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("rate >= 1 AND rate <= 5", name="ck_feedback_rate"),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["deal_id"], ["deals.deal_id"]),
        sa.ForeignKeyConstraint(["seller_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("deal_id"),
    )
    op.create_index(op.f("ix_feedback_seller_id"), "feedback", ["seller_id"], unique=False)
    op.create_table(
        "invoices",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("deal_id", sa.String(length=32), nullable=False),
        sa.Column("asset", sa.String(length=12), nullable=False),
        sa.Column("amount", sa.Numeric(precision=38, scale=18), nullable=False),
        sa.Column("amount_usd", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=12), server_default="active", nullable=False),
        sa.CheckConstraint("status IN ('active', 'paid', 'cancelled')", name="ck_invoices_status"),
        sa.CheckConstraint("amount > 0 AND amount_usd > 0", name="ck_invoices_amount"),
        sa.ForeignKeyConstraint(["deal_id"], ["deals.deal_id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_invoices_deal_id"), "invoices", ["deal_id"], unique=False)
    op.create_index(
        "ux_invoices_active_deal",
        "invoices",
        ["deal_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_table(
        "payouts",
        sa.Column("deal_id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("asset", sa.String(length=12), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("check_id", sa.BigInteger(), nullable=True),
        sa.Column("check_url", sa.Text(), nullable=True),
        sa.Column("notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notify_until", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('pending', 'paused', 'processing', 'issued', 'needs_review')",
            name="ck_payouts_status",
        ),
        sa.CheckConstraint("amount > 0", name="ck_payouts_amount"),
        sa.ForeignKeyConstraint(["deal_id"], ["deals.deal_id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("deal_id"),
        sa.UniqueConstraint("check_id"),
    )
    op.create_index("ix_payouts_status_due_at", "payouts", ["status", "due_at"], unique=False)
    op.create_table(
        "payments",
        sa.Column("invoice_id", sa.BigInteger(), nullable=False),
        sa.Column("deal_id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=38, scale=18), nullable=False),
        sa.Column("amount_usd", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("asset", sa.String(length=12), nullable=False),
        sa.Column(
            "date", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("amount > 0 AND amount_usd > 0", name="ck_payments_amount"),
        sa.ForeignKeyConstraint(["deal_id"], ["deals.deal_id"]),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("invoice_id"),
        sa.UniqueConstraint("deal_id"),
    )


def downgrade():
    op.drop_table("payments")
    op.drop_index("ix_payouts_status_due_at", table_name="payouts")
    op.drop_table("payouts")
    op.drop_index(
        "ux_invoices_active_deal",
        table_name="invoices",
        postgresql_where=sa.text("status = 'active'"),
    )
    op.drop_index(op.f("ix_invoices_deal_id"), table_name="invoices")
    op.drop_table("invoices")
    op.drop_index(op.f("ix_feedback_seller_id"), table_name="feedback")
    op.drop_table("feedback")
    op.drop_index(op.f("ix_deals_status"), table_name="deals")
    op.drop_index(op.f("ix_deals_seller_id"), table_name="deals")
    op.drop_index(op.f("ix_deals_client_id"), table_name="deals")
    op.drop_table("deals")
    op.drop_index(op.f("ix_users_username"), table_name="users")
    op.drop_table("users")
