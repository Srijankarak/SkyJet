"""
Tests for the MockFlightService implementation.

Validates that mock responses match the expected shape for all flight operations,
ensuring frontend compatibility when running in mock mode.
"""

import pytest
from backend.external_services.mock_flight_service import MockFlightService


@pytest.fixture
def mock_service():
    return MockFlightService()


QUERY = {"originLocationCode": "DEL", "destinationLocationCode": "BOM", "departureDate": "2099-06-02"}


def order_request(service):
    return {"flight_offer": service.search_flights_get(QUERY)[0],
            "travelers": [{"id": "1", "name": {"firstName": "Test", "lastName": "User"},
                           "contact": {"emailAddress": "test@example.com"}}]}


class TestMockFlightSearch:
    def test_search_flights_returns_mock_response(self, mock_service):
        result = mock_service.search_flights(QUERY)
        assert hasattr(result, "data")
        assert isinstance(result.data, list)
        assert len(result.data) > 0

    def test_search_flights_get_returns_list(self, mock_service):
        result = mock_service.search_flights_get(QUERY)
        assert isinstance(result, list)
        assert len(result) > 0

    def test_flight_offer_has_required_fields(self, mock_service):
        result = mock_service.search_flights_get(QUERY)
        offer = result[0]
        assert "type" in offer
        assert "id" in offer
        assert "itineraries" in offer
        assert "price" in offer
        assert "travelerPricings" in offer
        assert "validatingAirlineCodes" in offer

    def test_flight_offer_itinerary_structure(self, mock_service):
        result = mock_service.search_flights_get(QUERY)
        offer = result[0]
        itinerary = offer["itineraries"][0]
        assert "duration" in itinerary
        assert "segments" in itinerary
        segment = itinerary["segments"][0]
        assert "departure" in segment
        assert "arrival" in segment
        assert "carrierCode" in segment
        assert "iataCode" in segment["departure"]
        assert "iataCode" in segment["arrival"]

    def test_flight_offer_price_structure(self, mock_service):
        result = mock_service.search_flights_get(QUERY)
        price = result[0]["price"]
        assert "currency" in price
        assert "total" in price
        assert "grandTotal" in price
        assert price["currency"] == "INR"

    def test_search_filters_by_origin_destination(self, mock_service):
        result = mock_service.search_flights_get(
            {**QUERY, "destinationLocationCode": "GOI"}
        )
        assert isinstance(result, list)
        assert len(result) > 0

    def test_invalid_routes_do_not_fall_back(self, mock_service):
        for code in ("XXX", "LHR", "DEL"):
            assert not mock_service.search_flights_get({**QUERY, "destinationLocationCode": code})

    def test_quote_matches_booking(self, mock_service):
        query = {**QUERY, "returnDate": "2099-06-06", "children": 1, "travelClass": "BUSINESS"}
        offer = mock_service.search_flights_get(query)[1]
        assert len(offer["itineraries"]) == 2
        assert offer["itineraries"][1]["segments"][0]["departure"]["iataCode"] == "BOM"
        assert len(offer["travelerPricings"]) == 2
        assert sum(int(p["price"]["total"]) for p in offer["travelerPricings"]) == int(offer["price"]["total"])
        assert mock_service.confirm_price(offer).data["flightOffers"] == [offer]
        offer["price"]["grandTotal"] = "0"
        with pytest.raises(ValueError):
            mock_service.confirm_price(offer)

    def test_state_and_alias(self, mock_service):
        for term in ("Bangalore", "Karnataka"):
            assert "BLR" in {a["iataCode"] for a in mock_service.airport_city_search({"keyword": term})}
        assert not mock_service.airport_city_search({"keyword": "London"})


class TestMockFlightPricing:
    def test_confirm_price_returns_mock_response(self, mock_service):
        result = mock_service.confirm_price(mock_service.search_flights_get(QUERY)[0])
        assert hasattr(result, "data")
        assert isinstance(result.data, dict)

    def test_pricing_has_flight_offers(self, mock_service):
        result = mock_service.confirm_price(mock_service.search_flights_get(QUERY)[0])
        assert "flightOffers" in result.data
        assert isinstance(result.data["flightOffers"], list)
        assert len(result.data["flightOffers"]) > 0


