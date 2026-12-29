"""Store exact fares, user-scoped booking attempts and pending events."""
from alembic import op
import sqlalchemy as sa

revision = "20261227booking"
down_revision = "20260718base"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("booking", "total_price", type_=sa.Numeric(14, 2),
                    postgresql_using="round(total_price::numeric, 2)")
    op.create_check_constraint("ck_booking_price", "booking",
                               "total_price >= 0 AND total_price < 1000000000000")
    op.add_column("booking", sa.Column("idempotency_key", sa.Uuid(), nullable=True))
    op.add_column("booking", sa.Column("request_hash", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_booking_attempt", "booking", ["user_id", "idempotency_key"])
    op.create_table(
        "booking_outbox",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("booking_id", sa.Uuid(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_outbox_booking_id", "booking_outbox", ["booking_id", "id"])


def downgrade():
    op.drop_table("booking_outbox")
    op.drop_constraint("uq_booking_attempt", "booking", type_="unique")
    op.drop_column("booking", "request_hash")
    op.drop_column("booking", "idempotency_key")
    op.drop_constraint("ck_booking_price", "booking", type_="check")
    op.alter_column("booking", "total_price", type_=sa.Float())
