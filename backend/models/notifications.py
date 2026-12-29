from sqlmodel import SQLModel, Field, Relationship
from sqlalchemy import Column, DateTime, Index, JSON
from typing import TYPE_CHECKING
import uuid
from datetime import datetime, timezone

if TYPE_CHECKING:
    from .users import UserInDB


class NotificationType:
    TICKET_UPLOADED = "ticket_uploaded"
    PAYMENT_SUCCESS = "payment_success"
    PAYMENT_FAILED = "payment_failed"
    BOOKING_CONFIRMED = "booking_confirmed"
    BOOKING_CANCELLED = "booking_cancelled"
    PASSWORD_CHANGED = "password_changed"
    GENERAL = "general"


class Notification(SQLModel, table=True):
    """Notification model - represents notifications sent to users"""

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True, nullable=False)
    user_id: uuid.UUID = Field(foreign_key="userindb.id", nullable=False)
    type: str = Field(default=NotificationType.GENERAL, nullable=False)
    message: str = Field(nullable=False)
    is_read: bool = Field(default=False, nullable=False)
    created_at: datetime = Field(
        sa_column=Column(
            DateTime(timezone=True),
            nullable=False,
            default=lambda: datetime.now(timezone.utc),
        )
    )
    user: "UserInDB" = Relationship(back_populates="notifications")

    __table_args__ = (
        Index("ix_notification_user_cursor", "user_id", "created_at", "id"),
    )



class Delivery(SQLModel, table=True):
    """A durable notification job. Terminal rows also serve as deduplication receipts."""

    __tablename__ = "notification_delivery"
    __table_args__ = (
        Index("ix_delivery_due", "status", "due_at"),
        Index("ix_delivery_user", "user_id", "created_at"),
    )

    key: str = Field(primary_key=True)
    user_id: uuid.UUID
    booking_id: uuid.UUID | None = None
    kind: str
    status: str = "pending"
    attempts: int = 0
    error: str | None = None
    context: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    bell_created: bool = False
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc),
                                 sa_column=Column(DateTime(timezone=True), nullable=False))
    due_at: datetime = Field(sa_column=Column(DateTime(timezone=True), nullable=False))
    sent_at: datetime | None = Field(default=None, sa_column=Column(DateTime(timezone=True)))
