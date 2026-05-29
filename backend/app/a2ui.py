from __future__ import annotations

from .flight_queries import airport_display
from .a2ui_models import (
    CheckoutSummaryCardModel,
    ErrorCardModel,
    GenericAnswerSurfaceModel,
    OfferListCardModel,
    OrderConfirmationCardModel,
    TripDetailsCardModel,
    WelcomeCardModel,
)
from .models import FlightOffer, TripIntent


FLIGHT_CONCIERGE_CATALOG = "https://declarative-ui.dev/catalogs/flight-concierge-custom-v1.json"


def _variant_for_usage_hint(usage_hint: str) -> str:
    return {
        "h1": "h1",
        "h2": "h2",
        "h3": "h3",
        "h4": "h4",
        "h5": "h5",
        "caption": "caption",
    }.get(usage_hint, "body")


def _convert_legacy_value(value: object) -> object:
    if isinstance(value, list):
        return [_convert_legacy_value(item) for item in value]

    if not isinstance(value, dict):
        return value

    if "literalString" in value:
        return value["literalString"]
    if "literalNumber" in value:
        return value["literalNumber"]
    if "literalBoolean" in value:
        return value["literalBoolean"]
    if "literal" in value:
        return value["literal"]
    if "path" in value and len(value) == 1:
        return {"path": value["path"]}

    if "name" in value and "context" in value:
        context_items = value.get("context")
        context: dict[str, object] = {}
        if isinstance(context_items, list):
            for item in context_items:
                if isinstance(item, dict) and isinstance(item.get("key"), str):
                    context[item["key"]] = _convert_legacy_value(item.get("value"))
        return {
            "event": {
                "name": value["name"],
                "context": context,
            }
        }

    return {key: _convert_legacy_value(item) for key, item in value.items()}


def _format_duration(minutes: int) -> str:
    hours, remainder = divmod(minutes, 60)
    return f"{hours}h {remainder}m" if hours else f"{remainder}m"


def _format_stops(offer: FlightOffer) -> str:
    if offer.stop_count <= 0:
        return "Direct flight"
    via = ", ".join(offer.layover_airports)
    stop_label = "stop" if offer.stop_count == 1 else "stops"
    if via:
        return f"{offer.stop_count} {stop_label} via {via}"
    return f"{offer.stop_count} {stop_label}"


def _text_component(component_id: str, text: str, usage_hint: str = "body") -> dict:
    return {
        "id": component_id,
        "component": "Text",
        "variant": _variant_for_usage_hint(usage_hint),
        "text": text,
    }


def _column_component(
    component_id: str,
    children: list[str],
    *,
    alignment: str | None = None,
    distribution: str | None = None,
) -> dict:
    payload: dict = {"children": children}
    if alignment is not None:
        payload["align"] = alignment
    if distribution is not None:
        payload["justify"] = distribution
    return {
        "id": component_id,
        "component": "Column",
        **payload,
    }


def _row_component(
    component_id: str,
    children: list[str],
    *,
    alignment: str | None = None,
    distribution: str | None = None,
) -> dict:
    payload: dict = {"children": children}
    if alignment is not None:
        payload["align"] = alignment
    if distribution is not None:
        payload["justify"] = distribution
    return {
        "id": component_id,
        "component": "Row",
        **payload,
    }


def _list_component(component_id: str, children: list[str], *, direction: str = "vertical") -> dict:
    return {
        "id": component_id,
        "component": "List",
        "direction": direction,
        "align": "stretch",
        "children": children,
    }


def _card_component(component_id: str, child: str) -> dict:
    return {
        "id": component_id,
        "component": "Card",
        "child": child,
    }


def _custom_component(component_id: str, component_type: str, properties: dict) -> dict:
    # Custom components are still part of the deterministic backend contract:
    # the backend chooses the component type and prop shape, while the frontend
    # catalog owns the actual React rendering implementation.
    return {
        "id": component_id,
        "component": component_type,
        **{key: _convert_legacy_value(value) for key, value in properties.items()},
    }


