from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, Column, DateTime
from sqlmodel import Field, SQLModel


class RazorpayOrder(SQLModel, table=True):
    __tablename__ = "razorpay_order"

    booking_id: UUID = Field(foreign_key="booking.id", primary_key=True, ondelete="CASCADE")
    order_id: str = Field(unique=True)
    amount: int = Field(sa_column=Column(BigInteger, nullable=False))  # INR paise
    status: str = "created"
    authorized_id: str | None = None
    payment_id: str | None = Field(default=None, unique=True)
    refund_id: str | None = Field(default=None, unique=True)
    due_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True), index=True))
    attempts: int = 0


class RazorpayEvent(SQLModel, table=True):
    __tablename__ = "razorpay_event"

    event_id: str = Field(primary_key=True, max_length=128)
