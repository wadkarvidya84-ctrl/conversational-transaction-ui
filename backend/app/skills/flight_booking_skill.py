from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

from google.adk.tools import ToolContext
from pydantic import ValidationError

from ..a2ui import (
    build_checkout_surface,
    build_error_surface,
    build_offer_list_surface,
    build_order_confirmation_surface,
    build_trip_details_surface,
    build_welcome_surface,
)
from ..a2ui_models import (
    CheckoutSummaryCardModel,
    ErrorCardModel,
    OfferListCardModel,
    OrderConfirmationCardModel,
    TripDetailsCardModel,
    WelcomeCardModel,
)
from ..agents.adk_workflow import FlightAdvisoryRuntime
from ..flight_queries import parse_trip_intent
from ..models import BookingHold, CheckoutQuote, FlightCart, FlightOffer, FlightSearchRequest, FlightUiState, TripIntent
from ..session_cache import FlightSessionCache
from ..settings import AppSettings
from ..tools.flight_domain_tools import FlightDomainTools


logger = logging.getLogger("flight_backend.skill")


def _debug(settings: AppSettings, message: str, **fields: Any) -> None:
    if not settings.debug_logging:
        return
    logger.info("%s %s", message, json.dumps(_summarize(fields), default=str, sort_keys=True))


def _summarize(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _summarize(item) for key, item in value.items()}
    if isinstance(value, list):
        if len(value) > 5:
            return [_summarize(item) for item in value[:5]] + [f"... {len(value) - 5} more"]
        return [_summarize(item) for item in value]
    if hasattr(value, "model_dump"):
        return _summarize(value.model_dump(mode="json"))
    if isinstance(value, str):
        return value if len(value) <= 500 else f"{value[:500]}... <truncated {len(value) - 500} chars>"
    return value


def compact_state_dump(state: FlightUiState) -> dict[str, Any]:
    """Keep AG-UI state small by excluding bulky domain objects.

    Full offers, quotes, and holds stay in Redis. The streamed state only needs
    IDs and routing fields so the LLM and browser do not become sources of truth
    for prices or booking data.
    """
    return state.model_dump(
        mode="json",
        exclude={
            "latest_results",
            "latest_quote",
            "cart",
            "latest_hold",
        },
        exclude_none=True,
        exclude_defaults=True,
    )


