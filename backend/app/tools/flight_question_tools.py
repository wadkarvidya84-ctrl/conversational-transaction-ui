from __future__ import annotations

from collections.abc import Callable
from typing import Any

from google.adk.tools import ToolContext

from ..flight_queries import airport_display
from ..models import FlightOffer, FlightUiState
from ..session_cache import FlightSessionCache
from ..skills.flight_booking_skill import compact_state_dump


class FlightQuestionTools:
    """Read-only ADK tools for the general question agent."""

    def __init__(self, *, session_cache: FlightSessionCache, debug: Callable[..., None]) -> None:
        self._session_cache = session_cache
        self._debug = debug

    def as_adk_tools(self) -> list[Callable[..., Any]]:
        return [
            self.get_current_booking_context,
            self.get_offer_policy,
        ]

    def _session_id(self, tool_context: ToolContext) -> str:
        value = tool_context.state.get("cache_session_id")
        return str(value) if value else "flight-demo-thread"

    def _state(self, tool_context: ToolContext) -> FlightUiState:
        value = tool_context.state.get("flight_ui_state")
        return FlightUiState.model_validate(value if isinstance(value, dict) else {})

    def _offer_summary(self, offer: FlightOffer) -> dict[str, Any]:
        return {
            "offer_id": offer.offer_id,
            "airline": offer.airline,
            "flight_number": offer.flight_number,
            "route": f"{airport_display(offer.origin)} to {airport_display(offer.destination)}",
            "departure_at": offer.departure_at.isoformat(),
            "arrival_at": offer.arrival_at.isoformat(),
            "price_usd": offer.price_usd,
            "fare_brand": offer.fare_brand,
            "refundable": offer.refundable,
            "bags_included": offer.bags_included,
            "carry_on_included": offer.carry_on_included,
            "change_policy": offer.change_policy,
            "cancellation_policy": offer.cancellation_policy,
            "seats_left": offer.seats_left,
        }

    def get_current_booking_context(self, tool_context: ToolContext) -> dict[str, Any]:
        """Return read-only booking context for answering side questions.

        Use this for questions about current offers, selected cart item, policies,
        baggage, pricing context, service fees, checkout status, or where the
        user is in the workflow. This tool must not mutate state.
        """
        session_id = self._session_id(tool_context)
        state = self._state(tool_context)
        offers = self._session_cache.get_search_results(session_id)
        cart = self._session_cache.get_cart(session_id)
        hold = self._session_cache.get_hold(session_id)

        response: dict[str, Any] = {
            "kind": "booking_context",
            "state": compact_state_dump(state),
            "latest_offers": [self._offer_summary(offer) for offer in offers[:6]],
            "cart": None,
            "hold": None,
        }

        if cart is not None:
            fare_subtotal_usd = round(cart.quote.offer.price_usd * cart.passengers, 2)
            response["cart"] = {
                "selected_offer_id": cart.selected_offer_id,
                "passengers": cart.passengers,
                "fare_subtotal_usd": fare_subtotal_usd,
                "service_fee_usd": cart.quote.service_fee_usd,
                "total_price_usd": cart.total_price_usd,
                "currency": cart.currency,
                "offer": self._offer_summary(cart.quote.offer),
            }

        if hold is not None:
            response["hold"] = {
                "hold_id": hold.hold_id,
                "confirmation_code": hold.confirmation_code,
                "status": hold.status,
                "passengers": hold.passengers,
                "total_price_usd": hold.total_price_usd,
                "held_until": hold.held_until.isoformat(),
            }

        self._debug(
            "tool.call.read_only",
            tool="get_current_booking_context",
            session_id=session_id,
            stage=state.conversation_stage,
            offer_count=len(offers),
            has_cart=cart is not None,
            has_hold=hold is not None,
        )
        return response

    def get_offer_policy(self, offer_id: str, tool_context: ToolContext) -> dict[str, Any]:
        """Return policy details for a visible or selected offer.

        Use this when the user asks about baggage, changes, cancellations,
        refunds, fare rules, or policy details for a specific offer.
        """
        session_id = self._session_id(tool_context)
        normalized_offer_id = offer_id.strip().upper()
        offers = self._session_cache.get_search_results(session_id)
        cart = self._session_cache.get_cart(session_id)

        candidates = list(offers)
        if cart is not None:
            candidates.append(cart.quote.offer)

        for offer in candidates:
            if offer.offer_id.upper() == normalized_offer_id:
                response = {
                    "kind": "offer_policy",
                    "offer_id": offer.offer_id,
                    "airline": offer.airline,
                    "flight_number": offer.flight_number,
                    "fare_brand": offer.fare_brand,
                    "refundable": offer.refundable,
                    "bags_included": offer.bags_included,
                    "carry_on_included": offer.carry_on_included,
                    "change_policy": offer.change_policy,
                    "cancellation_policy": offer.cancellation_policy,
                    "price_usd": offer.price_usd,
                }
                self._debug("tool.call.read_only", tool="get_offer_policy", session_id=session_id, found=True, offer_id=offer.offer_id)
                return response

        self._debug("tool.call.read_only", tool="get_offer_policy", session_id=session_id, found=False, offer_id=normalized_offer_id)
        return {
            "kind": "offer_policy",
            "offer_id": normalized_offer_id,
            "found": False,
            "message": "That offer is not available in the current session context.",
        }
