"""Flight capabilities shared by the HTTP routes and booking use cases."""

from dataclasses import dataclass
from typing import Protocol

from backend.application.bookings.cancel_booking import BookingCancellationProvider
from backend.application.bookings.create_flight_order import FlightOrderProvider
from backend.application.bookings.get_seat_map import SeatMapProvider
from backend.application.flights.confirm_flight_price import ConfirmFlightPrice
from backend.application.flights.get_seat_map_from_flight_offer import GetSeatMapFromFlightOffer
from backend.application.flights.get_travelled_destinations import GetTravelledDestinations
from backend.application.flights.search_flights import SearchFlights
from backend.application.flights.search_locations import SearchLocations
from backend.schemas.flight_search import FlightSearchRequestGet


class LiveFareProvider(Protocol):
    """Read-only listings and server-side quotes for simulated checkout."""

    def search(self, query: FlightSearchRequestGet, *, outbound_id: str | None,
               cache_only: bool) -> dict: ...

    def checkout_quote(self, offer_id: str) -> dict: ...


@dataclass(frozen=True, slots=True)
class FlightService:
    search: SearchFlights
    locations: SearchLocations
    destinations: GetTravelledDestinations
    pricing: ConfirmFlightPrice
    offer_seats: GetSeatMapFromFlightOffer
    booking_seats: SeatMapProvider
    orders: FlightOrderProvider
    cancellations: BookingCancellationProvider
    simulated: bool
    live_fares: LiveFareProvider | None = None

    def search_domestic(self, query: FlightSearchRequestGet, *, outbound_id: str | None,
                        cache_only: bool) -> dict:
        """Only a simulated booking engine can accept read-only fare quotes."""
        if not self.simulated:
            raise DomesticSearchDisabled
        result = {"message": "Live search is disabled."}
        if self.live_fares is not None:
            result = self.live_fares.search(query, outbound_id=outbound_id, cache_only=cache_only)
            if "offers" in result:
                return {**result, "source": "live"}
        offers = self.search.execute(query.model_dump(exclude_none=True))
        return {"source": "demo", "message": result["message"], "offers": offers}


class DomesticSearchDisabled(Exception):
    pass
