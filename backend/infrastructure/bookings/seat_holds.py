"""One flight/seat key for a temporary hold or a permanent assignment."""
from datetime import timedelta
from uuid import UUID

from sqlalchemy import delete, func, or_, text
from sqlalchemy.dialects.postgresql import insert
from sqlmodel import Session, select
from sqlalchemy.orm.attributes import flag_modified

from backend.external_services.demo_cabin import SELLABLE

from backend.models.bookings import Booking, DemoSeat

HOLD_DURATION = timedelta(minutes=10)


class SeatConflict(Exception):
    pass


def flight_key(segment: dict) -> str:
    departure = segment["departure"]
    return "|".join((segment["carrierCode"], str(segment["number"]), departure["iataCode"],
                     segment["arrival"]["iataCode"], departure["at"]))


def by_flight(db: Session, flights: list[str]) -> dict:
    inventory = {key: {"held": [], "occupied": [], "remaining": len(SELLABLE)}
                 for key in flights}
    if inventory:
        for key, seat, expiry in active_seats(db, list(inventory)):
            item = inventory[key]
            item["held" if expiry else "occupied"].append(seat)
            if seat in SELLABLE:
                item["remaining"] -= 1
    return inventory


def available_offers(db: Session, offers: list[dict]) -> list[dict]:
    """Overlay local capacity without modifying cached flight quotes."""
    routes = [[flight_key(seg) for leg in offer["itineraries"] for seg in leg["segments"]]
              for offer in offers]
    inventory = by_flight(db, [key for route in routes for key in route])
    result = []
    for offer, keys in zip(offers, routes):
        seats = [{"flightKey": key, "remaining": inventory[key]["remaining"]} for key in keys]
        result.append({**offer, "seatInventory": seats,
                       "numberOfBookableSeats": min(s["remaining"] for s in seats)})
    return result


def lock_flights(db: Session, keys):
    # All allocation paths acquire these locks in the same order, even for round trips.
    for key in sorted(set(keys)):
        db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:flight, 1))"),
                   {"flight": key})


def route_keys(offer: dict):
    return {seg["id"]: flight_key(seg)
            for route in offer["itineraries"] for seg in route["segments"]}


def claims(offer: dict) -> list[tuple[str, str]]:
    flights = route_keys(offer)
    result = []
    for passenger in offer.get("travelerPricings", []):
        for fare in passenger.get("fareDetailsBySegment", []):
            seat = (fare.get("additionalServices") or {}).get("chargeableSeatNumber")
            if seat:
                result.append((flights[fare["segmentId"]], seat))
    return sorted(result)


def lock_attempt(db: Session, user_id: UUID, key: UUID):
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:attempt, 0))"),
               {"attempt": f"{user_id}:{key}"})


def attempt_rows(db: Session, user_id: UUID, key: UUID):
    return db.exec(select(DemoSeat).where(
        DemoSeat.holder_id == user_id, DemoSeat.attempt_id == key,
        DemoSeat.booking_id.is_(None),
    ).order_by(DemoSeat.flight, DemoSeat.seat).with_for_update()
        .execution_options(populate_existing=True)).all()


def write_hold(db: Session, flight: str, seat: str, **values):
    # The expiry condition makes the seat reusable before the cleanup worker runs.
    stmt = insert(DemoSeat).values(flight=flight, seat=seat, **values)
    stmt = stmt.on_conflict_do_update(
        index_elements=["flight", "seat"], set_=values,
        where=DemoSeat.expires_at <= func.clock_timestamp())
    if not db.execute(stmt.returning(DemoSeat.seat)).scalar():
        raise SeatConflict(f"Seat {seat} was just taken. Choose another seat.")


def replace_hold(db: Session, user_id: UUID, key: UUID, offer: dict):
    requested = claims(offer)
    lock_attempt(db, user_id, key)
    lock_flights(db, route_keys(offer).values())
    if db.exec(select(Booking.id).where(
            Booking.user_id == user_id, Booking.idempotency_key == key)).first():
        raise SeatConflict("This booking was already submitted. Check My trips.")
    # A failed group selection must roll back every change, including deselections.
    with db.begin_nested():
        rows = attempt_rows(db, user_id, key)
        now = db.scalar(select(func.clock_timestamp()))
        deadline = min((row.expires_at for row in rows if row.expires_at > now),
                       default=now + HOLD_DURATION)
        previous = {(row.flight, row.seat) for row in rows if row.expires_at > now}
        for row in rows:
            if (row.flight, row.seat) not in requested:
                db.delete(row)
        db.flush()
        for flight, seat in requested:
            if (flight, seat) in previous:
                continue
            values = dict(holder_id=user_id, attempt_id=key, expires_at=deadline, booking_id=None)
            write_hold(db, flight, seat, **values)
    return deadline if requested else None


