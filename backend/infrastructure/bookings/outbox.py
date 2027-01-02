"""Deliver committed booking events in order per booking, with at-least-once delivery."""
import asyncio
from datetime import datetime, timedelta, timezone
import json
import logging

from confluent_kafka import Producer
from sqlalchemy.orm import aliased
from sqlmodel import Session, select

from backend.crud.database import engine
from backend.models.bookings import BookingEvent
from backend.utils.constants import KafkaTopics

logger = logging.getLogger(__name__)


def dispatch_one(session: Session, producer: Producer) -> bool:
    older = aliased(BookingEvent)
    pending = select(older.id).where(
        older.booking_id == BookingEvent.booking_id, older.id < BookingEvent.id
    ).exists()
    event = session.exec(
        select(BookingEvent).where(
            BookingEvent.available_at <= datetime.now(timezone.utc), ~pending
        ).order_by(BookingEvent.id).limit(1).with_for_update(skip_locked=True)
    ).first()
    if not event:
        return False

    # Remove only after Kafka acknowledges this specific message.
    delivered = []
    try:
        producer.produce(
            KafkaTopics.BOOKING_EVENTS,
            key=str(event.booking_id),
            value=json.dumps({**event.payload, "event_id": str(event.id)}).encode(),
            callback=lambda error, msg: delivered.append(error is None),
        )
        producer.flush(6)
    except Exception:
        logger.exception("Could not publish booking event %s", event.id)
    if delivered == [True]:
        session.delete(event)
    else:
        event.attempts += 1
        delay = min(300, 2 ** min(event.attempts, 9))
        event.available_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
        logger.warning("Retrying booking event %s in %s seconds", event.id, delay)
    session.commit()
    return True


def dispatch_pending(producer):
    with Session(engine) as session:
        return dispatch_one(session, producer)


async def relay(shutdown: asyncio.Event, brokers: str):
    producer = Producer({"bootstrap.servers": brokers, "message.timeout.ms": 5000,
                         "enable.idempotence": True})
    while not shutdown.is_set():
        try:
            if await asyncio.to_thread(dispatch_pending, producer):
                continue
        except Exception:
            logger.exception("Booking outbox polling failed")
        try:
            await asyncio.wait_for(shutdown.wait(), timeout=2)
        except TimeoutError:
            pass
