"""The demo layout determines which seat numbers can be sold."""
import json
from pathlib import Path

LAYOUT = json.loads((Path(__file__).parent / "mock_data" / "seat_map.json").read_text(encoding="utf-8"))
SELLABLE = tuple(seat["number"] for deck in LAYOUT[0]["decks"] for seat in deck["seats"]
                 if seat["travelerPricing"][0]["seatAvailabilityStatus"] == "AVAILABLE")
