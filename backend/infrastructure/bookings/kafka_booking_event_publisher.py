from uuid import UUID

from sqlmodel import Session

from backend.models.bookings import BookingEvent
from backend.utils.constants import KafkaEventTypes


class OutboxBookingEventPublisher:
    def __init__(self, session: Session):
        self.session = session

    def publish_booking_created(
        self,
        *,
        booking_id: UUID,
        user_id: UUID,
        pnr: str,
        user_email: str,
    ) -> None:
        self.session.add(BookingEvent(booking_id=booking_id, payload={
                "event_type": KafkaEventTypes.BOOKING_CREATED,
                "booking_id": str(booking_id),
                "user_id": str(user_id),
                "pnr": pnr,
                "user_email": user_email,
        }))

    def publish_booking_cancelled(
        self,
        *,
        booking_id: UUID,
        user_id: UUID,
        pnr: str | None,
        user_email: str,
    ) -> None:
        self.session.add(BookingEvent(booking_id=booking_id, payload={
                "event_type": KafkaEventTypes.BOOKING_CANCELLED,
                "booking_id": str(booking_id),
                "user_id": str(user_id),
                "pnr": pnr,
                "user_email": user_email,
        }))

    def publish_demo_refund(self, *, booking_id: UUID, user_id: UUID) -> None:
        self.session.add(BookingEvent(booking_id=booking_id, payload={
            "event_type": KafkaEventTypes.REFUND_CONFIRMED,
            "booking_id": str(booking_id), "user_id": str(user_id),
        }))