def _date_input_component(
    component_id: str,
    path: str,
    *,
    enable_date: bool = True,
    enable_time: bool = False,
) -> dict:
    return {
        "id": component_id,
        "component": "DateTimeInput",
        "value": {"path": path},
        "enableDate": enable_date,
        "enableTime": enable_time,
    }


def _action_button_components(
    component_id: str,
    label_id: str,
    label: str,
    action_name: str,
    *,
    context: list[dict] | None = None,
) -> list[dict]:
    return [
        _text_component(label_id, label),
        {
            "id": component_id,
            "component": "Button",
            "variant": "primary",
            "child": label_id,
            "action": {
                "event": {
                    "name": action_name,
                    "context": {
                        item["key"]: _convert_legacy_value(item.get("value"))
                        for item in (context or [])
                        if isinstance(item, dict) and isinstance(item.get("key"), str)
                    },
                }
            },
        },
    ]


def _action_button_row_components(
    row_id: str,
    buttons: list[tuple[str, str, str, list[dict] | None]],
) -> list[dict]:
    components: list[dict] = []
    button_ids: list[str] = []
    for button_id, label, action_name, context in buttons:
        label_id = f"{button_id}_label"
        button_ids.append(button_id)
        components.extend(
            _action_button_components(
                button_id,
                label_id,
                label,
                action_name,
                context=context,
            )
        )
    components.append(_row_component(row_id, button_ids, distribution="spaceBetween", alignment="center"))
    return components


def _card_shell_components(card_id: str, body_id: str, child_ids: list[str]) -> list[dict]:
    return [
        _card_component(card_id, body_id),
        _column_component(body_id, child_ids, alignment="stretch"),
    ]


def _detail_line_components(section_key: str, _icon_name: str, text: str) -> list[dict]:
    row_id = f"{section_key}_row"
    text_id = f"{section_key}_text"
    return [
        _row_component(row_id, [text_id], alignment="center"),
        _text_component(text_id, text),
    ]


def _chat_surface_components(title: str, subtitle: str, child_ids: list[str]) -> list[dict]:
    shell_children = ["chat_shell_title", *child_ids]
    shell_components = _card_shell_components(
        "chat_shell_card",
        "chat_shell_body",
        shell_children,
    )
    shell_components.append(_text_component("chat_shell_title", title, "h2"))
    if subtitle:
        shell_children.insert(1, "chat_shell_subtitle")
        shell_components.append(_text_component("chat_shell_subtitle", subtitle))
    return shell_components


def _trip_route_components(intent: TripIntent) -> list[dict]:
    components = _card_shell_components(
        "trip_route_card",
        "trip_route_body",
        ["trip_route_title", "trip_route_line"],
    )
    components.extend([
        _text_component("trip_route_title", "Trip request", "h3"),
        _text_component(
            "trip_route_line",
            f"{intent.origin_label} ({intent.origin}) to {intent.destination_label} ({intent.destination})",
        ),
    ])
    return components


def _trip_details_form_components() -> list[dict]:
    components = _card_shell_components(
        "trip_form_card",
        "trip_form_body",
        [
            "trip_form_title",
            "trip_form_passenger_label",
            "trip_form_passenger_stepper",
            "trip_form_date_label",
            "trip_form_date_input",
            "trip_form_submit_button",
        ],
    )
    components.extend([
        _text_component("trip_form_title", "Finish the search details", "h3"),
        _text_component("trip_form_passenger_label", "Number of travelers", "caption"),
        _traveler_stepper_component(),
        _text_component("trip_form_date_label", "Departure date", "caption"),
        _date_input_component("trip_form_date_input", "/trip_details/departure_date"),
    ])
    components.extend(
        _action_button_components(
            "trip_form_submit_button",
            "trip_form_submit_label",
            "Show available flights",
            "submit_trip_details",
            context=[
                {"key": "origin", "value": {"path": "/trip_details/origin"}},
                {"key": "destination", "value": {"path": "/trip_details/destination"}},
                {"key": "origin_label", "value": {"path": "/trip_details/origin_label"}},
                {"key": "destination_label", "value": {"path": "/trip_details/destination_label"}},
                {"key": "passengers", "value": {"path": "/trip_details/passengers"}},
                {"key": "departure_date", "value": {"path": "/trip_details/departure_date"}},
            ],
        )
    )
    return components


