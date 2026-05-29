---
name: flight-search
description: Capture route intent and collect flight search details.
---

# Flight Search Skill

Use this skill when the user starts or changes a flight search.

## Responsibilities

- Welcome the user when no route is available.
- Capture origin and destination from natural language.
- Show the A2UI trip-details form when a valid route is found.
- Submit the trip-details form to search inventory.

## Actions

1. Use `show_welcome` for greetings, empty starts, resets, or unclear requests that do not include both an origin and destination.
2. Use `capture_trip_intent` when the user provides a route such as "New York to Paris".
3. Use `submit_trip_details` only after the A2UI details form provides origin, destination, passenger count, and departure date.

## Rules

- For `capture_trip_intent`, pass the user's route request as `user_goal`.
- For `submit_trip_details`, use values from the A2UI form or existing compact state.
- Do not invent missing dates or airport codes.
- Do not emit raw A2UI JSON. The backend action builds the A2UI surface.
