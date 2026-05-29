from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from .models import BookingHold, CheckoutQuote, FlightOffer, FlightSearchRequest, TripIntent


class WelcomeCardModel(BaseModel):
    surface_id: str


class TripDetailsCardModel(BaseModel):
    surface_id: str
    intent: TripIntent
    passengers: int = Field(default=1, ge=1, le=6)
    departure_date: str


class OfferListCardModel(BaseModel):
    surface_id: str
    intent: TripIntent
    request: FlightSearchRequest
    offers: list[FlightOffer]
    advisory: str = ""


class CheckoutSummaryCardModel(BaseModel):
    surface_id: str
    quote: CheckoutQuote


class OrderConfirmationCardModel(BaseModel):
    surface_id: str
    hold: BookingHold


class ErrorCardModel(BaseModel):
    surface_id: str
    title: str = "We could not complete that step"
    message: str
    recovery_hint: str = "Please retry or adjust the previous selection."


class FollowUpQuestion(BaseModel):
    label: str = Field(max_length=80)
    prompt: str = Field(max_length=120)


class GenericUiBlock(BaseModel):
    kind: Literal["heading", "paragraph", "bullets"]
    text: str = Field(default="", max_length=800)
    items: list[str] = Field(default_factory=list, max_length=8)


class GenericUiPlan(BaseModel):
    title: str = Field(default="Eva", max_length=120)
    blocks: list[GenericUiBlock] = Field(default_factory=list, max_length=10)


class GenericAnswerSurfaceModel(BaseModel):
    surface_id: str
    plan: GenericUiPlan
    action_label: str | None = Field(default=None, max_length=80)
    action_name: str | None = Field(default=None, max_length=80)
    action_context: dict[str, Any] = Field(default_factory=dict)
