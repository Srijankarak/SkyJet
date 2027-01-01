"""
Mock flight service implementation for demo/development mode.

Returns realistic pre-built JSON fixtures instead of calling external flight APIs.
Activated by setting FLIGHT_SERVICE_PROVIDER=mock in the environment.
"""

import copy
import json
import uuid
from datetime import datetime
from backend.external_services.demo_cabin import LAYOUT, SELLABLE

from backend.external_services.domestic_demo import CARRIERS, IST, make_offer, reprice
from backend.external_services.india import locations


class MockFlightService:
    def __init__(self):
        self._seat_map = LAYOUT
        self._created_orders = {}
        self._available_seats = set(SELLABLE)

    def search_flights(self, request_body: dict):
        return _MockResponse(data=self.search_flights_get(request_body))

    def search_flights_get(self, request_body: dict) -> list[dict]:
        results = []
        for slot in range(len(CARRIERS)):
            try:
                offer = make_offer(request_body, slot)
            except ValueError:
                continue
            if request_body.get("maxPrice") is not None and int(offer["price"]["total"]) > request_body["maxPrice"]:
                continue
            results.append(offer)
        return results[:request_body.get("max", 5)]

    def confirm_price(self, request_body: dict):
        offer = reprice(request_body, self._available_seats)
        return _MockResponse(data={"type": "flight-offers-pricing", "flightOffers": [offer]})

    def create_flight_order(self, request_body: dict) -> dict:
        offer = reprice(request_body["flight_offer"], self._available_seats)
        travelers = copy.deepcopy(request_body["travelers"])
        if len(travelers) != len(offer["travelerPricings"]):
            raise ValueError("Passenger count does not match the selected fare")
        for traveler, pricing in zip(travelers, offer["travelerPricings"]):
            name = traveler.get("name")
            if not isinstance(name, dict) or not all(isinstance(name.get(k), str) and name[k].strip()
                                                     for k in ("firstName", "lastName")):
                raise ValueError("Missing passenger name")
            traveler["travelerType"] = pricing["travelerType"]
            traveler["seat"] = pricing["fareDetailsBySegment"][0].get("additionalServices", {}).get("chargeableSeatNumber")
        primary = travelers[0]
        contact = primary.get("contact")
        if not isinstance(contact, dict) or not contact.get("emailAddress"):
            raise ValueError("Missing contact email")
        order = {
            "id": "MOCK_" + uuid.uuid4().hex.upper(), "type": "flight-order",
            "associatedRecords": [{"reference": "MK" + uuid.uuid4().hex[:6].upper(),
                                    "creationDate": datetime.now(IST).date().isoformat()}],
            "flightOffers": [offer], "travelers": travelers,
            "contacts": [{**contact, "name": primary["name"]["firstName"] + " " + primary["name"]["lastName"]}],
        }
        self._created_orders[order["id"]] = order
        return order

    def view_seat_map_get(self, flightorderId: str) -> list:
        return self.view_seat_map_post(self.get_flight_order(flightorderId)["flightOffers"][0])

    def view_seat_map_post(self, flight_offer: dict) -> list:
        offer = reprice(flight_offer, self._available_seats)
        maps = []
        for segment in (leg for route in offer["itineraries"] for leg in route["segments"]):
            layout = copy.deepcopy(self._seat_map[0])
            for key in ("departure", "arrival", "carrierCode", "aircraft", "number"):
                layout[key] = segment[key]
            layout.update(flightOfferid=offer["id"], segmentid=segment["id"])
            maps.append(layout)
        return maps

    def get_flight_order(self, flight_orderId: str) -> dict:
        if flight_orderId not in self._created_orders:
            raise ValueError("Unknown mock booking")
        return copy.deepcopy(self._created_orders[flight_orderId])

    def cancel_flight_order(self, flight_orderId: str):
        self._created_orders.pop(flight_orderId, None)
        return _MockResponse(status_code=204, data=None)

    def airport_city_search(self, request_body: dict) -> list:
        return locations(request_body.get("keyword", ""))

    def get_flight_orders(self, flight_order_ids: list[str]) -> list:
        return [self.get_flight_order(i) for i in flight_order_ids if i in self._created_orders]

    def get_most_travelled_destinations(self, origin_city_code: str, period: str) -> list:
        return [{"destination": code, "analytics": {"flights": {"score": score}, "travelers": {"score": score}}}
                for code, score in [("BOM", 96), ("DEL", 93), ("BLR", 90), ("CCU", 87), ("GOI", 82)]
                if code != origin_city_code]

    def get_amadeus_access_token(self) -> str:
        return "mock-access-token-for-demo-purposes"


class _MockResponse:
    """
    Minimal mock of the Amadeus SDK Response object.

    The AmadeusFlightService methods return the raw SDK response in some cases
    (search_flights, confirm_price), which has a .data attribute. This class
    mimics that interface so the router code works without changes.
    """

    def __init__(self, data=None, status_code=200):
        self.data = data
        self.status_code = status_code
        self.body = json.dumps(data) if data else ""

    def __getitem__(self, key):
        if isinstance(self.data, dict):
            return self.data[key]
        raise KeyError(key)
