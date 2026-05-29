---
name: flight-checkout
description: Confirm checkout and create a booking hold.
---

# Flight Checkout Skill

Use this skill when checkout is visible and the user confirms the selected flight.

## Responsibilities

- Confirm the selected offer.
- Create a booking hold using server-side quote data.
- Show the confirmation surface.

## Actions

1. Use `checkout_offer` when the user confirms checkout for the selected offer.

## Rules

- Pass only the selected `offer_id` and passenger count.
- Do not calculate or override total price.
- The backend resolves pricing from the cached quote.
- Do not invent confirmation codes or booking holds.
- If checkout state is missing, ask the user to select an offer again.
