from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..models import BookingHold, CheckoutQuote, FlightOffer, FlightSearchRequest
from ..services.flight_service import FlightService


def _dump_model(model: BookingHold | CheckoutQuote) -> dict[str, Any]:
    return model.model_dump(mode="json")


@dataclass
class FlightDomainTools:
    """Domain tools return plain JSON-like data, not UI components."""

    service: FlightService

    def search_flights(self, request: FlightSearchRequest) -> dict[str, Any]:
        offers = self.service.search(request)
        return {
            "request": request.model_dump(mode="json"),
            "offers": [offer.model_dump(mode="json") for offer in offers],
        }

    def quote_cached_offer(self, offer: FlightOffer, passengers: int) -> dict[str, Any]:
        # Checkout quotes are built from a server-side cached offer. The browser
        # sends only the selected ID, so prices cannot be tampered with in the UI
        # action payload.
        travelers = max(1, min(int(passengers), 6))
        service_fee = 24.0 + max(0, travelers - 1) * 10.0
        quote = CheckoutQuote(
            offer=offer,
            passengers=travelers,
            service_fee_usd=service_fee,
            total_price_usd=round((offer.price_usd * travelers) + service_fee, 2),
        )
        return _dump_model(quote)

    def hold_booking(
        self,
        offer_id: str,
        passengers: int,
        total_price_usd: float,
        traveler_name: str = "Lead traveler",
    ) -> dict[str, Any]:
        hold = self.service.create_hold(
            offer_id=offer_id,
            traveler_name=traveler_name,
            passengers=passengers,
            total_price_usd=total_price_usd,
        )
        return _dump_model(hold)
