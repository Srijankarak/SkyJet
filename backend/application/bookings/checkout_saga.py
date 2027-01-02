"""Orchestrate demo checkout. Each advance runs in a separate local transaction."""
from typing import Literal, Protocol

from backend.models.bookings import Booking, BookingStatus, CheckoutSaga
from backend.utils.constants import KafkaEventTypes as Event

Outcome = Literal["paid", "failed", "ticket_failed"]
ACTIVE = {"reserve", "capture", "issue", "refund", "release"}


class CheckoutSteps(Protocol):
    def reserve(self) -> bool: ...
    def capture(self) -> None: ...
    def issue(self) -> bool: ...
    def refund(self) -> str: ...
    def release(self) -> None: ...
    def publish(self, kind: str) -> None: ...


def transition(saga: CheckoutSaga, action: str, phase: str) -> None:
    # Assign a new list so SQLAlchemy tracks the JSON change.
    saga.history = [*saga.history, action]
    saga.phase = phase
    saga.retries = 0


def advance(saga: CheckoutSaga, booking: Booking, steps: CheckoutSteps) -> None:
    if saga.phase == "reserve":
        captured = saga.outcome == "razorpay_test"
        if steps.reserve():
            transition(saga, "reserved", "issue" if captured else "capture")
        else:
            saga.reason = "seat_unavailable"
            transition(saga, "seat_unavailable", "refund" if captured else "release")

    elif saga.phase == "capture":
        if saga.outcome == "failed":
            saga.reason = "payment_declined"
            transition(saga, "payment_declined", "release")
        else:
            steps.capture()
            transition(saga, "captured", "issue")

    elif saga.phase == "issue":
        if saga.outcome == "ticket_failed" or not steps.issue():
            saga.reason = "ticket_failed"
            transition(saga, "ticket_failed", "refund")
        else:
            booking.status = BookingStatus.PAID
            steps.publish(Event.PAYMENT_SUCCESSFUL)
            transition(saga, "ticket_ready", "completed")

    elif saga.phase == "refund":
        transition(saga, steps.refund(), "release")

    elif saga.phase == "release":
        steps.release()
        if saga.reason == "payment_declined":
            # No capture happened. The unpaid booking can be retried.
            steps.publish(Event.PAYMENT_FAILED)
            transition(saga, "released", "declined")
        else:
            booking.status = BookingStatus.CANCELLED
            steps.publish(Event.BOOKING_CANCELLED)
            if "refunded" in saga.history:
                steps.publish(Event.REFUND_CONFIRMED)
            transition(saga, "released", "compensated")


def describe(saga: CheckoutSaga) -> dict:
    return {
        "phase": saga.phase,
        "processing": saga.phase in ACTIVE,
        "reason": saga.reason,
        "steps": saga.history,
        "retries": saga.retries,
    }
