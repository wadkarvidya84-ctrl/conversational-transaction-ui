from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..models import FlightOffer


class FlightOfferRepository:
    """Loads mock flight inventory from an editable JSON fixture."""

    def __init__(self, fixture_path: Path | None = None) -> None:
        self._fixture_path = fixture_path or Path(__file__).resolve().parents[1] / "mock_data" / "flight_offers.json"

    def list_offers(self) -> list[FlightOffer]:
        raw_payload = json.loads(self._fixture_path.read_text(encoding="utf-8"))
        if not isinstance(raw_payload, list):
            raise ValueError(f"Flight fixture must contain a JSON array: {self._fixture_path}")
        return [self._validate_offer(item) for item in raw_payload]

    def _validate_offer(self, item: Any) -> FlightOffer:
        if not isinstance(item, dict):
            raise ValueError(f"Flight fixture item must be an object: {item!r}")
        return FlightOffer.model_validate(item)