class TestMockFlightOrder:
    def test_create_flight_order(self, mock_service):
        result = mock_service.create_flight_order(order_request(mock_service))
        assert "id" in result
        assert result["id"].startswith("MOCK_")
        assert "associatedRecords" in result
        assert "flightOffers" in result
        assert "travelers" in result

    def test_order_has_pnr(self, mock_service):
        """PNR is critical for the admin panel (AmadeusOrderResponse.associatedRecords)."""
        result = mock_service.create_flight_order(order_request(mock_service))
        associated = result["associatedRecords"]
        assert len(associated) > 0
        assert "reference" in associated[0]
        assert associated[0]["reference"].startswith("MK")

    def test_order_has_flight_offers_with_price(self, mock_service):
        """Frontend extracts price from flightOffers[0].price.grandTotal."""
        result = mock_service.create_flight_order(order_request(mock_service))
        offers = result["flightOffers"]
        assert len(offers) > 0
        assert "price" in offers[0]
        assert "grandTotal" in offers[0]["price"]

    def test_created_order_retrievable(self, mock_service):
        order = mock_service.create_flight_order(order_request(mock_service))
        order_id = order["id"]
        retrieved = mock_service.get_flight_order(order_id)
        assert retrieved["id"] == order_id

    def test_get_unknown_order_rejected(self, mock_service):
        with pytest.raises(ValueError):
            mock_service.get_flight_order("NONEXISTENT_123")

    def test_get_multiple_orders(self, mock_service):
        ids = [mock_service.create_flight_order(order_request(mock_service))["id"] for _ in range(2)]
        assert len(mock_service.get_flight_orders(ids)) == 2


class TestMockCancellation:
    def test_cancel_flight_order(self, mock_service):
        result = mock_service.cancel_flight_order("ORDER_123")
        assert hasattr(result, "status_code")
        assert result.status_code == 204

    def test_cancel_removes_from_store(self, mock_service):
        order = mock_service.create_flight_order(order_request(mock_service))
        order_id = order["id"]
        mock_service.cancel_flight_order(order_id)
        with pytest.raises(ValueError):
            mock_service.get_flight_order(order_id)


class TestMockSeatMap:
    def test_seat_map_get(self, mock_service):
        result = mock_service.view_seat_map_get(mock_service.create_flight_order(order_request(mock_service))["id"])
        assert isinstance(result, list)
        assert len(result) > 0

    def test_seat_map_post(self, mock_service):
        result = mock_service.view_seat_map_post(mock_service.search_flights_get(QUERY)[0])
        assert isinstance(result, list)
        assert len(result) > 0

    def test_seat_map_has_deck_structure(self, mock_service):
        result = mock_service.view_seat_map_get(mock_service.create_flight_order(order_request(mock_service))["id"])
        seatmap = result[0]
        assert "decks" in seatmap
        deck = seatmap["decks"][0]
        assert "seats" in deck
        assert "deckConfiguration" in deck

    def test_seat_has_availability_and_pricing(self, mock_service):
        result = mock_service.view_seat_map_get(mock_service.create_flight_order(order_request(mock_service))["id"])
        seats = result[0]["decks"][0]["seats"]
        seat = seats[0]
        assert "number" in seat
        assert "travelerPricing" in seat
        pricing = seat["travelerPricing"][0]
        assert "seatAvailabilityStatus" in pricing
        assert "price" in pricing


class TestMockAirportSearch:
    def test_airport_search_returns_list(self, mock_service):
        result = mock_service.airport_city_search({"keyword": "Delhi"})
        assert isinstance(result, list)
        assert len(result) > 0

    def test_airport_search_filters_by_keyword(self, mock_service):
        result = mock_service.airport_city_search({"keyword": "DEL"})
        assert all(
            "DEL" in loc.get("iataCode", "")
            or "DEL" in loc.get("address", {}).get("cityCode", "")
            for loc in result
        )

    def test_airport_has_required_fields(self, mock_service):
        result = mock_service.airport_city_search({})
        loc = result[0]
        assert "name" in loc
        assert "iataCode" in loc
        assert "address" in loc
        assert "subType" in loc


class TestMockDestinations:
    def test_destinations_returns_list(self, mock_service):
        result = mock_service.get_most_travelled_destinations("DEL", "2026-01")
        assert isinstance(result, list)
        assert len(result) > 0

    def test_destination_has_analytics(self, mock_service):
        result = mock_service.get_most_travelled_destinations("DEL", "2026-01")
        dest = result[0]
        assert "destination" in dest
        assert "analytics" in dest
