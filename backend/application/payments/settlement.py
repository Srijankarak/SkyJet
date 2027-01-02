"""Apply verified gateway facts under the booking lock shared with cancellation."""
import re
from datetime import datetime, timezone

from sqlmodel import Session

from backend.external_services.razorpay import InvalidPayment
from backend.models.bookings import Booking, BookingEvent, BookingStatus, CheckoutSaga
from backend.models.payments import RazorpayOrder
from backend.utils.constants import KafkaEventTypes as Event


def publish(db: Session, booking: Booking, kind: str) -> None:
    db.add(BookingEvent(booking_id=booking.id, payload={
        "event_type": kind, "booking_id": str(booking.id), "user_id": str(booking.user_id),
    }))


def matches_amount(entity: dict, order: RazorpayOrder) -> bool:
    return (entity.get("currency") == "INR" and type(entity.get("amount")) is int
            and entity["amount"] == order.amount)


def apply_payment(db: Session, booking: Booking, order: RazorpayOrder, payment: dict) -> None:
    pid = payment.get("id")
    if (not isinstance(pid, str) or not re.fullmatch(r"pay_[A-Za-z0-9]{1,64}", pid)
            or payment.get("order_id") != order.order_id or not matches_amount(payment, order)
            or booking.total_price * 100 != order.amount):
        raise InvalidPayment
    status = payment.get("status")
    # A failed attempt can precede a successful retry. Never undo a capture.
    if order.payment_id:
        if status == "captured" and order.payment_id != pid:
            raise InvalidPayment
        return
    if status == "failed":
        if order.status == "created" or order.authorized_id == pid:
            order.authorized_id = None
            order.status = "failed"
            if booking.status == BookingStatus.CONFIRMED:
                publish(db, booking, Event.PAYMENT_FAILED)
        return
    if status == "authorized":
        order.authorized_id = pid
        order.status = "authorized"
        if order.due_at is None:
            order.due_at = datetime.now(timezone.utc)
        return
    if status != "captured" or payment.get("captured") is not True:
        raise InvalidPayment

    now = datetime.now(timezone.utc)
    if booking.status != BookingStatus.CANCELLED and (
            booking.status != BookingStatus.CONFIRMED or db.get(CheckoutSaga, booking.id)):
        raise InvalidPayment
    order.authorized_id = None
    order.payment_id = pid
    order.attempts = 0
    if booking.status == BookingStatus.CANCELLED:
        order.status, order.due_at = "refund_pending", now
        return
    order.status, order.due_at = "captured", None
    db.add(CheckoutSaga(booking_id=booking.id, outcome="razorpay_test",
                        history=["razorpay_captured"], due_at=now))


def apply_refund(db: Session, booking: Booking, order: RazorpayOrder, refund: dict) -> None:
    rid = refund.get("id")
    if (not isinstance(rid, str) or not re.fullmatch(r"rfnd_[A-Za-z0-9]{1,64}", rid)
            or not order.payment_id or order.payment_id != refund.get("payment_id")
            or not matches_amount(refund, order) or (order.refund_id and order.refund_id != rid)):
        raise InvalidPayment
    if order.status == "refunded":
        return
    if order.status not in {"refund_pending", "refund_failed"}:
        raise InvalidPayment
    status = refund.get("status")
    if status not in {"pending", "processed", "failed"}:
        raise InvalidPayment
    order.refund_id = rid
    if status == "pending":
        return
    if status == "failed" and order.status == "refund_failed":
        return
    order.due_at = None
    order.status = "refunded" if status == "processed" else "refund_failed"
    saga = db.get(CheckoutSaga, booking.id, populate_existing=True)
    if saga:
        saga.history = [*saga.history, "razorpay_" + order.status]
    if status == "processed":
        publish(db, booking, Event.REFUND_CONFIRMED)
