"""Domestic Google Flights results for a strictly simulated checkout."""
import json
import os
import re
from datetime import datetime
from http.client import HTTPSConnection, HTTPException
from urllib.parse import urlencode
from uuid import uuid4

from redis.exceptions import RedisError

from backend.external_services.cache import redis_cache
from backend.external_services.domestic_demo import IST
from backend.external_services.india import AIRPORTS

CABIN_CODES = {"ECONOMY": 1, "PREMIUM_ECONOMY": 2, "BUSINESS": 3, "FIRST": 4}
CACHE_SECONDS = 3600
UNAVAILABLE = "Live fares are temporarily unavailable."


# One atomic reservation across API processes. Refused attempts do not consume slots.
RESERVE_SEARCH = """
if tonumber(redis.call('GET', KEYS[1]) or '0') >= tonumber(ARGV[1]) then
    return 0
end
redis.call('INCR', KEYS[1])
redis.call('EXPIRE', KEYS[1], 172800)
return 1
"""


def fetch(params, key):
    conn = HTTPSConnection("serpapi.com", timeout=12)
    try:
        conn.request("GET", "/search.json?" + urlencode(dict(params, api_key=key)))
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError
        return json.loads(response.read())
    finally:
        conn.close()


def duration(start, end):
    minutes = int((end - start).total_seconds() // 60)
    if minutes <= 0:
        raise ValueError
    return f"PT{minutes // 60}H{minutes % 60}M"


def itinerary(legs, origin, destination, day, offset, earliest):
    segments = []
    previous = origin
    for index, leg in enumerate(legs):
        dep, arr = leg["departure_airport"], leg["arrival_airport"]
        start = datetime.fromisoformat(dep["time"])
        end = datetime.fromisoformat(arr["time"])
        if (dep["id"] != previous or arr["id"] not in AIRPORTS or start <= earliest
                or (not index and start.date().isoformat() != day)):
            raise ValueError
        if not index:
            first = start
        number = re.fullmatch(r"([A-Z0-9]{2})\s*([0-9]+[A-Z]?)", leg["flight_number"].strip())
        if not number:
            raise ValueError
        carrier, flight = number.groups()
        segments.append({
            "id": str(offset + index + 1), "carrierCode": carrier, "number": flight,
            "airline": leg["airline"], "aircraft": {"code": leg.get("airplane") or ""},
            "operating": {"carrierCode": carrier}, "duration": duration(start, end),
            "departure": {"iataCode": previous, "at": start.isoformat()},
            "arrival": {"iataCode": arr["id"], "at": end.isoformat()},
            "numberOfStops": 0,
        })
        previous, earliest = arr["id"], end
    if not segments or previous != destination:
        raise ValueError
    return {"segments": segments, "duration": duration(first, end)}


def offer_for(q, routes, total):
    # Only the group fare is supplied. Allocate it evenly for demo passenger forms.
    kinds = (["ADULT"] * q.adults + ["CHILD"] * (q.children or 0)
             + ["HELD_INFANT"] * (q.infants or 0))
    share, remainder = divmod(total, len(kinds))
    segments = [leg for route in routes for leg in route["segments"]]
    prices = []
    for i, kind in enumerate(kinds):
        amount = str(share + int(i < remainder))
        prices.append({
            "travelerId": str(i + 1), "travelerType": kind, "fareOption": "STANDARD",
            "price": {"currency": "INR", "total": amount, "base": amount},
            "fareDetailsBySegment": [
                {"segmentId": leg["id"], "cabin": q.travelClass or "ECONOMY",
                 "class": "Y", "fareBasis": "DEMO"} for leg in segments],
        })
    return {
        "id": "live_" + uuid4().hex, "type": "flight-offer", "source": "SERPAPI",
        "oneWay": not q.returnDate, "itineraries": routes,
        "validatingAirlineCodes": [segments[0]["carrierCode"]],
        "price": {"currency": "INR", "total": str(total), "base": str(total),
                  "grandTotal": str(total), "fees": []},
        "pricingOptions": {"fareType": ["PUBLISHED"], "includedCheckedBagsOnly": False},
        "travelerPricings": prices,
    }


def parse_results(payload, q, outbound, now):
    if payload.get("error") or payload.get("search_metadata", {}).get("status") != "Success":
        raise ValueError
    origin, destination = q.originLocationCode, q.destinationLocationCode
    earliest = now.replace(tzinfo=None)
    if outbound:
        origin, destination = destination, origin
        earliest = datetime.fromisoformat(outbound["segments"][-1]["arrival"]["at"])
    for item in payload.get("best_flights", []) + payload.get("other_flights", []):
        try:
            price = item["price"]
            if type(price) is not int or price <= 0 or (q.maxPrice and price > q.maxPrice):
                continue
            if q.nonStop and len(item["flights"]) != 1:
                continue
            route = itinerary(item["flights"], origin, destination,
                              q.returnDate if outbound else q.departureDate,
                              len(outbound["segments"]) if outbound else 0, earliest)
            token = item["departure_token"] if q.returnDate and not outbound else None
            if q.returnDate and not outbound and not token:
                continue
            yield offer_for(q, [outbound, route] if outbound else [route], price), token
        except (TypeError, KeyError, ValueError, AttributeError):
            continue


def load_quote(offer_id):
    if not re.fullmatch(r"live_[a-f0-9]{32}", offer_id):
        raise ValueError
    try:
        record = json.loads(redis_cache.r.get("skyjet:quote:" + offer_id) or "{}")
    except RedisError as exc:
        raise ValueError from exc
    if not record or record["offer"]["itineraries"][0]["segments"][0]["departure"]["at"] <= datetime.now(IST).replace(tzinfo=None).isoformat():
        raise ValueError
    return record


def checkout_quote(offer_id):
    record = load_quote(offer_id)
    if record["token"]:
        raise ValueError("Choose a return flight first")
    return record["offer"]


class SerpApiProvider:
    """Read-only Google Flights listings. Quotes can only be redeemed from Redis."""

    def search(self, query, *, outbound_id=None, cache_only=False):
        key = os.getenv("SERPAPI_API_KEY", "").strip()
        default = "true" if os.getenv("ENVIRONMENT") == "development" else "false"
        enabled = os.getenv("SKYJET_LIVE_SEARCH", default).lower() == "true"
        if not key or not enabled:
            return {"message": "Live search is disabled."}
        return _lookup(query, outbound_id, cache_only, key)

    def checkout_quote(self, offer_id: str) -> dict:
        return checkout_quote(offer_id)


def _lookup(q, outbound_id, cache_only, key):
    params = dict(engine="google_flights", departure_id=q.originLocationCode,
                  arrival_id=q.destinationLocationCode, outbound_date=q.departureDate,
                  gl="in", hl="en", currency="INR", type=1 if q.returnDate else 2,
                  adults=q.adults, children=q.children or 0, infants_on_lap=q.infants or 0,
                  travel_class=CABIN_CODES[q.travelClass or "ECONOMY"])
    if q.returnDate:
        params["return_date"] = q.returnDate
    if q.nonStop:
        params["stops"] = 1
    cache = "skyjet:search:v2:" + urlencode(params) + f":{q.maxPrice}:{outbound_id or ''}"
    now = datetime.now(IST)
    try:
        db = redis_cache.r
        outbound = None
        if outbound_id:
            record = load_quote(outbound_id)
            if not record["token"] or record["params"] != params:
                raise ValueError
            outbound = record["offer"]["itineraries"][0]
            params["departure_token"] = record["token"]
        saved = db.get(cache)
        if saved:
            result = json.loads(saved)
            result["cached"] = True
            result["offers"] = [f for f in result["offers"]
                                if f["itineraries"][0]["segments"][0]["departure"]["at"]
                                > now.replace(tzinfo=None).isoformat()]
            return result if result["offers"] else {"message": "No current live fares found."}
        if cache_only:
            return {"message": "Start a new search to check current fares."}
        if not db.set(cache + ":wait", "1", nx=True, ex=60):
            return {"message": "A recent live search is still pending or unavailable."}
        limit = int(os.getenv("SKYJET_DAILY_SEARCH_LIMIT", "5"))
        if limit <= 0:
            return {"message": "Live search is disabled."}
        # Count attempts before calling the provider, including timeouts. No retries.
        budget = "skyjet:serp:" + now.date().isoformat()
        reserved = db.eval(RESERVE_SEARCH, 1, budget, limit)
        if not reserved:
            return {"message": "Daily live search limit reached. Resets at midnight IST."}
        records = list(parse_results(fetch(params, key), q, outbound, now))
        if not records:
            db.setex(cache, CACHE_SECONDS, json.dumps({"offers": []}))
            return {"message": "No matching live fares found."}
        result = {"offers": [offer for offer, _ in records], "cached": False,
                  "checked": now.strftime("%d %b, %H:%M IST"),
                  "needsReturn": bool(q.returnDate and not outbound)}
        with db.pipeline() as pipe:
            for offer, token in records:
                # Keep provider tokens on the server, never in a response.
                record = {"offer": offer, "token": token, "params": params if token else None}
                pipe.setex("skyjet:quote:" + offer["id"], CACHE_SECONDS, json.dumps(record))
            pipe.setex(cache, CACHE_SECONDS, json.dumps(result))
            pipe.execute()
        return result
    except (RedisError, HTTPException, OSError, ValueError, TypeError, KeyError, AttributeError):
        return {"message": UNAVAILABLE}
