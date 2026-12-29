"""Persist test checkout orders, reconciliation work and webhook receipts."""
from alembic import op
import sqlalchemy as sa

revision = "20261228rzp"
down_revision = "20261228saga"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "razorpay_order",
        sa.Column("booking_id", sa.Uuid(), sa.ForeignKey("booking.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("order_id", sa.String(), unique=True, nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("authorized_id", sa.String()),
        sa.Column("payment_id", sa.String(), unique=True),
        sa.Column("refund_id", sa.String(), unique=True),
        sa.Column("due_at", sa.DateTime(timezone=True)),
        sa.Column("attempts", sa.Integer(), nullable=False),
    )
    op.create_index("ix_razorpay_order_due_at", "razorpay_order", ["due_at"])
    op.create_table("razorpay_event", sa.Column("event_id", sa.String(128), primary_key=True))


def downgrade():
    op.drop_table("razorpay_event")
    op.drop_table("razorpay_order")
