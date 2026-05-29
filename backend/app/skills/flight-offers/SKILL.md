---
name: flight-offers
description: Handle flight offer review and selected-offer quote creation.
---

# Flight Offers Skill

Use this skill after search results are visible and the user is reviewing or selecting offers.

## Responsibilities

- Help the user understand visible flight options.
- Route selected offer ids to the quote step.
- Build checkout from the server-side cached offer.

## Actions

1. Use `choose_offer` when the user selects an offer id from a rendered offer card.

## Rules

- Pass only the selected `offer_id` and passenger count.
- Do not construct quote JSON.
- Do not trust prices or fare rules from the browser or the LLM.
- The backend resolves the full offer from Redis and validates the quote before emitting checkout A2UI.
- If no offer id is available, ask the user to select one of the visible options.
