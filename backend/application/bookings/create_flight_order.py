import hashlib
import json
from decimal import Decimal, InvalidOperation
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol
from uuid import UUID


@dataclass(frozen=True)
class CreatedFlightBooking:
    id: UUID
    flight_order_id: str
    status: str


class FlightOrderError(Exception):
    pass


class BookingKeyConflict(FlightOrderError):
    pass


class InvalidFlightOrderRequest(FlightOrderError):
    pass


class FlightOrderProviderError(FlightOrderError):
    pass


class FlightOrderProvider(Protocol):
    def create_order(self, order_request: dict[str, Any]) -> dict[str, Any]:
        ...


class FlightBookingRepository(Protocol):
    def commit(self) -> None: ...

    def lock_attempt(self, user_id: UUID, key: UUID, digest: str) -> CreatedFlightBooking | None:
        ...

    def create_booking(
        self,
        *,
        user_id: UUID,
        flight_order_id: str,
        order_response: dict[str, Any],
        total_price: Decimal,
        idempotency_key: UUID,
        request_hash: str,
    ) -> CreatedFlightBooking:
        ...


class UserBookingCache(Protocol):
    def invalidate_user_bookings(self, user_id: UUID) -> None:
        ...


class BookingEventPublisher(Protocol):
    def publish_booking_created(
        self,
        *,
        booking_id: UUID,
        user_id: UUID,
        pnr: str,
        user_email: str,
    ) -> None:
        ...


class CreateFlightOrder:
    def __init__(
        self,
        *,
        order_provider: FlightOrderProvider,
        booking_repository: FlightBookingRepository,
        booking_cache: UserBookingCache,
        event_publisher: BookingEventPublisher,
    ):
        self.order_provider = order_provider
        self.booking_repository = booking_repository
        self.booking_cache = booking_cache
        self.event_publisher = event_publisher

    def execute(
        self,
        *,
        user_id: UUID,
        user_email: str,
        order_request: Mapping[str, Any],
        idempotency_key: UUID,
    ) -> CreatedFlightBooking:
        request_body = dict(order_request)
        canonical = json.dumps(request_body, sort_keys=True, separators=(",", ":"), allow_nan=False)
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        existing = self.booking_repository.lock_attempt(user_id, idempotency_key, digest)
        if existing:
            return existing

        order_response = self.order_provider.create_order(request_body)
        flight_order_id = order_response.get("id")
        if not flight_order_id:
            raise FlightOrderProviderError(
                "Flight provider did not return an order id"
            )

        booking = self.booking_repository.create_booking(
            user_id=user_id,
            flight_order_id=flight_order_id,
            order_response=order_response,
            total_price=self._extract_total_price(order_response),
            idempotency_key=idempotency_key,
            request_hash=digest,
        )

        self.event_publisher.publish_booking_created(
            booking_id=booking.id,
            user_id=user_id,
            pnr=self._extract_pnr(order_response),
            user_email=user_email,
        )
        self.booking_repository.commit()
        self.booking_cache.invalidate_user_bookings(user_id)

        return booking

    @staticmethod
    def _extract_total_price(order_response: Mapping[str, Any]) -> Decimal:
        try:
            total = Decimal(str(order_response["flightOffers"][0]["price"]["grandTotal"]))
        except (KeyError, IndexError, InvalidOperation, ValueError, TypeError) as exc:
            raise FlightOrderProviderError("Missing or invalid fare") from exc
        if (not total.is_finite() or not Decimal("0.01") <= total < Decimal("1e12")
                or total != total.quantize(Decimal("0.01"))):
            raise FlightOrderProviderError("Invalid fare")
        return total

    @staticmethod
    def _extract_pnr(order_response: Mapping[str, Any]) -> str:
        associated_records = order_response.get("associatedRecords") or [{}]
        return associated_records[0].get("reference", "N/A")