def _welcome_prompt_card_component() -> dict:
    return _custom_component(
        "welcome_prompt_card",
        "WelcomePromptCard",
        {
            "title": {"literalString": "How can I help you today?"},
            "message": {
                "literalString": "Welcome Bob. I’m Eva."
            },
            "exampleOne": {"literalString": "I am looking for a flight to Paris from New York."},
            "exampleTwo": {"literalString": "Find me a trip from Boston to Los Angeles."},
        },
    )


def _traveler_stepper_component() -> dict:
    return _custom_component(
        "trip_form_passenger_stepper",
        "TravelerStepper",
        {
            "label": {"literalString": "Travelers"},
            "value": {"path": "/trip_details/passengers"},
            "min": {"literalNumber": 1},
            "max": {"literalNumber": 6},
            "helperText": {"literalString": ""},
        },
    )


def _flight_offer_card_component(offer: FlightOffer, passengers: int, index: int) -> dict:
    return _custom_component(
        f"offer_custom_card_{index}",
        "FlightOfferCard",
        {
            "airline": {"literalString": offer.airline},
            "flightNumber": {"literalString": offer.flight_number},
            "route": {
                "literalString": f"{airport_display(offer.origin)} to {airport_display(offer.destination)}"
            },
            "timing": {
                "literalString": f"{offer.departure_at.strftime('%b %d • %I:%M %p')} to {offer.arrival_at.strftime('%I:%M %p')}"
            },
            "duration": {"literalString": _format_duration(offer.duration_minutes)},
            "stops": {"literalString": _format_stops(offer)},
            "meta": {
                "literalString": f"{offer.seats_left} seat(s) left • {passengers} traveler(s) • {offer.bags_included} bag(s) included"
            },
            "fareBrand": {"literalString": offer.fare_brand},
            "fareBasis": {"literalString": f"Fare basis {offer.fare_basis} • booking class {offer.booking_class}"},
            "aircraft": {"literalString": f"{offer.aircraft} • operated by {offer.operating_carrier or offer.airline}"},
            "baggage": {
                "literalString": f"{'Carry-on included' if offer.carry_on_included else 'No carry-on'} • {offer.bags_included} checked bag(s)"
            },
            "policy": {"literalString": f"{offer.change_policy} • {offer.cancellation_policy}"},
            "emissions": {"literalString": f"Estimated CO2e {offer.emissions_kg} kg • {offer.loyalty_earn}"},
            "price": {"literalString": f"${offer.price_usd:.0f}"},
            "subtotal": {
                "literalString": f"${offer.price_usd * passengers:.0f} subtotal • {'refundable' if offer.refundable else 'non-refundable'}"
            },
            "cabin": {"literalString": offer.cabin.replace('_', ' ')},
            "buttonLabel": {"literalString": "Select flight"},
            "action": {
                "name": "choose_offer",
                "context": [
                    {"key": "offer_id", "value": {"literalString": offer.offer_id}},
                    {"key": "passengers", "value": {"literalNumber": passengers}},
                ],
            },
        },
    )


def _checkout_summary_components(quote: CheckoutQuote) -> list[dict]:
    components = _card_shell_components(
        "checkout_summary_card",
        "checkout_summary_body",
        [
            "checkout_summary_title",
            "checkout_route_row",
            "checkout_people_row",
            "checkout_fee_row",
            "checkout_total_row",
            "checkout_submit_button",
        ],
    )
    components.append(
        _text_component("checkout_summary_title", "Checkout summary", "h3"),
    )
    components.extend(
        _detail_line_components(
            "checkout_route",
            "shoppingCart",
            f"{quote.offer.airline} {quote.offer.flight_number} • {airport_display(quote.offer.origin)} to {airport_display(quote.offer.destination)}",
        )
    )
    components.extend(
        _detail_line_components(
            "checkout_people",
            "person",
            f"{quote.passengers} traveler(s) at ${quote.offer.price_usd:.0f} each • {_format_stops(quote.offer)}",
        )
    )
    components.extend(_detail_line_components("checkout_fee", "payment", f"Service fee ${quote.service_fee_usd:.0f}"))
    components.extend(_detail_line_components("checkout_total", "check", f"Total to checkout: ${quote.total_price_usd:.0f}"))
    components.extend(
        _action_button_components(
            "checkout_submit_button",
            "checkout_submit_label",
            "Checkout now",
            "checkout_offer",
            context=[
                {"key": "offer_id", "value": {"literalString": quote.offer.offer_id}},
                {"key": "passengers", "value": {"literalNumber": quote.passengers}},
            ],
        )
    )
    return components


