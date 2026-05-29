from __future__ import annotations

from datetime import UTC, datetime, timedelta
from secrets import token_hex

from ..models import BookingHold, CheckoutQuote, FlightOffer, FlightSearchRequest
from ..repositories.flight_offer_repository import FlightOfferRepository


class FlightService:
    def __init__(self, inventory: list[FlightOffer] | None = None) -> None:
        self._repository = FlightOfferRepository()
        self._inventory = inventory or self._repository.list_offers()

    def search(self, request: FlightSearchRequest) -> list[FlightOffer]:
        matches = [
            offer
            for offer in self._inventory
            if offer.origin == request.origin.upper()
            and offer.destination == request.destination.upper()
            and offer.departure_at.date().isoformat() == request.departure_date
            and offer.cabin == request.cabin
        ]
        return sorted(matches, key=lambda offer: (offer.price_usd, offer.departure_at))

    def get_offer(self, offer_id: str) -> FlightOffer | None:
        for offer in self._inventory:
            if offer.offer_id == offer_id:
                return offer
        return None

    def build_quote(self, offer_id: str, passengers: int = 1) -> CheckoutQuote:
        offer = self.get_offer(offer_id)
        if offer is None:
            raise ValueError(f"Unknown offer_id: {offer_id}")

        travelers = max(1, min(int(passengers), 6))
        service_fee = 24.0 + max(0, travelers - 1) * 10.0
        return CheckoutQuote(
            offer=offer,
            passengers=travelers,
            service_fee_usd=service_fee,
            total_price_usd=round((offer.price_usd * travelers) + service_fee, 2),
        )

    def create_hold(
        self,
        offer_id: str,
        traveler_name: str,
        passengers: int = 1,
        total_price_usd: float = 0,
        traveler_email: str = "",
        traveler_phone: str = "",
        preferred_seat: str = "",
        flexibility_days: int = 0,
        notify_price_drop: bool = True,
        prefer_refundable: bool = False,
        special_requests: str = "",
    ) -> BookingHold:
        offer = self.get_offer(offer_id)
        if offer is None:
            raise ValueError(f"Unknown offer_id: {offer_id}")

        now = datetime.now(UTC)
        return BookingHold(
            offer=offer,
            hold_id=f"hold_{token_hex(4)}",
            confirmation_code=f"{offer.origin}{offer.destination}{token_hex(2)}".upper(),
            held_until=now + timedelta(minutes=15),
            passengers=max(1, min(int(passengers), 6)),
            total_price_usd=total_price_usd or offer.price_usd,
            traveler_name=traveler_name,
            traveler_email=traveler_email,
            traveler_phone=traveler_phone,
            preferred_seat=preferred_seat,
            flexibility_days=flexibility_days,
            notify_price_drop=notify_price_drop,
            prefer_refundable=prefer_refundable,
            special_requests=special_requests,
        )
