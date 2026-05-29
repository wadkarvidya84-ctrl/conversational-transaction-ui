from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


CabinClass = Literal["economy", "premium_economy", "business"]


class FlightOffer(BaseModel):
    offer_id: str
    airline: str
    flight_number: str
    operating_carrier: str = ""
    origin: str
    destination: str
    departure_at: datetime
    arrival_at: datetime
    duration_minutes: int
    stop_count: int = 0
    layover_airports: list[str] = Field(default_factory=list)
    cabin: CabinClass
    fare_brand: str = "Standard"
    fare_basis: str = ""
    booking_class: str = "N"
    aircraft: str = "Airbus A321"
    price_usd: float
    seats_left: int
    refundable: bool = False
    bags_included: int = 1
    carry_on_included: bool = True
    change_policy: str = "Changes allowed for a fee"
    cancellation_policy: str = "Ticket credit if cancelled before departure"
    loyalty_earn: str = ""
    emissions_kg: int = 0


class FlightSearchRequest(BaseModel):
    origin: str = Field(min_length=3, max_length=3)
    destination: str = Field(min_length=3, max_length=3)
    departure_date: str
    passengers: int = Field(default=1, ge=1, le=6)
    cabin: CabinClass = "economy"


class TripIntent(BaseModel):
    origin: str = Field(min_length=3, max_length=3)
    destination: str = Field(min_length=3, max_length=3)
    origin_label: str
    destination_label: str


class CheckoutQuote(BaseModel):
    offer: FlightOffer
    passengers: int = Field(default=1, ge=1, le=6)
    service_fee_usd: float = 24.0
    total_price_usd: float


class FlightCart(BaseModel):
    selected_offer_id: str
    quote: CheckoutQuote
    passengers: int = Field(default=1, ge=1, le=6)
    total_price_usd: float
    currency: str = "USD"


class BookingHold(BaseModel):
    offer: FlightOffer
    hold_id: str
    confirmation_code: str
    held_until: datetime
    passengers: int = 1
    total_price_usd: float = 0
    traveler_name: str
    traveler_email: str = ""
    traveler_phone: str = ""
    preferred_seat: str = ""
    flexibility_days: int = 0
    notify_price_drop: bool = True
    prefer_refundable: bool = False
    special_requests: str = ""
    status: Literal["held"] = "held"


class FlightUiState(BaseModel):
    conversation_stage: str = "welcome"
    last_user_goal: str = ""
    latest_intent: TripIntent | None = None
    latest_request: FlightSearchRequest | None = None
    latest_result_ids: list[str] = Field(default_factory=list)
    latest_results: list[FlightOffer] = Field(default_factory=list)
    latest_quote: CheckoutQuote | None = None
    cart: FlightCart | None = None
    latest_hold: BookingHold | None = None
    selected_offer_id: str | None = None
    advisory: str = ""
    surface_id: str = "flight-concierge"


class AdkAdvisory(BaseModel):
    summary: str
    recommended_offer_id: str | None = None