def tool_payload(assistant_text: str, state: FlightUiState, a2ui_messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the single payload shape consumed by both ADK and fallback routing."""
    return {
        "kind": "flight_ui_update",
        "assistant_text": assistant_text,
        "state": compact_state_dump(state),
        "a2ui_messages": a2ui_messages,
    }


RECOVERABLE_ERRORS = (ValidationError, ValueError, TypeError, KeyError)


class FlightBookingSkill:
    """Agent skill that orchestrates domain tools and A2UI view models."""

    def __init__(
        self,
        *,
        domain_tools: FlightDomainTools,
        advisory_runtime: FlightAdvisoryRuntime,
        session_cache: FlightSessionCache,
        settings: AppSettings,
    ) -> None:
        self._domain_tools = domain_tools
        self._advisory_runtime = advisory_runtime
        self._session_cache = session_cache
        self._settings = settings

    def show_welcome(self, tool_context: ToolContext) -> dict[str, Any]:
        state = self._state_from_context(tool_context)
        _debug(self._settings, "skill.show_welcome.start", state=compact_state_dump(state))
        state.conversation_stage = "welcome"
        state.latest_intent = None
        state.latest_request = None
        state.latest_result_ids = []
        state.latest_results = []
        state.latest_quote = None
        state.cart = None
        state.latest_hold = None
        state.selected_offer_id = None
        state.advisory = "Waiting for a route request."
        self._session_cache.clear_booking_data(self._session_id(tool_context))
        self._store_state(tool_context, state)

        card_model = WelcomeCardModel(surface_id=state.surface_id)
        result = tool_payload("Welcome Bob. I’m Eva.", state, build_welcome_surface(card_model))
        _debug(self._settings, "skill.show_welcome.end", state=compact_state_dump(state), assistant_text=result["assistant_text"])
        return result

    def capture_trip_intent(self, user_goal: str, tool_context: ToolContext) -> dict[str, Any]:
        state = self._state_from_context(tool_context)
        _debug(self._settings, "skill.capture_trip_intent.start", user_goal=user_goal, state=compact_state_dump(state))
        intent = parse_trip_intent(user_goal)
        if intent is None:
            self._store_state(tool_context, state)
            card_model = WelcomeCardModel(surface_id=state.surface_id)
            result = tool_payload(
                "I need both origin and destination.",
                state,
                build_welcome_surface(card_model),
            )
            _debug(self._settings, "skill.capture_trip_intent.no_intent", state=compact_state_dump(state))
            return result

        departure_date = self._default_departure_date(intent)
        _debug(self._settings, "skill.capture_trip_intent.parsed", intent=intent, departure_date=departure_date)
        state.conversation_stage = "collecting_details"
        state.last_user_goal = user_goal
        state.latest_intent = intent
        state.latest_request = None
        state.latest_result_ids = []
        state.latest_results = []
        state.latest_quote = None
        state.cart = None
        state.latest_hold = None
        state.selected_offer_id = None
        state.advisory = "Trip intent captured."
        self._store_state(tool_context, state)

        card_model = TripDetailsCardModel(
            surface_id=state.surface_id,
            intent=intent,
            passengers=1,
            departure_date=departure_date,
        )
        result = tool_payload(
            f"I found the route: {intent.origin_label} to {intent.destination_label}.",
            state,
            build_trip_details_surface(card_model),
        )
        _debug(self._settings, "skill.capture_trip_intent.end", state=compact_state_dump(state), assistant_text=result["assistant_text"])
        return result

    async def submit_trip_details(
        self,
        origin: str,
        destination: str,
        departure_date: str,
        tool_context: ToolContext,
        passengers: int = 1,
        origin_label: str = "",
        destination_label: str = "",
    ) -> dict[str, Any]:
        state = self._state_from_context(tool_context)
        _debug(
            self._settings,
            "skill.submit_trip_details.start",
            args={
                "origin": origin,
                "destination": destination,
                "departure_date": departure_date,
                "passengers": passengers,
                "origin_label": origin_label,
                "destination_label": destination_label,
            },
            state=compact_state_dump(state),
        )
        try:
            intent = state.latest_intent or TripIntent(
                origin=origin,
                destination=destination,
                origin_label=origin_label or origin,
                destination_label=destination_label or destination,
            )
            request = FlightSearchRequest(
                origin=origin.upper() or intent.origin,
                destination=destination.upper() or intent.destination,
                departure_date=self._coerce_date(departure_date, self._default_departure_date(intent)),
                passengers=self._coerce_passengers(passengers),
                cabin="economy",
            )
            _debug(self._settings, "skill.submit_trip_details.request_validated", request=request)

            await self._maybe_wait()
            tool_json = self._domain_tools.search_flights(request)
            _debug(self._settings, "skill.submit_trip_details.domain_response", response=tool_json)
            # Pydantic is the data-to-UI boundary. The A2UI builders only see
            # validated models, never arbitrary JSON from a tool or cache.
            validated_request = FlightSearchRequest.model_validate(tool_json.get("request"))
            offers = [FlightOffer.model_validate(item) for item in tool_json.get("offers", [])]
            _debug(
                self._settings,
                "skill.submit_trip_details.pydantic_validated",
                request=validated_request,
                offer_count=len(offers),
                offer_ids=[offer.offer_id for offer in offers],
            )
            session_id = self._session_id(tool_context)
            self._session_cache.set_search_results(session_id, offers)

            state.latest_intent = TripIntent(
                origin=validated_request.origin,
                destination=validated_request.destination,
                origin_label=origin_label or intent.origin_label,
                destination_label=destination_label or intent.destination_label,
            )
            state.latest_request = validated_request
            state.latest_result_ids = [offer.offer_id for offer in offers]
            state.latest_results = []
            state.latest_quote = None
            state.cart = None
            state.latest_hold = None
            state.selected_offer_id = None
            state.conversation_stage = "showing_options"
            state.advisory = self._advisory_runtime.recommend(offers).summary if offers else "No inventory matched this date."
            self._store_state(tool_context, state)

            card_model = OfferListCardModel(
                surface_id=state.surface_id,
                intent=state.latest_intent,
                request=validated_request,
                offers=offers,
                advisory=state.advisory,
            )
            assistant_text = "I could not find flights for that date." if not offers else f"I found {len(offers)} flight option(s)."
            result = tool_payload(assistant_text, state, build_offer_list_surface(card_model))
            _debug(self._settings, "skill.submit_trip_details.end", state=compact_state_dump(state), assistant_text=assistant_text)
            return result
        except RECOVERABLE_ERRORS as exc:
            return self._error_response(
                tool_context,
                state,
                "Flight search could not be validated",
                "The flight search response did not match the expected contract.",
                exc,
            )

    def choose_offer(self, offer_id: str, tool_context: ToolContext, passengers: int = 1) -> dict[str, Any]:
        state = self._state_from_context(tool_context)
        _debug(
            self._settings,
            "skill.choose_offer.start",
            args={"offer_id": offer_id, "passengers": passengers},
            state=compact_state_dump(state),
        )
        try:
            session_id = self._session_id(tool_context)
            cached_offers = self._session_cache.get_search_results(session_id)
            selected_offer = next((offer for offer in cached_offers if offer.offer_id == offer_id), None)
            _debug(
                self._settings,
                "skill.choose_offer.cache_lookup",
                session_id=session_id,
                offer_id=offer_id,
                cached_offer_count=len(cached_offers),
                hit=selected_offer is not None,
            )
            if selected_offer is None:
                raise ValueError("Selected offer is not present in the server-side session cache. Run the search again.")

            quote_json = self._domain_tools.quote_cached_offer(
                offer=selected_offer,
                passengers=self._coerce_passengers(passengers),
            )
            _debug(self._settings, "skill.choose_offer.cached_domain_response", response=quote_json)
            # The quote must validate before checkout UI is emitted. A malformed
            # quote becomes a controlled error surface, not a broken customer flow.
            quote = CheckoutQuote.model_validate(quote_json)
            _debug(self._settings, "skill.choose_offer.pydantic_validated", quote=quote)
            cart = FlightCart(
                selected_offer_id=quote.offer.offer_id,
                quote=quote,
                passengers=quote.passengers,
                total_price_usd=quote.total_price_usd,
            )
            self._session_cache.set_cart(session_id, cart)

            state.selected_offer_id = offer_id
            state.latest_quote = None
            state.cart = None
            state.conversation_stage = "checkout"
            self._store_state(tool_context, state)

            card_model = CheckoutSummaryCardModel(surface_id=state.surface_id, quote=quote)
            result = tool_payload(
                f"I selected {quote.offer.airline} {quote.offer.flight_number}. Checkout is ready.",
                state,
                build_checkout_surface(card_model),
            )
            _debug(self._settings, "skill.choose_offer.end", state=compact_state_dump(state), assistant_text=result["assistant_text"])
            return result
        except RECOVERABLE_ERRORS as exc:
            return self._error_response(
                tool_context,
                state,
                "Checkout quote could not be created",
                "The selected offer could not be quoted with the expected contract.",
                exc,
            )

    def checkout_offer(
        self,
        offer_id: str,
        tool_context: ToolContext,
        passengers: int = 1,
    ) -> dict[str, Any]:
        state = self._state_from_context(tool_context)
        session_id = self._session_id(tool_context)
        _debug(
            self._settings,
            "skill.checkout_offer.start",
            args={"offer_id": offer_id, "passengers": passengers},
            state=compact_state_dump(state),
            session_id=session_id,
        )
        try:
            cart = self._session_cache.get_cart(session_id)
            _debug(self._settings, "skill.checkout_offer.cached_cart", cart=cart)
            if cart is None:
                raise ValueError("Cart is not present in the server-side session cache. Select an offer again.")
            if cart.selected_offer_id != offer_id or cart.quote.offer.offer_id != offer_id:
                raise ValueError("Checkout offer does not match the server-side cart.")

            quote = cart.quote
            traveler_count = cart.passengers
            total = cart.total_price_usd
            hold_json = self._domain_tools.hold_booking(
                offer_id=offer_id,
                passengers=traveler_count,
                total_price_usd=total,
            )
            _debug(self._settings, "skill.checkout_offer.domain_response", response=hold_json)
            # Confirmation is also validated before rendering so the final UI is
            # tied to an explicit backend contract.
            hold = BookingHold.model_validate(hold_json)
            _debug(self._settings, "skill.checkout_offer.pydantic_validated", hold=hold)
            self._session_cache.set_hold(session_id, hold)
            self._session_cache.clear_cart(session_id)

            state.latest_hold = None
            state.latest_quote = None
            state.cart = None
            state.selected_offer_id = None
            state.conversation_stage = "confirmed"
            self._store_state(tool_context, state)

            card_model = OrderConfirmationCardModel(surface_id=state.surface_id, hold=hold)
            result = tool_payload(
                f"Done, your order is confirmed: {hold.confirmation_code}.",
                state,
                build_order_confirmation_surface(card_model),
            )
            _debug(self._settings, "skill.checkout_offer.end", state=compact_state_dump(state), assistant_text=result["assistant_text"])
            return result
        except RECOVERABLE_ERRORS as exc:
            return self._error_response(
                tool_context,
                state,
                "Booking could not be confirmed",
                "The booking hold response did not match the expected contract.",
                exc,
            )

    def continue_booking(self, tool_context: ToolContext) -> dict[str, Any]:
        """Re-emit the current workflow surface from compact state and server cache."""
        state = self._state_from_context(tool_context)
        session_id = self._session_id(tool_context)
        _debug(
            self._settings,
            "skill.continue_booking.start",
            state=compact_state_dump(state),
            session_id=session_id,
        )
        try:
            if state.conversation_stage == "collecting_details" and state.latest_intent is not None:
                departure_date = (
                    state.latest_request.departure_date
                    if state.latest_request is not None
                    else self._default_departure_date(state.latest_intent)
                )
                card_model = TripDetailsCardModel(
                    surface_id=state.surface_id,
                    intent=state.latest_intent,
                    passengers=state.latest_request.passengers if state.latest_request is not None else 1,
                    departure_date=departure_date,
                )
                result = tool_payload(
                    "Here’s where we left off. Complete the trip details card.",
                    state,
                    build_trip_details_surface(card_model),
                )
                _debug(self._settings, "skill.continue_booking.details", state=compact_state_dump(state))
                return result

            if (
                state.conversation_stage == "showing_options"
                and state.latest_intent is not None
                and state.latest_request is not None
            ):
                offers = self._session_cache.get_search_results(session_id)
                if not offers:
                    raise ValueError("Flight options are not present in the server-side session cache.")
                card_model = OfferListCardModel(
                    surface_id=state.surface_id,
                    intent=state.latest_intent,
                    request=state.latest_request,
                    offers=offers,
                    advisory=state.advisory,
                )
                result = tool_payload(
                    "Here are the flight options again.",
                    state,
                    build_offer_list_surface(card_model),
                )
                _debug(
                    self._settings,
                    "skill.continue_booking.offers",
                    state=compact_state_dump(state),
                    offer_count=len(offers),
                )
                return result

            if state.conversation_stage == "checkout":
                cart = self._session_cache.get_cart(session_id)
                if cart is None:
                    raise ValueError("Checkout cart is not present in the server-side session cache.")
                card_model = CheckoutSummaryCardModel(surface_id=state.surface_id, quote=cart.quote)
                result = tool_payload(
                    "Checkout is ready.",
                    state,
                    build_checkout_surface(card_model),
                )
                _debug(self._settings, "skill.continue_booking.checkout", state=compact_state_dump(state))
                return result

            if state.conversation_stage == "confirmed":
                hold = self._session_cache.get_hold(session_id)
                if hold is None:
                    raise ValueError("Booking confirmation is not present in the server-side session cache.")
                card_model = OrderConfirmationCardModel(surface_id=state.surface_id, hold=hold)
                result = tool_payload(
                    f"Your order is confirmed: {hold.confirmation_code}.",
                    state,
                    build_order_confirmation_surface(card_model),
                )
                _debug(self._settings, "skill.continue_booking.confirmed", state=compact_state_dump(state))
                return result

            return self.show_welcome(tool_context)
        except RECOVERABLE_ERRORS as exc:
            return self._error_response(
                tool_context,
                state,
                "Booking step could not be restored",
                "I could not restore the current booking card from the saved session.",
                exc,
            )

    def _error_response(
        self,
        tool_context: ToolContext,
        state: FlightUiState,
        title: str,
        message: str,
        error: Exception,
    ) -> dict[str, Any]:
        _debug(
            self._settings,
            "skill.error_surface",
            title=title,
            user_message=message,
            error_type=type(error).__name__,
            error=str(error),
            state=compact_state_dump(state),
        )
        state.advisory = message
        self._store_state(tool_context, state)
        model = ErrorCardModel(
            surface_id=state.surface_id,
            title=title,
            message=message,
        )
        return tool_payload(message, state, build_error_surface(model))

    def _state_from_context(self, tool_context: ToolContext) -> FlightUiState:
        state_data = tool_context.state.get("flight_ui_state", {})
        return FlightUiState.model_validate(state_data if isinstance(state_data, dict) else {})

    def _store_state(self, tool_context: ToolContext, state: FlightUiState) -> None:
        tool_context.state["flight_ui_state"] = compact_state_dump(state)
        self._session_cache.set_workflow_state(self._session_id(tool_context), state)

    def _session_id(self, tool_context: ToolContext) -> str:
        value = tool_context.state.get("cache_session_id") or getattr(tool_context, "user_id", None)
        return str(value or "flight-demo-thread")

    def _default_departure_date(self, intent: TripIntent) -> str:
        request = FlightSearchRequest(
            origin=intent.origin,
            destination=intent.destination,
            departure_date="1900-01-01",
            passengers=1,
            cabin="economy",
        )
        fixture_matches = [
            offer.departure_at.date().isoformat()
            for offer in self._domain_tools.service._inventory
            if offer.origin == request.origin and offer.destination == request.destination
        ]
        return fixture_matches[0] if fixture_matches else "2026-04-22"

    async def _maybe_wait(self) -> None:
        if self._settings.search_phase_delay_ms > 0:
            await asyncio.sleep(self._settings.search_phase_delay_ms / 1000)

    def _coerce_passengers(self, value: Any, fallback: int = 1) -> int:
        try:
            return max(1, min(int(value), 6))
        except (TypeError, ValueError):
            return fallback

    def _coerce_date(self, value: Any, fallback: str) -> str:
        if isinstance(value, str):
            trimmed = value.strip()
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", trimmed):
                return trimmed
        return fallback
