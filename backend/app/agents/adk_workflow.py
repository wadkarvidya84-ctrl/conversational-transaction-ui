from __future__ import annotations

from dataclasses import dataclass

from ..models import AdkAdvisory, FlightOffer
from ..services.flight_service import FlightService
from ..settings import AppSettings


@dataclass
class FlightAdvisoryRuntime:
    service: FlightService
    settings: AppSettings

    def recommend(self, offers: list[FlightOffer]) -> AdkAdvisory:
        if not offers:
            return AdkAdvisory(
                summary="No flights match the current filters. Try another date or cabin.",
                recommended_offer_id=None,
            )

        best = offers[0]
        return AdkAdvisory(
            summary=(
                f"{best.airline} {best.flight_number} is the best default recommendation "
                f"because it is the lowest priced {best.cabin.replace('_', ' ')} option."
            ),
            recommended_offer_id=best.offer_id,
        )
