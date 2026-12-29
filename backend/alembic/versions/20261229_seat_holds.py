"""Keep temporary and permanent seats under the same uniqueness constraint."""
from alembic import op
import sqlalchemy as sa

revision = "20261229holds"
down_revision = "20261228rzp"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("demo_seat", "booking_id", nullable=True)
    op.add_column("demo_seat", sa.Column("holder_id", sa.Uuid(), sa.ForeignKey("userindb.id", ondelete="CASCADE")))
    op.add_column("demo_seat", sa.Column("attempt_id", sa.Uuid()))
    op.add_column("demo_seat", sa.Column("expires_at", sa.DateTime(timezone=True)))
    for name in ("attempt_id", "expires_at"):
        op.create_index(f"ix_demo_seat_{name}", "demo_seat", [name])
    op.create_check_constraint(
        "ck_demo_seat_ownership", "demo_seat",
        "(expires_at IS NULL AND booking_id IS NOT NULL AND holder_id IS NULL AND attempt_id IS NULL)"
        " OR (expires_at IS NOT NULL AND holder_id IS NOT NULL AND attempt_id IS NOT NULL)",
    )


def downgrade():
    op.execute("DELETE FROM demo_seat WHERE expires_at IS NOT NULL")
    op.drop_constraint("ck_demo_seat_ownership", "demo_seat", type_="check")
    for name in ("expires_at", "attempt_id", "holder_id"):
        op.drop_column("demo_seat", name)
    op.alter_column("demo_seat", "booking_id", nullable=False)
