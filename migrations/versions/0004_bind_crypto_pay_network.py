"""Bind the database to one Crypto Pay network.

Revision ID: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "crypto_pay_environment",
        sa.Column("id", sa.SmallInteger(), primary_key=True, autoincrement=False),
        sa.Column("network", sa.String(7), nullable=False),
        sa.CheckConstraint("id = 1", name="ck_crypto_pay_environment_singleton"),
        sa.CheckConstraint(
            "network IN ('testnet', 'mainnet')", name="ck_crypto_pay_environment_network"
        ),
    )
    # Before network selection, every provider operation used testnet.
    op.execute(
        "INSERT INTO crypto_pay_environment (id, network) SELECT 1, 'testnet' "
        "WHERE EXISTS (SELECT 1 FROM invoices) OR EXISTS (SELECT 1 FROM payouts) "
        "OR EXISTS (SELECT 1 FROM deals WHERE invoice_operation IS NOT NULL)"
    )


def downgrade() -> None:
    op.drop_table("crypto_pay_environment")
