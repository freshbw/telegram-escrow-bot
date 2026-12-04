"""Bind payment invoices to their buyers and provider payloads.

Revision ID: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("invoices", sa.Column("buyer_id", sa.BigInteger(), nullable=True))
    op.add_column("invoices", sa.Column("provider_payload", sa.String(64), nullable=True))
    op.execute(
        "UPDATE invoices SET buyer_id = deals.client_id "
        "FROM deals WHERE invoices.deal_id = deals.deal_id"
    )
    op.alter_column("invoices", "buyer_id", nullable=False)
    op.create_foreign_key("fk_invoices_buyer_id_users", "invoices", "users", ["buyer_id"], ["id"])
    op.create_unique_constraint("uq_invoices_provider_payload", "invoices", ["provider_payload"])


def downgrade() -> None:
    op.drop_constraint("uq_invoices_provider_payload", "invoices", type_="unique")
    op.drop_constraint("fk_invoices_buyer_id_users", "invoices", type_="foreignkey")
    op.drop_column("invoices", "provider_payload")
    op.drop_column("invoices", "buyer_id")
