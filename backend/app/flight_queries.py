from __future__ import annotations

import re

from .models import TripIntent


CITY_AIRPORT_ALIASES: dict[str, tuple[str, str]] = {
    "new york": ("JFK", "New York"),
    "nyc": ("JFK", "New York"),
    "jfk": ("JFK", "New York"),
    "paris": ("CDG", "Paris"),
    "cdg": ("CDG", "Paris"),
    "san francisco": ("SFO", "San Francisco"),
    "sfo": ("SFO", "San Francisco"),
    "boston": ("BOS", "Boston"),
    "bos": ("BOS", "Boston"),
    "los angeles": ("LAX", "Los Angeles"),
    "lax": ("LAX", "Los Angeles"),
    "seattle": ("SEA", "Seattle"),
    "sea": ("SEA", "Seattle"),
}


def airport_display(code: str) -> str:
    upper = code.upper()
    for alias_code, label in CITY_AIRPORT_ALIASES.values():
        if alias_code == upper:
            return f"{label} ({upper})"
    return upper


def _find_alias_match(text: str, direction_words: tuple[str, ...]) -> tuple[str, str] | None:
    for words in direction_words:
        pattern = re.compile(
            rf"\b{words}\s+(?P<city>[a-z\s]+?)(?=[\s.,;:!?]*(?:$|(?:from|to|on|for)\b))",
            re.IGNORECASE,
        )
        match = pattern.search(text)
        if not match:
            continue
        city = match.group("city").strip().lower().rstrip(". ,")
        if city in CITY_AIRPORT_ALIASES:
            return CITY_AIRPORT_ALIASES[city]
    return None


def parse_trip_intent(text: str) -> TripIntent | None:
    lowered = text.lower()

    explicit_from = _find_alias_match(lowered, ("from",))
    explicit_to = _find_alias_match(lowered, ("to",))

    if explicit_from and explicit_to:
        return TripIntent(
            origin=explicit_from[0],
            destination=explicit_to[0],
            origin_label=explicit_from[1],
            destination_label=explicit_to[1],
        )

    known_matches: list[tuple[int, str, str]] = []
    for alias, (code, label) in CITY_AIRPORT_ALIASES.items():
        index = lowered.find(alias)
        if index >= 0:
            known_matches.append((index, code, label))

    unique_matches: list[tuple[str, str]] = []
    seen_codes: set[str] = set()
    for _, code, label in sorted(known_matches, key=lambda item: item[0]):
        if code not in seen_codes:
            unique_matches.append((code, label))
            seen_codes.add(code)

    if len(unique_matches) >= 2:
        origin_code, origin_label = unique_matches[0]
        destination_code, destination_label = unique_matches[1]
        return TripIntent(
            origin=origin_code,
            destination=destination_code,
            origin_label=origin_label,
            destination_label=destination_label,
        )

    return None