def _order_confirmation_components(hold: BookingHold) -> list[dict]:
    components = _card_shell_components(
        "order_confirmation_card",
        "order_confirmation_body",
        [
            "order_confirmation_title",
            "order_confirmation_code_row",
            "order_confirmation_route_row",
            "order_confirmation_total_row",
            "order_confirmation_time_row",
        ],
    )
    components.append(_text_component("order_confirmation_title", "Order confirmed", "h3"))
    components.extend(_detail_line_components("order_confirmation_code", "check", f"Order code {hold.confirmation_code}"))
    components.extend(
        _detail_line_components(
            "order_confirmation_route",
            "locationOn",
            f"{airport_display(hold.offer.origin)} to {airport_display(hold.offer.destination)} on {hold.offer.departure_at.strftime('%b %d')}",
        )
    )
    components.extend(
        _detail_line_components(
            "order_confirmation_total",
            "payment",
            f"{hold.passengers} traveler(s) • total paid ${hold.total_price_usd:.0f}",
        )
    )
    components.extend(
        _detail_line_components(
            "order_confirmation_time",
            "event",
            f"Itinerary held until {hold.held_until.strftime('%I:%M %p UTC')}",
        )
    )
    return components


def _error_card_components(model: ErrorCardModel) -> list[dict]:
    components = _card_shell_components(
        "error_card",
        "error_card_body",
        ["error_title", "error_message", "error_recovery_hint"],
    )
    components.extend([
        _text_component("error_title", model.title, "h3"),
        _text_component("error_message", model.message),
        _text_component("error_recovery_hint", model.recovery_hint, "caption"),
    ])
    return components


def _generic_answer_components(model: GenericAnswerSurfaceModel) -> list[dict]:
    body_children = ["generic_answer_title"]
    components = _card_shell_components("generic_answer_card", "generic_answer_body", body_children)
    components.append(_text_component("generic_answer_title", model.plan.title, "h3"))

    for index, block in enumerate(model.plan.blocks, start=1):
        block_key = f"generic_answer_block_{index}"
        if block.kind == "heading":
            component_id = f"{block_key}_heading"
            body_children.append(component_id)
            components.append(_text_component(component_id, block.text, "h4"))
            continue

        if block.kind == "bullets":
            item_ids: list[str] = []
            for item_index, item in enumerate(block.items, start=1):
                item_id = f"{block_key}_item_{item_index}"
                item_ids.append(item_id)
                components.append(_text_component(item_id, f"- {item}"))
            if item_ids:
                list_id = f"{block_key}_list"
                body_children.append(list_id)
                components.append(_list_component(list_id, item_ids))
            continue

        component_id = f"{block_key}_paragraph"
        body_children.append(component_id)
        components.append(_text_component(component_id, block.text))

    if model.action_name and model.action_label:
        action_id = "generic_answer_action"
        body_children.append(action_id)
        components.extend(
            _action_button_components(
                action_id,
                "generic_answer_action_label",
                model.action_label,
                model.action_name,
                context=[
                    {"key": key, "value": value}
                    for key, value in model.action_context.items()
                ],
            )
        )

    return components


def _render_messages(surface_id: str, components: list[dict]) -> list[dict]:
    # Every surface update starts by declaring the catalog. If the frontend
    # catalog does not support one of the emitted component types, the renderer
    # can fail loudly instead of silently inventing UI.
    return [
        {
            "version": "v0.9",
            "createSurface": {
                "surfaceId": surface_id,
                "catalogId": FLIGHT_CONCIERGE_CATALOG,
            }
        },
        {
            "version": "v0.9",
            "updateComponents": {
                "surfaceId": surface_id,
                "components": components,
            },
        },
    ]


