"""Persist the demo checkout cursor, simulated charge and selected seats."""
from alembic import op
import sqlalchemy as sa

revision = "20261228saga"
down_revision = "20261227delivery"
branch_labels = None
depends_on = None


def booking_key():
    return sa.Column("booking_id", sa.Uuid(), sa.ForeignKey("booking.id", ondelete="CASCADE"),
                     primary_key=True)


def upgrade():
    op.create_table(
        "checkout_saga", booking_key(),
        sa.Column("phase", sa.String(), nullable=False),
        sa.Column("outcome", sa.String(), nullable=False),
        sa.Column("reason", sa.String()),
        sa.Column("history", sa.JSON(), nullable=False),
        sa.Column("retries", sa.Integer(), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_checkout_saga_due_at", "checkout_saga", ["due_at"])
    op.create_table(
        "demo_capture", booking_key(),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("refunded_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "demo_seat",
        sa.Column("flight", sa.String(), primary_key=True),
        sa.Column("seat", sa.String(), primary_key=True),
        sa.Column("booking_id", sa.Uuid(), sa.ForeignKey("booking.id", ondelete="CASCADE"),
                  nullable=False),
    )
    op.create_index("ix_demo_seat_booking_id", "demo_seat", ["booking_id"])


def downgrade():
    op.drop_table("demo_seat")
    op.drop_table("demo_capture")
    op.drop_table("checkout_saga")