def attach_hold(db: Session, booking: Booking):
    """Verify explicit holds, then assign any missing seats atomically."""
    order = booking.amadeus_order_response
    offer = order["flightOffers"][0]
    flights = route_keys(offer)
    lock_flights(db, flights.values())
    expected = claims(offer)
    rows = attempt_rows(db, booking.user_id, booking.idempotency_key)
    now = db.scalar(select(func.clock_timestamp()))
    if ([(r.flight, r.seat) for r in rows] != expected or any(r.expires_at <= now for r in rows)):
        raise SeatConflict("Seat hold expired or changed. Please choose your seats again.")
    deadline = min((row.expires_at for row in rows), default=now + HOLD_DURATION)
    for row in rows:
        row.booking_id = booking.id

    # Assign unselected seats in cabin order
    # and use the earliest deadline so an automatic assignment cannot extend a hold.
    inventory = by_flight(db, list(flights.values()))
    free = {key: [seat for seat in SELLABLE
                  if seat not in item["held"] and seat not in item["occupied"]]
            for key, item in inventory.items()}
    for passenger, pricing in zip(order["travelers"], offer["travelerPricings"], strict=True):
        if pricing["travelerType"] == "HELD_INFANT":
            continue
        for fare in pricing["fareDetailsBySegment"]:
            key = flights[fare["segmentId"]]
            services = fare.setdefault("additionalServices", {})
            if services.get("chargeableSeatNumber"):
                continue
            if not free[key]:
                raise SeatConflict("Not enough seats remain on this flight. Choose another flight.")
            seat = free[key].pop(0)
            services["chargeableSeatNumber"] = seat
            # Reuse an expired row even if the cleanup worker has not run.
            values = dict(booking_id=booking.id, holder_id=booking.user_id,
                          attempt_id=booking.idempotency_key, expires_at=deadline)
            write_hold(db, key, seat, **values)
        passenger["seat"] = pricing["fareDetailsBySegment"][0]["additionalServices"]["chargeableSeatNumber"]
    flag_modified(booking, "amadeus_order_response")


def reserve_seats(db: Session, booking: Booking) -> bool:
    # A retry after expiry/decline can only reclaim a seat that is still free.
    requested = claims(booking.amadeus_order_response["flightOffers"][0])
    lock_flights(db, (flight for flight, _ in requested))
    if len(set(requested)) != len(requested):
        return False
    for flight, seat in requested:
        values = dict(booking_id=booking.id, expires_at=None, holder_id=None, attempt_id=None)
        stmt = insert(DemoSeat).values(flight=flight, seat=seat, **values)
        stmt = stmt.on_conflict_do_update(
            index_elements=["flight", "seat"], set_=values,
            where=or_(DemoSeat.booking_id == booking.id,
                      DemoSeat.expires_at <= func.clock_timestamp()))
        if not db.execute(stmt.returning(DemoSeat.seat)).scalar():
            return False
    return True


def active_seats(db: Session, flights: list[str]):
    return db.exec(select(DemoSeat.flight, DemoSeat.seat, DemoSeat.expires_at).where(
        DemoSeat.flight.in_(flights),
        or_(DemoSeat.expires_at.is_(None), DemoSeat.expires_at > func.clock_timestamp())
    ).order_by(DemoSeat.flight, DemoSeat.seat)).all()


def clear_expired(db: Session):
    db.execute(delete(DemoSeat).where(DemoSeat.expires_at <= func.now())
               .execution_options(synchronize_session=False))


def booking_deadline(db: Session, booking_id: UUID):
    return db.scalar(select(func.min(DemoSeat.expires_at)).where(
        DemoSeat.booking_id == booking_id, DemoSeat.expires_at > func.clock_timestamp()))
