"""Compose the flight use cases once per process and share the same order store."""

import os
from functools import lru_cache

from backend.application.flights.confirm_flight_price import ConfirmFlightPrice
from backend.application.flights.get_seat_map_from_flight_offer import GetSeatMapFromFlightOffer
from backend.application.flights.get_travelled_destinations import GetTravelledDestinations
from backend.application.flights.search_flights import SearchFlights
from backend.application.flights.search_locations import SearchLocations
from backend.application.flights.service import FlightService, LiveFareProvider
from backend.external_services.cache import redis_cache


class ProviderCache:
    """Prevent cached demo offers from being reused after switching providers."""

    def __init__(self, name: str):
        self.prefix = f"skyjet:{name}:"

    def get(self, key: str):
        return redis_cache.get(self.prefix + key)

    def set(self, key: str, value) -> None:
        redis_cache.set(self.prefix + key, value)


def mock_provider(live_fares: LiveFareProvider | None = None) -> FlightService:
    from backend.external_services.mock_flight_service import MockFlightService
    from backend.infrastructure.flights.mock_provider import MockFlightProvider

    cache = ProviderCache("mock")
    simulator = MockFlightService(quote_lookup=live_fares.checkout_quote if live_fares else None)
    provider = MockFlightProvider(simulator)
    return FlightService(
        search=SearchFlights(provider=provider, cache=cache),
        locations=SearchLocations(provider=provider, cache=cache),
        destinations=GetTravelledDestinations(provider=provider, cache=cache),
        pricing=ConfirmFlightPrice(provider=provider),
        offer_seats=GetSeatMapFromFlightOffer(seat_map_provider=provider),
        booking_seats=provider,
        orders=provider,
        cancellations=provider,
        simulated=True,
        live_fares=live_fares,
    )


def amadeus_provider() -> FlightService:
    # Loading the SDK client and its credentials belongs only to this path.
    from backend.external_services.flight import AmadeusFlightService
    from backend.infrastructure.flights.amadeus_flight_order_cancellation_gateway import (
        AmadeusFlightOrderCancellationGateway,
    )
    from backend.infrastructure.flights.amadeus_flight_order_gateway import AmadeusFlightOrderGateway
    from backend.infrastructure.flights.amadeus_location_search_gateway import AmadeusLocationSearchGateway
    from backend.infrastructure.flights.amadeus_pricing_gateway import AmadeusPricingGateway
    from backend.infrastructure.flights.amadeus_search_gateway import AmadeusSearchGateway
    from backend.infrastructure.flights.amadeus_seat_map_gateway import AmadeusSeatMapGateway
    from backend.infrastructure.flights.amadeus_travel_analytics_gateway import AmadeusTravelAnalyticsGateway

    client = AmadeusFlightService()
    seats = AmadeusSeatMapGateway(client)
    cache = ProviderCache("amadeus")
    return FlightService(
        search=SearchFlights(provider=AmadeusSearchGateway(client), cache=cache),
        locations=SearchLocations(provider=AmadeusLocationSearchGateway(client), cache=cache),
        destinations=GetTravelledDestinations(provider=AmadeusTravelAnalyticsGateway(client), cache=cache),
        pricing=ConfirmFlightPrice(provider=AmadeusPricingGateway(client)),
        offer_seats=GetSeatMapFromFlightOffer(seat_map_provider=seats),
        booking_seats=seats,
        orders=AmadeusFlightOrderGateway(client),
        cancellations=AmadeusFlightOrderCancellationGateway(client),
        simulated=False,
    )


def configured_provider() -> str:
    # Keep the deployment default. Local Compose explicitly selects mock.
    name = os.getenv("FLIGHT_SERVICE_PROVIDER", "amadeus").strip().lower()
    if name not in {"mock", "amadeus"}:
        raise ValueError("FLIGHT_SERVICE_PROVIDER must be mock or amadeus")
    return name


@lru_cache(maxsize=1)
def get_flight_service() -> FlightService:
    if configured_provider() == "amadeus":
        return amadeus_provider()

    from backend.external_services.serp_fares import SerpApiProvider

    return mock_provider(SerpApiProvider())
