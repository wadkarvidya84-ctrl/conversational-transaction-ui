---
name: flight-booking-workflow
description: Manage the multi-turn flight-booking playbook across search, offers, and checkout.
---

# Flight Booking Workflow Playbook

Use this playbook to decide which flight-booking skill should handle the current user turn.

This workflow is multi-turn and user-driven. Do not force every step to run in one agent invocation. Each user turn should advance only the next valid transaction step and then wait for the user or A2UI action.

## Stage Model

The compact state uses `conversation_stage` to track progress:

```text
welcome
collecting_details
showing_options
checkout
confirmed
```

## Cart Model

When the user selects an offer, do not treat the browser payload as checkout authority. The selected offer is resolved from server-side search results and added to the server-side cart.

```text
Choose offer
  -> resolve offer_id against Redis latest_results
  -> create validated quote
  -> store FlightCart in Redis
  -> show checkout surface

Checkout offer
  -> load FlightCart from Redis
  -> use cart quote, passenger count, and total
  -> create booking hold
  -> clear cart after confirmation
```

The cart is the source of truth for checkout. The browser can say which offer the user selected, but it cannot carry price, fare rules, or totals into checkout.

## Flow

1. Start in `welcome`.
2. If the user gives a route, use the flight search skill and call `capture_trip_intent`.
3. When the trip-details A2UI form submits date and travelers, use the flight search skill and call `submit_trip_details`.
4. When offers are visible and the user selects one, use the flight offers skill and call `choose_offer`.
5. When checkout is visible and the user confirms, use the flight checkout skill and call `checkout_offer`.
6. After confirmation, answer short follow-up questions from the confirmed state unless the user starts a new search.

## Routing Rules

- `hello`, empty starts, or reset requests before a transaction is active: call `show_welcome`.
- Do not call `show_welcome` for general side questions during `collecting_details`, `showing_options`, or `checkout`.
- Route request with origin and destination: call `capture_trip_intent`.
- A2UI action text beginning with `Submit trip details`: call `submit_trip_details`.
- A2UI action text beginning with `Choose offer`: call `choose_offer`.
- A2UI action text beginning with `Checkout offer`: call `checkout_offer`.
- General travel questions that do not advance the transaction: answer normally in concise natural language.
- If a general travel question arrives during `collecting_details`, `showing_options`, or `checkout`, answer without calling a transaction action. The backend will preserve the active A2UI surface.

## Guardrails

- Never skip from route capture directly to checkout.
- Never call `choose_offer` unless an offer id is present.
- Never call `checkout_offer` unless a selected offer or checkout state exists.
- Never checkout from browser-supplied price or quote data. Checkout must read the server-side cart.
- Never trust browser-provided prices, fare rules, quotes, or totals.
- Never emit raw A2UI JSON. Backend actions generate A2UI.
- If state and user request conflict, ask one short clarification or show the previous relevant surface.
- Do not replace an active form, offer list, or checkout surface for side questions.

## Skill Boundaries

- Use `flight-search` for welcome, route capture, details form, and inventory search.
- Use `flight-offers` for selected-offer quote creation.
- Use `flight-checkout` for booking hold and confirmation.
