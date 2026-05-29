from __future__ import annotations

from collections.abc import Callable
from typing import Any

from google.adk.tools import ToolContext

from ..skills.flight_booking_skill import FlightBookingSkill


class FlightBookingActions:
    """ADK-callable action adapter for the flight-booking skill."""

    def __init__(self, *, booking_skill: FlightBookingSkill, debug: Callable[..., None]) -> None:
        self._booking_skill = booking_skill
        self._debug = debug

    def as_adk_tools(self) -> list[Callable[..., Any]]:
        return [
            self.show_welcome,
            self.capture_trip_intent,
            self.submit_trip_details,
            self.choose_offer,
            self.checkout_offer,
            self.continue_booking,
        ]

    def show_welcome(self, tool_context: ToolContext) -> dict[str, Any]:
        """Show the welcome card when no route intent is available.

        Use this for greetings, empty starts, resets, or unclear requests that do
        not include both an origin and a destination.
        """
        self._debug("tool.call", tool="show_welcome")
        result = self._booking_skill.show_welcome(tool_context)
        self._debug("tool.response", tool="show_welcome", response=result)
        return result

    def capture_trip_intent(self, user_goal: str, tool_context: ToolContext) -> dict[str, Any]:
        """Parse a natural-language route request and show the trip details card.

        Pass the user's route request as `user_goal`. This tool extracts origin and
        destination and creates the Pydantic-backed trip details view model.
        """
        self._debug("tool.call", tool="capture_trip_intent", args={"user_goal": user_goal})
        result = self._booking_skill.capture_trip_intent(user_goal=user_goal, tool_context=tool_context)
        self._debug("tool.response", tool="capture_trip_intent", response=result)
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
        """Search flight inventory and show validated offer cards.

        Use this after the details card submits origin, destination, passengers, and
        departure_date. Arguments should come from card/state data. The tool calls
        the domain search API, validates the returned JSON with Pydantic, and builds
        the offer-list A2UI response.
        """
        self._debug(
            "tool.call",
            tool="submit_trip_details",
            args={
                "origin": origin,
                "destination": destination,
                "departure_date": departure_date,
                "passengers": passengers,
                "origin_label": origin_label,
                "destination_label": destination_label,
            },
        )
        result = await self._booking_skill.submit_trip_details(
            origin=origin,
            destination=destination,
            departure_date=departure_date,
            passengers=passengers,
            origin_label=origin_label,
            destination_label=destination_label,
            tool_context=tool_context,
        )
        self._debug("tool.response", tool="submit_trip_details", response=result)
        return result

    def choose_offer(self, offer_id: str, tool_context: ToolContext, passengers: int = 1) -> dict[str, Any]:
        """Quote a selected flight offer and show checkout.

        Use the `offer_id` selected from the offer card. Do not construct quote JSON;
        this tool resolves the selected offer from the server-side session cache,
        validates the quote, and creates the checkout card.
        """
        self._debug("tool.call", tool="choose_offer", args={"offer_id": offer_id, "passengers": passengers})
        result = self._booking_skill.choose_offer(offer_id=offer_id, passengers=passengers, tool_context=tool_context)
        self._debug("tool.response", tool="choose_offer", response=result)
        return result

    def checkout_offer(
        self,
        offer_id: str,
        tool_context: ToolContext,
        passengers: int = 1,
    ) -> dict[str, Any]:
        """Create a booking hold for the selected offer and show confirmation.

        Use checkout/card state for `offer_id` and `passengers`. Pricing comes from
        the server-side cached quote, not from the frontend action payload. The tool
        creates the hold, validates the response with Pydantic, and builds the
        confirmation card.
        """
        self._debug(
            "tool.call",
            tool="checkout_offer",
            args={"offer_id": offer_id, "passengers": passengers},
        )
        result = self._booking_skill.checkout_offer(
            offer_id=offer_id,
            passengers=passengers,
            tool_context=tool_context,
        )
        self._debug("tool.response", tool="checkout_offer", response=result)
        return result

    def continue_booking(self, tool_context: ToolContext) -> dict[str, Any]:
        """Re-show the current booking card after a read-only side answer.

        Use this only for the backend-generated `continue_booking` A2UI action.
        It does not select offers, change prices, or advance checkout; it
        restores the current workflow surface from compact state plus the
        server-side session cache.
        """
        self._debug("tool.call", tool="continue_booking")
        result = self._booking_skill.continue_booking(tool_context=tool_context)
        self._debug("tool.response", tool="continue_booking", response=result)
        return result