def build_welcome_surface(model: WelcomeCardModel) -> list[dict]:
    components = [
        _column_component("root", ["welcome_prompt_card"], alignment="stretch"),
        _welcome_prompt_card_component(),
    ]
    return _render_messages(model.surface_id, components)


def build_trip_details_surface(model: TripDetailsCardModel) -> list[dict]:
    components = [
        _column_component("root", ["chat_shell_card"], alignment="stretch"),
    ]
    components.extend(_chat_surface_components("Trip details", "", ["trip_route_card", "trip_form_card"]))
    components.extend(_trip_route_components(model.intent))
    components.extend(_trip_details_form_components())
    return [
        {
            "version": "v0.9",
            "createSurface": {
                "surfaceId": model.surface_id,
                "catalogId": FLIGHT_CONCIERGE_CATALOG,
            }
        },
        {
            "version": "v0.9",
            "updateDataModel": {
                "surfaceId": model.surface_id,
                "path": "/trip_details",
                "value": {
                    "origin": model.intent.origin,
                    "destination": model.intent.destination,
                    "origin_label": model.intent.origin_label,
                    "destination_label": model.intent.destination_label,
                    "passengers": model.passengers,
                    "departure_date": model.departure_date,
                },
            },
        },
        {
            "version": "v0.9",
            "updateComponents": {
                "surfaceId": model.surface_id,
                "components": components,
            },
        },
    ]


def build_offer_list_surface(model: OfferListCardModel) -> list[dict]:
    offer_card_ids: list[str] = []
    components = [
        _column_component("root", ["offer_list_header", "offer_list"], alignment="stretch"),
        _text_component(
            "offer_list_header",
            f"{model.intent.origin_label} to {model.intent.destination_label} on {model.request.departure_date} for {model.request.passengers} traveler(s).",
            "h3",
        ),
    ]

    for index, offer in enumerate(model.offers, start=1):
        card = _flight_offer_card_component(offer, model.request.passengers, index)
        offer_card_ids.append(card["id"])
        components.append(card)

    if not offer_card_ids:
        components.extend(
            _card_shell_components(
                "offer_empty_card",
                "offer_empty_body",
                ["offer_empty_title", "offer_empty_text"],
            )
        )
        components.append(_text_component("offer_empty_title", "No flights found", "h3"))
        components.append(_text_component("offer_empty_text", model.advisory))
        offer_card_ids.append("offer_empty_card")

    components.append(_list_component("offer_list", offer_card_ids))
    return _render_messages(model.surface_id, components)


def build_checkout_surface(model: CheckoutSummaryCardModel) -> list[dict]:
    components = [
        _column_component("root", ["chat_shell_card"], alignment="stretch"),
    ]
    components.extend(_chat_surface_components("Checkout summary", "", ["checkout_summary_card"]))
    components.extend(_checkout_summary_components(model.quote))
    return _render_messages(model.surface_id, components)


def build_order_confirmation_surface(model: OrderConfirmationCardModel) -> list[dict]:
    components = [
        _column_component("root", ["chat_shell_card"], alignment="stretch"),
    ]
    components.extend(_chat_surface_components("Order confirmed", "", ["order_confirmation_card"]))
    components.extend(_order_confirmation_components(model.hold))
    return _render_messages(model.surface_id, components)


def build_error_surface(model: ErrorCardModel) -> list[dict]:
    components = [
        _column_component("root", ["chat_shell_card"], alignment="stretch"),
    ]
    components.extend(_chat_surface_components(model.title, "", ["error_card"]))
    components.extend(_error_card_components(model))
    return _render_messages(model.surface_id, components)


def build_generic_answer_surface(model: GenericAnswerSurfaceModel) -> list[dict]:
    components = [
        _column_component("root", ["generic_answer_card"], alignment="stretch"),
    ]
    components.extend(_generic_answer_components(model))
    return _render_messages(model.surface_id, components)
