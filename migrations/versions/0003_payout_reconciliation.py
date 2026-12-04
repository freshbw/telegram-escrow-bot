"""Store the ruling, payout request, and separate delivery state.

Revision ID: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payouts", sa.Column("requested_amount", sa.Numeric(38, 18)))
    op.add_column("payouts", sa.Column("reconcile_after", sa.DateTime(timezone=True)))
    op.add_column("payouts", sa.Column("other_notified_at", sa.DateTime(timezone=True)))
    op.add_column("payouts", sa.Column("other_notify_until", sa.DateTime(timezone=True)))
    op.add_column("payouts", sa.Column("dispute_winner", sa.String(6)))
    op.add_column("payouts", sa.Column("dispute_decision", sa.Text()))
    op.create_check_constraint("ck_payouts_requested_amount", "payouts", "requested_amount > 0")
    op.create_check_constraint(
        "ck_payouts_dispute_winner", "payouts", "dispute_winner IN ('buyer', 'seller')"
    )
    # Treat historical recipient deliveries as complete for both notices.
    op.execute("UPDATE payouts SET other_notified_at = notified_at WHERE notified_at IS NOT NULL")


def downgrade() -> None:
    op.drop_constraint("ck_payouts_dispute_winner", "payouts", type_="check")
    op.drop_constraint("ck_payouts_requested_amount", "payouts", type_="check")
    op.drop_column("payouts", "dispute_decision")
    op.drop_column("payouts", "dispute_winner")
    op.drop_column("payouts", "other_notify_until")
    op.drop_column("payouts", "other_notified_at")
    op.drop_column("payouts", "reconcile_after")
    op.drop_column("payouts", "requested_amount")
