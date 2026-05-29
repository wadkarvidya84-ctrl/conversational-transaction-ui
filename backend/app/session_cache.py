from __future__ import annotations

import json
import logging
from typing import Any

from .models import BookingHold, CheckoutQuote, FlightCart, FlightOffer, FlightUiState
from .settings import AppSettings

try:
    from redis import Redis
except Exception:  # pragma: no cover
    Redis = None  # type: ignore[assignment]


logger = logging.getLogger("flight_backend.cache")


def _compact_workflow_state(state: FlightUiState) -> dict[str, Any]:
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


class FlightSessionCache:
    def __init__(self, settings: AppSettings) -> None:
        self._debug_logging = settings.debug_logging
        self._ttl_seconds = settings.redis_ttl_seconds
        self._redis_url = settings.redis_url
        self._connection_error = ""
        self._memory: dict[str, dict[str, Any]] = {}
        self._redis: Redis | None = None

        if Redis is not None:
            try:
                client = Redis.from_url(settings.redis_url, decode_responses=True)
                client.ping()
                self._redis = client
                self._debug("cache.connected", backend="redis", redis_url=settings.redis_url, ttl_seconds=self._ttl_seconds)
            except Exception as exc:
                self._connection_error = str(exc)
                if settings.require_redis:
                    raise RuntimeError(f"Redis is required but unavailable at {settings.redis_url}: {exc}") from exc
                self._redis = None
                self._debug("cache.connected", backend="memory", reason="redis_unavailable", error=self._connection_error)
        else:
            self._connection_error = "redis package is not installed"
            if settings.require_redis:
                raise RuntimeError("Redis is required but the redis package is not installed")
            self._debug("cache.connected", backend="memory", reason="redis_package_unavailable")

    @property
    def backend_name(self) -> str:
        return "redis" if self._redis is not None else "memory"

    def diagnostics(self) -> dict[str, Any]:
        return {
            "backend": self.backend_name,
            "redis_url": self._redis_url,
            "redis_connected": self._redis is not None,
            "fallback_reason": "" if self._redis is not None else self._connection_error,
            "session_keys": self.session_keys(),
        }

    def probe_write(self) -> dict[str, Any]:
        session_id = "__probe__"
        payload = {"probe": True}
        self._write(session_id, payload)
        return {
            "backend": self.backend_name,
            "key": self._key(session_id),
            "value": self._read(session_id),
        }

    def session_keys(self) -> list[str]:
        if self._redis is None:
            return [self._key(session_id) for session_id in sorted(self._memory)]

        keys: list[str] = []
        cursor = 0
        while True:
            cursor, batch = self._redis.scan(cursor=cursor, match="flight-session:*", count=100)
            keys.extend(str(key) for key in batch)
            if cursor == 0:
                break
        return sorted(keys)

    def _debug(self, message: str, **fields: Any) -> None:
        if self._debug_logging:
            logger.info("%s %s", message, json.dumps(fields, default=str, sort_keys=True))

    def _key(self, session_id: str) -> str:
        return f"flight-session:{session_id}"

    def _read(self, session_id: str) -> dict[str, Any]:
        if self._redis is None:
            self._debug("cache.read", backend="memory", session_id=session_id, key=session_id)
            return self._memory.setdefault(session_id, {})

        raw = self._redis.get(self._key(session_id))
        if not raw:
            self._debug("cache.read", backend="redis", session_id=session_id, key=self._key(session_id), hit=False)
            return {}
        payload = json.loads(raw)
        self._debug(
            "cache.read",
            backend="redis",
            session_id=session_id,
            key=self._key(session_id),
            hit=True,
            fields=sorted(payload.keys()) if isinstance(payload, dict) else [],
        )
        return payload if isinstance(payload, dict) else {}

    def _write(self, session_id: str, payload: dict[str, Any]) -> None:
        if self._redis is None:
            self._memory[session_id] = payload
            self._debug("cache.write", backend="memory", session_id=session_id, key=session_id, fields=sorted(payload.keys()))
            return

        self._redis.set(
            self._key(session_id),
            json.dumps(payload),
            ex=self._ttl_seconds,
        )
        self._debug(
            "cache.write",
            backend="redis",
            session_id=session_id,
            key=self._key(session_id),
            ttl_seconds=self._ttl_seconds,
            fields=sorted(payload.keys()),
            bytes=len(json.dumps(payload)),
        )

    def snapshot(self, session_id: str) -> dict[str, Any]:
        return self._read(session_id)

    def summary(self, session_id: str) -> dict[str, Any]:
        payload = self._read(session_id)
        return {
            "backend": self.backend_name,
            "key": self._key(session_id),
            "fields": sorted(payload.keys()),
            "turn_count": len(payload.get("turns", [])) if isinstance(payload.get("turns"), list) else 0,
            "workflow_stage": payload.get("workflow_state", {}).get("conversation_stage")
            if isinstance(payload.get("workflow_state"), dict)
            else None,
            "has_workflow_state": isinstance(payload.get("workflow_state"), dict),
            "latest_results_count": len(payload.get("latest_results", [])) if isinstance(payload.get("latest_results"), list) else 0,
            "has_latest_quote": isinstance(payload.get("latest_quote"), dict),
            "has_cart": isinstance(payload.get("cart"), dict),
            "has_latest_hold": isinstance(payload.get("latest_hold"), dict),
        }

    def clear(self, session_id: str) -> None:
        if self._redis is None:
            self._memory.pop(session_id, None)
            return
        self._redis.delete(self._key(session_id))

    def record_turn(self, session_id: str, run_id: str, parent_run_id: str | None, stage: str, prompt: str) -> None:
        payload = self._read(session_id)
        turns = payload.get("turns")
        if not isinstance(turns, list):
            turns = []

        inferred_parent_run_id = parent_run_id
        if inferred_parent_run_id is None:
            for turn in reversed(turns):
                if isinstance(turn, dict) and isinstance(turn.get("run_id"), str):
                    inferred_parent_run_id = turn["run_id"]
                    break

        turns.append(
            {
                "run_id": run_id,
                "parent_run_id": inferred_parent_run_id,
                "stage": stage,
                "prompt": prompt[:160],
            }
        )
        payload["thread_id"] = session_id
        payload["turns"] = turns[-20:]
        self._write(session_id, payload)

    def set_workflow_state(self, session_id: str, state: FlightUiState) -> None:
        payload = self._read(session_id)
        payload["thread_id"] = session_id
        payload["workflow_state"] = _compact_workflow_state(state)
        self._write(session_id, payload)

    def get_workflow_state(self, session_id: str) -> FlightUiState | None:
        payload = self._read(session_id)
        state = payload.get("workflow_state")
        return FlightUiState.model_validate(state) if isinstance(state, dict) else None

    def clear_booking_data(self, session_id: str) -> None:
        payload = self._read(session_id)
        payload["thread_id"] = session_id
        for field in ("latest_results", "latest_quote", "cart", "latest_hold"):
            payload.pop(field, None)
        self._write(session_id, payload)

    def set_search_results(self, session_id: str, offers: list[FlightOffer]) -> None:
        payload = self._read(session_id)
        payload["thread_id"] = session_id
        payload["latest_results"] = [offer.model_dump(mode="json") for offer in offers]
        self._write(session_id, payload)

    def get_search_results(self, session_id: str) -> list[FlightOffer]:
        payload = self._read(session_id)
        return [FlightOffer.model_validate(item) for item in payload.get("latest_results", [])]

    def set_quote(self, session_id: str, quote: CheckoutQuote) -> None:
        payload = self._read(session_id)
        payload["thread_id"] = session_id
        payload["latest_quote"] = quote.model_dump(mode="json")
        self._write(session_id, payload)

    def get_quote(self, session_id: str) -> CheckoutQuote | None:
        payload = self._read(session_id)
        quote = payload.get("latest_quote")
        return CheckoutQuote.model_validate(quote) if isinstance(quote, dict) else None

    def set_cart(self, session_id: str, cart: FlightCart) -> None:
        payload = self._read(session_id)
        payload["thread_id"] = session_id
        payload["cart"] = cart.model_dump(mode="json")
        payload["latest_quote"] = cart.quote.model_dump(mode="json")
        self._write(session_id, payload)

    def get_cart(self, session_id: str) -> FlightCart | None:
        payload = self._read(session_id)
        cart = payload.get("cart")
        if isinstance(cart, dict):
            return FlightCart.model_validate(cart)

        quote = payload.get("latest_quote")
        if isinstance(quote, dict):
            validated_quote = CheckoutQuote.model_validate(quote)
            return FlightCart(
                selected_offer_id=validated_quote.offer.offer_id,
                quote=validated_quote,
                passengers=validated_quote.passengers,
                total_price_usd=validated_quote.total_price_usd,
            )
        return None

    def clear_cart(self, session_id: str) -> None:
        payload = self._read(session_id)
        payload.pop("cart", None)
        payload.pop("latest_quote", None)
        self._write(session_id, payload)

    def set_hold(self, session_id: str, hold: BookingHold) -> None:
        payload = self._read(session_id)
        payload["thread_id"] = session_id
        payload["latest_hold"] = hold.model_dump(mode="json")
        self._write(session_id, payload)

    def get_hold(self, session_id: str) -> BookingHold | None:
        payload = self._read(session_id)
        hold = payload.get("latest_hold")
        return BookingHold.model_validate(hold) if isinstance(hold, dict) else None
