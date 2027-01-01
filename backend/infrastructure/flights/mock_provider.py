"""Adapt the local simulator to the same use cases as the airline gateways."""

from backend.application.bookings.create_flight_order import InvalidFlightOrderRequest
from backend.application.bookings.get_seat_map import InvalidSeatMapRequest
from backend.application.flights.confirm_flight_price import InvalidFlightPricingRequest
from backend.application.flights.get_seat_map_from_flight_offer import InvalidSeatMapOfferRequest
from backend.external_services.mock_flight_service import MockFlightService


class MockFlightProvider:
    def __init__(self, simulator: MockFlightService):
        self.simulator = simulator

    def search(self, criteria: dict) -> list[dict]:
        return self.simulator.search_flights_get(criteria)

    def search_locations(self, criteria: dict) -> list[dict]:
        return self.simulator.airport_city_search(criteria)

    def get_travelled_destinations(self, *, origin_city_code: str, period: str) -> list[dict]:
        return self.simulator.get_most_travelled_destinations(origin_city_code, period)

    def confirm_price(self, flight_offer: dict) -> dict:
        try:
            return {"data": self.simulator.confirm_price(flight_offer).data}
        except ValueError as exc:
            raise InvalidFlightPricingRequest from exc

    def view_seat_map_for_offer(self, flight_offer: dict) -> list[dict]:
        try:
            return self.simulator.view_seat_map_post(flight_offer)
        except ValueError as exc:
            raise InvalidSeatMapOfferRequest(str(exc)) from exc

    def view_seat_map(self, *, flight_order_id: str) -> list[dict]:
        try:
            return self.simulator.view_seat_map_get(flight_order_id)
        except ValueError as exc:
            raise InvalidSeatMapRequest(str(exc)) from exc

    def create_order(self, order_request: dict) -> dict:
        try:
            return self.simulator.create_flight_order(order_request)
        except ValueError as exc:
            raise InvalidFlightOrderRequest(str(exc)) from exc

    def cancel_order(self, flight_order_id: str) -> None:
        self.simulator.cancel_flight_order(flight_order_id)
