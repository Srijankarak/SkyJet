from sqlmodel import SQLModel, Field, Relationship
from decimal import Decimal
from sqlalchemy import Column, JSON, DateTime, Index, Numeric, UniqueConstraint, CheckConstraint
import uuid
from typing import TYPE_CHECKING
from datetime import datetime, timezone

if TYPE_CHECKING:
    from .users import UserInDB


class BookingStatus:
    CONFIRMED = "confirmed"
    PAID = "paid"
    CANCELLED = "cancelled"
    REVERSED = "reversed"
    FAILED = "failed"
    PENDING = "pending"
    REFUNDED = "refunded"
    REFUND_PENDING = "refund_pending"  # Awaiting merchant approval


class Booking(SQLModel, table=True):
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4, primary_key=True, index=True, nullable=False
    )
    user_id: uuid.UUID = Field(foreign_key="userindb.id", nullable=False)
    flight_order_id: str = Field(nullable=False)

    status: str = Field(default=BookingStatus.CONFIRMED, nullable=False)
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            nullable=False,
            default=lambda: datetime.now(timezone.utc),
        )
    )
    total_price: Decimal = Field(default=Decimal("0.00"), sa_column=Column(Numeric(14, 2), nullable=False))
    idempotency_key: uuid.UUID | None = Field(default=None)
    request_hash: str | None = Field(default=None, max_length=64)
    user: "UserInDB" = Relationship(back_populates="bookings")

    amadeus_order_response: dict | None = Field(default=None, sa_column=Column(JSON))
    ticket_url: str | None = Field(default=None, nullable=True)

    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_booking_attempt"),
        CheckConstraint("total_price >= 0 AND total_price < 1000000000000", name="ck_booking_price"),
        Index("ix_booking_cursor", "created_at", "id"),
        Index("ix_booking_user_cursor", "user_id", "created_at", "id"),
    )



class BookingEvent(SQLModel, table=True):
    __tablename__ = "booking_outbox"
    __table_args__ = (Index("ix_outbox_booking_id", "booking_id", "id"),)

    id: int | None = Field(default=None, primary_key=True)
    booking_id: uuid.UUID
    payload: dict = Field(sa_column=Column(JSON, nullable=False))
    attempts: int = 0
    available_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class CheckoutSaga(SQLModel, table=True):
    """One durable demo checkout per booking, including its compensation cursor."""

    __tablename__ = "checkout_saga"
    booking_id: uuid.UUID = Field(foreign_key="booking.id", primary_key=True, ondelete="CASCADE")
    phase: str = "reserve"
    outcome: str
    reason: str | None = None
    history: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    retries: int = 0
    due_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True), index=True))


class DemoCapture(SQLModel, table=True):
    """A simulated charge has a single identity and can be refunded once."""

    __tablename__ = "demo_capture"
    booking_id: uuid.UUID = Field(foreign_key="booking.id", primary_key=True, ondelete="CASCADE")
    amount: Decimal = Field(sa_column=Column(Numeric(14, 2), nullable=False))
    captured_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    refunded_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True)))


class DemoSeat(SQLModel, table=True):
    __tablename__ = "demo_seat"
    flight: str = Field(primary_key=True)
    seat: str = Field(primary_key=True)
    booking_id: uuid.UUID | None = Field(default=None, foreign_key="booking.id", index=True, ondelete="CASCADE")
    holder_id: uuid.UUID | None = Field(default=None, foreign_key="userindb.id", ondelete="CASCADE")
    attempt_id: uuid.UUID | None = Field(default=None, index=True)
    expires_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True), index=True))

    __table_args__ = (
        CheckConstraint(
            "(expires_at IS NULL AND booking_id IS NOT NULL AND holder_id IS NULL AND attempt_id IS NULL)"
            " OR (expires_at IS NOT NULL AND holder_id IS NOT NULL AND attempt_id IS NOT NULL)",
            name="ck_demo_seat_ownership",
        ),
    )
