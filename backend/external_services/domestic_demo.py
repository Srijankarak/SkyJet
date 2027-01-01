"""Deterministic sample flights. No inventory, fares or schedules are live."""
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from backend.external_services.india import AIRPORTS
from backend.external_services.demo_cabin import SELLABLE

IST = ZoneInfo("Asia/Kolkata")
CARRIERS = ("6E", "AI", "QP", "IX")
CABINS = {"ECONOMY": 100, "PREMIUM_ECONOMY": 135, "BUSINESS": 225, "FIRST": 340}


def make_offer(query: dict, slot: int) -> dict:
    origin, destination = query["originLocationCode"], query["destinationLocationCode"]
    day = date.fromisoformat(query["departureDate"])
    inbound = query.get("returnDate")
    if inbound and date.fromisoformat(inbound) < day:
        raise ValueError("Return date precedes departure")
    cabin = query.get("travelClass") or "ECONOMY"
    adults = query.get("adults", 1)
    children = query.get("children") or 0
    infants = query.get("infants") or 0
    if (origin not in AIRPORTS or destination not in AIRPORTS or origin == destination
            or cabin not in CABINS or not 0 <= slot < len(CARRIERS)
            or not 1 <= adults <= 9 or not 0 <= infants <= adults
            or not 0 <= children <= 8 or adults + children + infants > 9):
        raise ValueError("Invalid domestic search")
    seed = sum((i+1) * ord(c) for i, c in enumerate(origin + destination))
    minutes = 65 + 5 * (seed % 23)
    duration = f"PT{minutes // 60}H{minutes % 60}M"
    carrier = CARRIERS[slot]
    segments = []
    for index, (src, dst, travel_day) in enumerate(
        [(origin, destination, day)] +
        ([(destination, origin, date.fromisoformat(inbound))] if inbound else [])
    ):
        departure = datetime.combine(travel_day, time(6 + 3 * slot + 5 * index, 15))
        if departure <= datetime.now(IST).replace(tzinfo=None):
            raise ValueError("Departure is in the past")
        arrival = departure + timedelta(minutes=minutes)
        segments.append({
            "id": str(index+1), "carrierCode": carrier, "number": str(100 + seed % 700 + index),
            "aircraft": {"code": "320"}, "operating": {"carrierCode": carrier},
            "departure": {"iataCode": src, "at": departure.isoformat(), "terminal": "1"},
            "arrival": {"iataCode": dst, "at": arrival.isoformat(), "terminal": "1"},
            "numberOfStops": 0, "duration": duration, "blacklistedInEU": False,
        })

    base = (2400 + seed % 2100 + 375 * slot) * CABINS[cabin] // 100
    passengers = ["ADULT"] * adults + ["CHILD"] * children + ["HELD_INFANT"] * infants
    prices = []
    for i, kind in enumerate(passengers):
        amount = {"ADULT": base, "CHILD": base * 80 // 100, "HELD_INFANT": 750}[kind]
        amount *= len(segments)
        fee = (80 if kind == "HELD_INFANT" else 450) * len(segments)
        prices.append({
            "travelerId": str(i+1), "travelerType": kind, "fareOption": "STANDARD",
            "price": {"currency": "INR", "base": str(amount), "total": str(amount + fee)},
            "fareDetailsBySegment": [{
                "segmentId": s["id"], "cabin": cabin, "class": "Y",
                "fareBasis": "DEMO", "includedCheckedBags": {"weight": 15, "weightUnit": "KG"},
            } for s in segments],
        })
    subtotal = sum(int(p["price"]["base"]) for p in prices)
    total = sum(int(p["price"]["total"]) for p in prices)
    return {
        "id": f"{origin}_{destination}_{day}_{inbound or 'single'}_{slot}_{adults}{children}{infants}_{cabin}",
        "type": "flight-offer", "source": "GDS", "instantTicketingRequired": False,
        "nonHomogeneous": False, "oneWay": not inbound, "isUpsellOffer": False,
        "lastTicketingDate": day.isoformat(), "lastTicketingDateTime": segments[0]["departure"]["at"],
        "numberOfBookableSeats": len(SELLABLE), "validatingAirlineCodes": [carrier],
        "itineraries": [{"duration": duration, "segments": [s]} for s in segments],
        "price": {"currency": "INR", "base": str(subtotal), "grandTotal": str(total),
                  "total": str(total), "fees": [{"type": "Airport charges", "amount": str(total-subtotal)}]},
        "pricingOptions": {"fareType": ["PUBLISHED"], "includedCheckedBagsOnly": True},
        "travelerPricings": prices,
    }


def reprice(
    offer: dict, available_seats: set[str], quote_lookup: Callable[[str], dict] | None = None
) -> dict:
    """Recompute the quote locally and carry over only valid seat choices."""
    try:
        routes = offer["itineraries"]
        prices = offer["travelerPricings"]
        if offer["id"].startswith("live_"):
            if quote_lookup is None:
                raise ValueError("Live quotes are disabled")
            rebuilt = quote_lookup(offer["id"])
        else:
            first = routes[0]["segments"][0]
            kinds = [p["travelerType"] for p in prices]
            query = {
                "originLocationCode": first["departure"]["iataCode"],
                "destinationLocationCode": first["arrival"]["iataCode"],
                "departureDate": first["departure"]["at"][:10],
                "returnDate": routes[1]["segments"][0]["departure"]["at"][:10] if len(routes) == 2 else None,
                "adults": kinds.count("ADULT"), "children": kinds.count("CHILD"),
                "infants": kinds.count("HELD_INFANT"),
                "travelClass": prices[0]["fareDetailsBySegment"][0]["cabin"],
            }
            rebuilt = make_offer(query, CARRIERS.index(first["carrierCode"]))
        if (offer["id"] != rebuilt["id"] or routes != rebuilt["itineraries"]
                or offer["price"] != rebuilt["price"]):
            raise ValueError("Flight has changed")
        taken = set()
        for source, target in zip(prices, rebuilt["travelerPricings"], strict=True):
            for original, fare in zip(source["fareDetailsBySegment"], target["fareDetailsBySegment"], strict=True):
                seat = original.get("additionalServices", {}).get("chargeableSeatNumber")
                if seat:
                    key = (fare["segmentId"], seat)
                    if seat not in available_seats or key in taken or target["travelerType"] == "HELD_INFANT":
                        raise ValueError("Invalid seat selection")
                    taken.add(key)
                    fare["additionalServices"] = {"chargeableSeatNumber": seat}
        return rebuilt
    except (KeyError, TypeError, IndexError, AttributeError, ValueError) as exc:
        raise ValueError("Invalid or expired demo flight. Search again.") from exc
