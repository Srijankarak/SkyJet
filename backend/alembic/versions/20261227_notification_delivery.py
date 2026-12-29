"""Durable email queue with a unique receipt per recipient and event."""
from alembic import op
import sqlalchemy as sa

revision = "20261227delivery"
down_revision = "20261227booking"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "notification_delivery",
        sa.Column("key", sa.String(), primary_key=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("booking_id", sa.Uuid()),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("error", sa.String()),
        sa.Column("context", sa.JSON(), nullable=False),
        sa.Column("bell_created", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_delivery_due", "notification_delivery", ["status", "due_at"])
    op.create_index("ix_delivery_user", "notification_delivery", ["user_id", "created_at"])


def downgrade():
    op.drop_table("notification_delivery")
