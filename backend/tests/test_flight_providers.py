"""Provider boundaries, with no flight network requests or real credentials."""

from copy import deepcopy
from unittest.mock import Mock

import pytest

from backend.application.bookings.get_seat_map import InvalidSeatMapRequest
from backend.application.flights.confirm_flight_price import InvalidFlightPricingRequest
from backend.application.flights.service import DomesticSearchDisabled
from backend.external_services import flight, serp_fares
from backend.external_services.domestic_demo import make_offer
from backend.infrastructure.flights.providers import get_flight_service, mock_provider
from backend.schemas.flight_search import FlightSearchRequestGet


QUERY = FlightSearchRequestGet(
    originLocationCode="DEL", destinationLocationCode="BOM", departureDate="2099-06-01"
)
CRITERIA = QUERY.model_dump(exclude_none=True)


@pytest.fixture(autouse=True)
def isolated_providers(monkeypatch):
    get_flight_service.cache_clear()
    monkeypatch.setenv("FLIGHT_SERVICE_PROVIDER", "mock")
    monkeypatch.delenv("AMADEUS_API_KEY", raising=False)
    monkeypatch.delenv("AMADEUS_API_SECRET", raising=False)
    monkeypatch.setattr(serp_fares, "fetch", Mock(side_effect=AssertionError("unexpected lookup")))
    records = {}
    monkeypatch.setattr("backend.infrastructure.flights.providers.redis_cache.get", records.get)
    monkeypatch.setattr("backend.infrastructure.flights.providers.redis_cache.set", records.__setitem__)
    yield
    get_flight_service.cache_clear()


def test_mock_provider_shares_orders_across_use_cases(monkeypatch):
    monkeypatch.setenv("SKYJET_LIVE_SEARCH", "false")
    monkeypatch.setenv("SERPAPI_API_KEY", "unused")
    service = get_flight_service()
    assert get_flight_service() is service
    result = service.search_domestic(QUERY, outbound_id=None, cache_only=False)
    assert result["source"] == "demo"
    offer = result["offers"][0]
    priced = service.pricing.execute(offer)["data"]["flightOffers"][0]
    order = service.orders.create_order({
        "flight_offer": priced,
        "travelers": [{"name": {"firstName": "Test", "lastName": "User"},
                       "contact": {"emailAddress": "demo@example.com"}}],
    })
    reference = order["id"]
    assert reference.startswith("MOCK_")
    assert service.booking_seats.view_seat_map(flight_order_id=reference) == service.offer_seats.execute(priced)
    service.cancellations.cancel_order(reference)
    with pytest.raises(InvalidSeatMapRequest):
        service.booking_seats.view_seat_map(flight_order_id=reference)


def test_read_only_fare_provider_supplies_quotes_without_order_access():
    quote = {**make_offer(CRITERIA, 0), "id": "live_" + "a" * 32}
    fares = Mock(spec_set=["search", "checkout_quote"])
    fares.search.return_value = {"offers": [quote], "cached": True}
    fares.checkout_quote.side_effect = lambda _: deepcopy(quote)
    service = mock_provider(fares)
    result = service.search_domestic(QUERY, outbound_id="prior", cache_only=True)
    fares.search.assert_called_once_with(QUERY, outbound_id="prior", cache_only=True)
    assert result["source"] == "live" and result["cached"]
    offer = result["offers"][0]
    order = service.orders.create_order({
        "flight_offer": offer,
        "travelers": [{"name": {"firstName": "Test", "lastName": "User"},
                       "contact": {"emailAddress": "demo@example.com"}}],
    })
    assert order["id"].startswith("MOCK_")
    fares.checkout_quote.assert_called_once_with(quote["id"])
    with pytest.raises(InvalidFlightPricingRequest):
        service.pricing.execute({**offer, "price": {"total": "1"}})
    with pytest.raises(InvalidFlightPricingRequest):
        mock_provider().pricing.execute(offer)


def test_amadeus_uses_its_own_cache_and_never_calls_demo_search(monkeypatch):
    sample = get_flight_service().search.execute(CRITERIA)
    assert sample
    get_flight_service.cache_clear()
    monkeypatch.setenv("FLIGHT_SERVICE_PROVIDER", "amadeus")
    monkeypatch.setenv("AMADEUS_API_KEY", "stub")
    monkeypatch.setenv("AMADEUS_API_SECRET", "stub")
    sdk = Mock()
    monkeypatch.setattr(flight, "Client", Mock(return_value=sdk))
    search = sdk.shopping.flight_offers_search.get
    search.return_value.data = [{"id": "sdk-offer"}]
    service = get_flight_service()
    assert not service.simulated and service.live_fares is None
    for _ in range(2):
        assert service.search.execute(CRITERIA) == [{"id": "sdk-offer"}]
    search.assert_called_once_with(**CRITERIA)
    with pytest.raises(DomesticSearchDisabled):
        service.search_domestic(QUERY, outbound_id=None, cache_only=False)


def test_unknown_provider_fails_before_initializing_a_client(monkeypatch):
    monkeypatch.setenv("FLIGHT_SERVICE_PROVIDER", "typo")
    with pytest.raises(ValueError, match="FLIGHT_SERVICE_PROVIDER"):
        get_flight_service()


def test_amadeus_requires_its_own_credentials(monkeypatch):
    monkeypatch.setenv("FLIGHT_SERVICE_PROVIDER", "amadeus")
    with pytest.raises(ValueError, match="Amadeus API credentials"):
        get_flight_service()
