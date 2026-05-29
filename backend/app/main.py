from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from google.genai import types
from pydantic import BaseModel, Field, ValidationError

try:
    from google.adk.agents import Agent as AdkAgent
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService
    from google.adk.skills import load_skill_from_dir
    from google.adk.tools import FunctionTool, ToolContext
    from google.adk.tools import skill_toolset
except Exception:  # pragma: no cover
    AdkAgent = None  # type: ignore[assignment]
    FunctionTool = None  # type: ignore[assignment]
    InMemorySessionService = None  # type: ignore[assignment]
    Runner = None  # type: ignore[assignment]
    ToolContext = Any  # type: ignore[misc, assignment]
    load_skill_from_dir = None  # type: ignore[assignment]
    skill_toolset = None  # type: ignore[assignment]

try:
    from google.adk.models.lite_llm import LiteLlm
except Exception:  # pragma: no cover
    LiteLlm = None  # type: ignore[assignment]

from .agents.adk_workflow import FlightAdvisoryRuntime
from .a2ui import build_generic_answer_surface
from .a2ui_models import FollowUpQuestion, GenericAnswerSurfaceModel, GenericUiBlock, GenericUiPlan
from .flight_queries import parse_trip_intent
from .models import FlightUiState
from .prompts import (
    AGENT_SYSTEM_PROMPT,
    FOLLOWUP_AGENT_SYSTEM_PROMPT,
    LLM_EVALUATION_PROMPTS,
    QUESTION_AGENT_SYSTEM_PROMPT,
    ROUTER_AGENT_SYSTEM_PROMPT,
)
from .session_cache import FlightSessionCache
from .services.flight_service import FlightService
from .settings import load_settings
from .skills.flight_booking_skill import FlightBookingSkill, compact_state_dump
from .tools.flight_booking_actions import FlightBookingActions
from .tools.flight_domain_tools import FlightDomainTools
from .tools.flight_question_tools import FlightQuestionTools


logger = logging.getLogger("flight_backend.debug")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")

settings = load_settings()
flight_service = FlightService()
domain_tools = FlightDomainTools(service=flight_service)
advisory_runtime = FlightAdvisoryRuntime(service=flight_service, settings=settings)
session_cache = FlightSessionCache(settings=settings)
booking_skill = FlightBookingSkill(
    domain_tools=domain_tools,
    advisory_runtime=advisory_runtime,
    session_cache=session_cache,
    settings=settings,
)
booking_actions: FlightBookingActions
question_tools: FlightQuestionTools


def _debug(message: str, **fields: Any) -> None:
    if not settings.debug_logging:
        return
    logger.info("%s %s", message, json.dumps(_summarize(fields), default=str, sort_keys=True))


def _summarize(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _summarize(item) for key, item in value.items() if not _is_sensitive_key(str(key))}
    if isinstance(value, list):
        if len(value) > 5:
            return [_summarize(item) for item in value[:5]] + [f"... {len(value) - 5} more"]
        return [_summarize(item) for item in value]
    if isinstance(value, str):
        return value if len(value) <= 500 else f"{value[:500]}... <truncated {len(value) - 500} chars>"
    return value


def _is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return "api_key" in lowered or "authorization" in lowered or lowered in {"token", "password"}


booking_actions = FlightBookingActions(booking_skill=booking_skill, debug=_debug)
question_tools = FlightQuestionTools(session_cache=session_cache, debug=_debug)
REGISTERED_WORKFLOW_SKILLS = (
    "flight-booking-workflow",
    "flight-search",
    "flight-offers",
    "flight-checkout",
)
BOOTSTRAP_WELCOME_PROMPT = "__flight_bootstrap_welcome__"


class RouterTarget(str, Enum):
    FLIGHT_WORKFLOW_AGENT = "flight_workflow_agent"
    QUESTION_AGENT = "question_agent"


class RouterIntent(str, Enum):
    WORKFLOW_ACTION = "workflow_action"
    NEW_FLIGHT_SEARCH = "new_flight_search"
    WELCOME_OR_RESET = "welcome_or_reset"
    WORKFLOW_CONTINUATION = "workflow_continuation"
    SIDE_QUESTION = "side_question"
    GENERAL_QUESTION = "general_question"


@dataclass(frozen=True)
class RouterDecision:
    target: RouterTarget
    intent: RouterIntent
    preserve_surface: bool
    reason: str
    skill_name: str | None = None
    confidence: float = 1.0
    source: str = "deterministic"


@dataclass(frozen=True)
class QuestionAgentTurnResult:
    events: list[dict[str, Any]]
    used_llm: bool
    fallback_used: bool
    final_text: str


@dataclass(frozen=True)
class FollowUpTemplate:
    topic: str
    question: FollowUpQuestion


class RouterAgentDecisionModel(BaseModel):
    target: RouterTarget
    intent: RouterIntent
    skill_name: str | None = None
    preserve_surface: bool = False
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    reason: str = ""


class FollowUpQuestionsModel(BaseModel):
    questions: list[FollowUpQuestion] = Field(min_length=2, max_length=2)


def _component_summary(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    summaries: list[dict[str, Any]] = []
    for message in messages:
        update = message.get("updateComponents")
        if not isinstance(update, dict):
            if "createSurface" in message:
                summaries.append({"message": "createSurface", "surfaceId": message.get("createSurface", {}).get("surfaceId")})
            continue
        components = update.get("components")
        component_types: list[str] = []
        if isinstance(components, list):
            for component in components:
                if isinstance(component, dict) and isinstance(component.get("component"), str):
                    component_types.append(component["component"])
        summaries.append(
            {
                "message": "updateComponents",
                "surfaceId": update.get("surfaceId"),
                "component_count": len(components) if isinstance(components, list) else 0,
                "component_types": sorted(set(component_types)),
            }
        )
    return summaries


def _build_adk_runner() -> Runner | None:
    if AdkAgent is None or Runner is None or InMemorySessionService is None:
        return None
    if settings.model_provider in {"openai", "local"} and LiteLlm is None:
        return None

    model = LiteLlm(model=settings.adk_model) if settings.model_provider in {"openai", "local"} else settings.adk_model
    tools = _build_adk_tools()
    if not tools:
        return None

    agent = AdkAgent(
        name="flight_booking_agent",
        model=model,
        instruction=AGENT_SYSTEM_PROMPT,
        description="Routes the flight-shopping conversation through the flight-booking skill.",
        tools=tools,
    )
    return Runner(
        agent=agent,
        app_name=settings.app_name,
        session_service=InMemorySessionService(),
        auto_create_session=True,
    )


def _build_question_runner() -> Runner | None:
    if AdkAgent is None or Runner is None or InMemorySessionService is None:
        return None
    if settings.model_provider in {"openai", "local"} and LiteLlm is None:
        return None

    model = LiteLlm(model=settings.adk_model) if settings.model_provider in {"openai", "local"} else settings.adk_model
    agent = AdkAgent(
        name="flight_question_agent",
        model=model,
        instruction=QUESTION_AGENT_SYSTEM_PROMPT,
        description="Answers general and side questions with read-only booking-context tools.",
        tools=_build_question_tools(),
    )
    return Runner(
        agent=agent,
        app_name=f"{settings.app_name}-questions",
        session_service=InMemorySessionService(),
        auto_create_session=True,
    )


def _build_router_runner() -> Runner | None:
    if AdkAgent is None or Runner is None or InMemorySessionService is None:
        return None
    if settings.model_provider in {"openai", "local"} and LiteLlm is None:
        return None

    model = LiteLlm(model=settings.adk_model) if settings.model_provider in {"openai", "local"} else settings.adk_model
    try:
        agent = AdkAgent(
            name="flight_router_agent",
            model=model,
            instruction=ROUTER_AGENT_SYSTEM_PROMPT,
            description="Classifies user turns and chooses the next specialized agent.",
            tools=[],
        )
    except Exception as exc:  # pragma: no cover
        _debug("router_agent.build_failed", error_type=type(exc).__name__, error=str(exc))
        return None
    return Runner(
        agent=agent,
        app_name=f"{settings.app_name}-router",
        session_service=InMemorySessionService(),
        auto_create_session=True,
    )


def _build_followup_runner() -> Runner | None:
    if AdkAgent is None or Runner is None or InMemorySessionService is None:
        return None
    if settings.model_provider in {"openai", "local"} and LiteLlm is None:
        return None

    model = LiteLlm(model=settings.adk_model) if settings.model_provider in {"openai", "local"} else settings.adk_model
    try:
        agent = AdkAgent(
            name="flight_followup_agent",
            model=model,
            instruction=FOLLOWUP_AGENT_SYSTEM_PROMPT,
            description="Generates two follow-up questions after each A2UI surface update.",
            tools=[],
        )
    except Exception as exc:  # pragma: no cover
        _debug("followup_agent.build_failed", error_type=type(exc).__name__, error=str(exc))
        return None
    return Runner(
        agent=agent,
        app_name=f"{settings.app_name}-followups",
        session_service=InMemorySessionService(),
        auto_create_session=True,
    )


def _build_adk_tools() -> list[Any]:
    skill_actions = booking_actions.as_adk_tools()
    if load_skill_from_dir is not None and skill_toolset is not None:
        skill_root = Path(__file__).parent / "skills"
        skill_dirs = [skill_root / skill_name for skill_name in REGISTERED_WORKFLOW_SKILLS]
        try:
            flight_skills = [load_skill_from_dir(skill_dir) for skill_dir in skill_dirs]
            _debug(
                "agent.skill.loaded",
                skill_dirs=[str(skill_dir) for skill_dir in skill_dirs],
                skill_names=[skill.frontmatter.name for skill in flight_skills],
            )
            return [
                skill_toolset.SkillToolset(
                    skills=flight_skills,
                    additional_tools=skill_actions,
                )
            ]
        except Exception as exc:  # pragma: no cover - defensive fallback for older ADK installs
            _debug(
                "agent.skill.load_failed",
                skill_dirs=[str(skill_dir) for skill_dir in skill_dirs],
                error_type=type(exc).__name__,
                error=str(exc),
            )

    if FunctionTool is None:
        return []
    _debug("agent.skill.fallback_to_function_tools")
    return [FunctionTool(action) for action in skill_actions]


def _build_question_tools() -> list[Any]:
    if FunctionTool is None:
        return []
    return [FunctionTool(action) for action in question_tools.as_adk_tools()]


adk_runner = _build_adk_runner()
question_runner = _build_question_runner()
router_runner = _build_router_runner()
followup_runner = _build_followup_runner()


def _extract_action_payload(text: str, prefix: str) -> dict[str, Any] | None:
    if not text.lower().startswith(prefix):
        return None

    json_start = text.find("{")
    if json_start == -1:
        return None

    try:
        payload = json.loads(text[json_start:])
    except json.JSONDecodeError:
        return None

    return payload if isinstance(payload, dict) else None


def _latest_prompt(payload: dict[str, Any]) -> str:
    messages = payload.get("messages")
    if not isinstance(messages, list):
        return ""
    for message in reversed(messages):
        if isinstance(message, dict) and isinstance(message.get("content"), str):
            return message["content"]
    return ""


def _state_from_session(thread_id: str) -> FlightUiState:
    cached_state = session_cache.get_workflow_state(thread_id)
    if cached_state is not None:
        return cached_state
    return FlightUiState()


def _coerce_passengers(value: Any, fallback: int = 1) -> int:
    try:
        return max(1, min(int(value), 6))
    except (TypeError, ValueError):
        return fallback


def _agui_state_event(state: FlightUiState) -> dict[str, Any]:
    return {
        "type": "STATE_SNAPSHOT",
        "snapshot": compact_state_dump(state),
    }


def _agui_a2ui_event(state: FlightUiState, messages: list[dict[str, Any]]) -> dict[str, Any]:
    # AG-UI transports the event; A2UI remains the renderable UI contract inside
    # the custom event payload.
    return {
        "type": "CUSTOM",
        "name": "a2ui.messages",
        "value": {
            "surfaceId": state.surface_id,
            "messages": messages,
        },
    }


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event)}\n\n"


def _text_events(text: str) -> list[dict[str, Any]]:
    return [
        {"type": "TEXT_MESSAGE_CONTENT", "delta": text},
        {"type": "TEXT_MESSAGE_END"},
    ]


def _clean_llm_line(line: str) -> str:
    cleaned = line.strip()
    for prefix in ("### ", "## ", "# ", "- ", "* "):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):].strip()
    return cleaned


def _truncate_text(value: str, limit: int) -> str:
    normalized = " ".join(value.split())
    if len(normalized) <= limit:
        return normalized
    return f"{normalized[: max(0, limit - 1)].rstrip()}..."


def _generic_ui_plan_from_text(text: str) -> GenericUiPlan:
    raw_lines = [line.strip() for line in text.splitlines() if line.strip()]
    lines = [_clean_llm_line(line) for line in raw_lines]
    lines = [line for line in lines if line]
    if not lines:
        return GenericUiPlan(
            title="Eva",
            blocks=[GenericUiBlock(kind="paragraph", text="I do not have a response for that yet.")],
        )

    title = _truncate_text(lines[0], 100) if len(lines) > 1 else "Eva"
    body_lines = raw_lines[1:] if len(raw_lines) > 1 else raw_lines
    blocks: list[GenericUiBlock] = []
    bullet_buffer: list[str] = []

    def flush_bullets() -> None:
        nonlocal bullet_buffer
        if bullet_buffer:
            blocks.append(GenericUiBlock(kind="bullets", items=[_truncate_text(item, 180) for item in bullet_buffer[:8]]))
            bullet_buffer = []

    for raw_line in body_lines:
        stripped = _clean_llm_line(raw_line)
        is_bullet = raw_line.startswith(("- ", "* ")) or re.match(r"^\d+[\.)]\s+", raw_line) is not None
        if is_bullet:
            bullet_buffer.append(_truncate_text(stripped.lstrip("-*0123456789. )").strip(), 180))
            continue

        flush_bullets()
        if len(stripped) <= 80 and stripped.endswith(":"):
            blocks.append(GenericUiBlock(kind="heading", text=_truncate_text(stripped.rstrip(":"), 80)))
        else:
            blocks.append(GenericUiBlock(kind="paragraph", text=_truncate_text(stripped, 700)))

        if len(blocks) >= 10:
            break

    flush_bullets()
    if not blocks:
        blocks.append(GenericUiBlock(kind="paragraph", text=_truncate_text(text, 700)))
    return GenericUiPlan(title=title, blocks=blocks[:10])


def _followup_templates_for_state(state: FlightUiState) -> list[FollowUpTemplate]:
    if state.conversation_stage == "collecting_details":
        return [
            FollowUpTemplate(
                topic="baggage",
                question=FollowUpQuestion(
                    label="Baggage basics",
                    prompt="How do baggage rules usually work before I choose a fare?",
                ),
            ),
            FollowUpTemplate(
                topic="fare_flexibility",
                question=FollowUpQuestion(
                    label="Fare flexibility",
                    prompt="What does refundable or flexible fare mean?",
                ),
            ),
        ]
    if state.conversation_stage == "showing_options":
        return [
            FollowUpTemplate(
                topic="compare",
                question=FollowUpQuestion(
                    label="Compare tradeoffs",
                    prompt="Can you compare the tradeoffs across the visible flight options?",
                ),
            ),
            FollowUpTemplate(
                topic="baggage",
                question=FollowUpQuestion(
                    label="Bags included",
                    prompt="Are bags included in the visible flight options?",
                ),
            ),
        ]
    if state.conversation_stage == "checkout":
        return [
            FollowUpTemplate(
                topic="service_fee",
                question=FollowUpQuestion(
                    label="Service fee",
                    prompt="Why is there a service fee in checkout?",
                ),
            ),
            FollowUpTemplate(
                topic="fare_flexibility",
                question=FollowUpQuestion(
                    label="Change later",
                    prompt="Can I change or cancel this booking later?",
                ),
            ),
        ]
    if state.conversation_stage == "confirmed":
        return [
            FollowUpTemplate(
                topic="next_steps",
                question=FollowUpQuestion(
                    label="What happens next",
                    prompt="What happens after this confirmation?",
                ),
            ),
            FollowUpTemplate(
                topic="hold",
                question=FollowUpQuestion(
                    label="Hold timing",
                    prompt="How long is this itinerary held?",
                ),
            ),
        ]
    return [
        FollowUpTemplate(
            topic="assistant_help",
            question=FollowUpQuestion(
                label="How it works",
                prompt="How does this booking assistant work?",
            ),
        ),
        FollowUpTemplate(
            topic="assistant_scope",
            question=FollowUpQuestion(
                label="What to ask",
                prompt="What kinds of questions can I ask during booking?",
            ),
        ),
    ]


def _fallback_followups_for_state(state: FlightUiState) -> list[FollowUpQuestion]:
    return [template.question for template in _followup_templates_for_state(state)[:2]]


def _generic_answer_model(
    text: str,
    state: FlightUiState,
    *,
    include_continue_action: bool = False,
) -> GenericAnswerSurfaceModel:
    plan = _generic_ui_plan_from_text(text)
    if include_continue_action and _is_active_transaction_stage(state):
        return GenericAnswerSurfaceModel(
            surface_id=state.surface_id,
            plan=plan,
            action_label="Continue booking",
            action_name="continue_booking",
            action_context={"stage": state.conversation_stage},
        )
    return GenericAnswerSurfaceModel(surface_id=state.surface_id, plan=plan)


def _emit_generic_answer_payload(
    text: str,
    state: FlightUiState,
    *,
    include_continue_action: bool = False,
) -> list[dict[str, Any]]:
    messages = build_generic_answer_surface(
        _generic_answer_model(text, state, include_continue_action=include_continue_action)
    )
    _debug(
        "ui.emit.generic_answer",
        assistant_text=text,
        state=compact_state_dump(state),
        a2ui=_component_summary(messages),
        continue_action=include_continue_action and _is_active_transaction_stage(state),
    )
    return [
        *_text_events(text),
        _agui_state_event(state),
        _agui_a2ui_event(state, messages),
    ]


def _is_active_transaction_stage(state: FlightUiState) -> bool:
    return state.conversation_stage in {"collecting_details", "showing_options", "checkout"}


def _is_resumable_transaction_stage(state: FlightUiState) -> bool:
    return state.conversation_stage in {"collecting_details", "showing_options", "checkout", "confirmed"}


CONTINUE_BOOKING_PREFIX = "continue booking"
ACTION_PREFIXES = ("submit trip details", "choose offer", "checkout offer", CONTINUE_BOOKING_PREFIX)
OFFER_ID_PATTERN = re.compile(r"\b[A-Z]{3}-\d{3}\b", re.IGNORECASE)
WELCOME_TERMS = {"hello", "hi", "hey", "start", "welcome", "get started"}
RESET_PATTERNS = (
    "start over",
    "reset",
    "restart",
    "new booking",
    "cancel this booking",
    "clear booking",
)


def _normalized_prompt(prompt: str) -> str:
    return " ".join(prompt.strip().lower().split())


def _has_workflow_action(prompt: str) -> bool:
    normalized = _normalized_prompt(prompt)
    return any(normalized.startswith(prefix) for prefix in ACTION_PREFIXES)


def _is_continue_booking_action(prompt: str) -> bool:
    return _normalized_prompt(prompt).startswith(CONTINUE_BOOKING_PREFIX)


def _is_welcome_request(prompt: str) -> bool:
    normalized = _normalized_prompt(prompt).strip(" .!?")
    if not normalized:
        return True
    return normalized in WELCOME_TERMS


def _is_reset_request(prompt: str) -> bool:
    normalized = _normalized_prompt(prompt)
    return any(pattern in normalized for pattern in RESET_PATTERNS)


def _looks_like_workflow_continuation(prompt: str, state: FlightUiState) -> bool:
    normalized = _normalized_prompt(prompt)
    if _has_workflow_action(prompt) or parse_trip_intent(prompt) is not None:
        return True

    if state.conversation_stage == "showing_options":
        has_offer_id = OFFER_ID_PATTERN.search(prompt) is not None
        has_selection_word = any(word in normalized for word in ("choose", "select", "pick", "book", "reserve"))
        return has_offer_id and has_selection_word

    if state.conversation_stage == "checkout":
        return any(word in normalized for word in ("checkout", "confirm", "book", "purchase", "hold"))

    if state.conversation_stage == "collecting_details":
        has_trip_detail_word = any(word in normalized for word in ("passenger", "traveler", "date", "depart", "leaving"))
        has_date_shape = re.search(r"\b\d{4}-\d{2}-\d{2}\b", normalized) is not None
        return has_trip_detail_word or has_date_shape

    return False


def _classify_router_intent(prompt: str, state: FlightUiState) -> RouterDecision:
    active_transaction = _is_active_transaction_stage(state)

    if _has_workflow_action(prompt):
        return RouterDecision(
            target=RouterTarget.FLIGHT_WORKFLOW_AGENT,
            intent=RouterIntent.WORKFLOW_ACTION,
            preserve_surface=False,
            reason="a2ui_action_prefix",
        )

    if parse_trip_intent(prompt) is not None:
        return RouterDecision(
            target=RouterTarget.FLIGHT_WORKFLOW_AGENT,
            intent=RouterIntent.NEW_FLIGHT_SEARCH,
            preserve_surface=False,
            reason="route_intent_detected",
        )

    if _is_reset_request(prompt):
        return RouterDecision(
            target=RouterTarget.FLIGHT_WORKFLOW_AGENT,
            intent=RouterIntent.WELCOME_OR_RESET,
            preserve_surface=False,
            reason="explicit_reset",
        )

    if not active_transaction and _is_welcome_request(prompt):
        return RouterDecision(
            target=RouterTarget.FLIGHT_WORKFLOW_AGENT,
            intent=RouterIntent.WELCOME_OR_RESET,
            preserve_surface=False,
            reason="welcome_before_transaction",
        )

    if _looks_like_workflow_continuation(prompt, state):
        return RouterDecision(
            target=RouterTarget.FLIGHT_WORKFLOW_AGENT,
            intent=RouterIntent.WORKFLOW_CONTINUATION,
            preserve_surface=False,
            reason=f"workflow_continuation_in_{state.conversation_stage}",
        )

    if active_transaction:
        return RouterDecision(
            target=RouterTarget.QUESTION_AGENT,
            intent=RouterIntent.SIDE_QUESTION,
            preserve_surface=True,
            reason=f"side_question_during_{state.conversation_stage}",
        )

    return RouterDecision(
        target=RouterTarget.QUESTION_AGENT,
        intent=RouterIntent.GENERAL_QUESTION,
        preserve_surface=False,
        reason="general_question_or_unmatched_skill",
    )


def _extract_json_object(text: str) -> dict[str, Any] | None:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped, flags=re.IGNORECASE)
        stripped = re.sub(r"\s*```$", "", stripped)

    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None

    try:
        payload = json.loads(stripped[start : end + 1])
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _router_decision_from_text(text: str, state: FlightUiState) -> RouterDecision | None:
    payload = _extract_json_object(text)
    if payload is None:
        return None

    try:
        parsed = RouterAgentDecisionModel.model_validate(payload)
    except ValidationError as exc:
        _debug("router_agent.parse_failed", error_type=type(exc).__name__, error=str(exc), payload=payload)
        return None

    skill_name = parsed.skill_name if parsed.skill_name in REGISTERED_WORKFLOW_SKILLS else None
    target = parsed.target
    intent = parsed.intent

    if intent in {
        RouterIntent.WORKFLOW_ACTION,
        RouterIntent.NEW_FLIGHT_SEARCH,
        RouterIntent.WELCOME_OR_RESET,
        RouterIntent.WORKFLOW_CONTINUATION,
    }:
        target = RouterTarget.FLIGHT_WORKFLOW_AGENT
        if skill_name is None:
            skill_name = "flight-booking-workflow"
    else:
        target = RouterTarget.QUESTION_AGENT
        skill_name = None

    preserve_surface = parsed.preserve_surface
    if _is_active_transaction_stage(state) and target == RouterTarget.QUESTION_AGENT:
        preserve_surface = True
        intent = RouterIntent.SIDE_QUESTION
    elif target == RouterTarget.QUESTION_AGENT:
        preserve_surface = False
        intent = RouterIntent.GENERAL_QUESTION

    return RouterDecision(
        target=target,
        intent=intent,
        preserve_surface=preserve_surface,
        reason=parsed.reason or "router_agent_decision",
        skill_name=skill_name,
        confidence=parsed.confidence,
        source="router_agent",
    )


def _conservative_router_failure_decision(state: FlightUiState, reason: str) -> RouterDecision:
    active_transaction = _is_active_transaction_stage(state)
    return RouterDecision(
        target=RouterTarget.QUESTION_AGENT,
        intent=RouterIntent.SIDE_QUESTION if active_transaction else RouterIntent.GENERAL_QUESTION,
        preserve_surface=active_transaction,
        reason=reason,
        confidence=0.0,
        source="router_failure_fallback",
    )


async def _classify_turn_with_router_agent(prompt: str, state: FlightUiState, thread_id: str, run_id: str) -> RouterDecision:
    if router_runner is None or not settings.llm_enabled:
        fallback = _conservative_router_failure_decision(state, "router_unavailable_or_llm_disabled")
        _debug(
            "router_agent.skipped",
            reason="router_unavailable_or_llm_disabled",
            fallback_target=fallback.target.value,
            fallback_intent=fallback.intent.value,
        )
        return fallback

    router_input = {
        "user_prompt": prompt,
        "compact_state": compact_state_dump(state),
        "active_transaction": _is_active_transaction_stage(state),
        "registered_workflow_skills": list(REGISTERED_WORKFLOW_SKILLS),
        "available_targets": [target.value for target in RouterTarget],
    }
    content = types.Content(
        role="user",
        parts=[types.Part(text=json.dumps(router_input, default=str, sort_keys=True))],
    )
    final_text = ""

    try:
        async with asyncio.timeout(settings.llm_turn_timeout_seconds):
            async for event in router_runner.run_async(
                user_id=thread_id or "demo-user",
                session_id=thread_id or "default-session",
                invocation_id=f"{run_id}-router" if run_id else None,
                new_message=content,
                state_delta={
                    "cache_session_id": thread_id or "flight-demo-thread",
                    "flight_ui_state": compact_state_dump(state),
                },
            ):
                if event.is_final_response() and event.content and event.content.parts:
                    text_parts = [part.text for part in event.content.parts if getattr(part, "text", None)]
                    final_text = "\n".join(text_parts).strip()
                    _debug("router_agent.final_text", text=final_text)
    except Exception as exc:
        _debug("router_agent.error", error_type=type(exc).__name__, error=str(exc))
        return _conservative_router_failure_decision(state, f"router_agent_error:{type(exc).__name__}")

    decision = _router_decision_from_text(final_text, state)
    if decision is None:
        fallback = _conservative_router_failure_decision(state, "router_agent_invalid_response")
        _debug("router_agent.invalid_response", response=final_text, fallback_intent=fallback.intent.value)
        return fallback

    _debug(
        "router_agent.decision",
        target=decision.target.value,
        intent=decision.intent.value,
        skill_name=decision.skill_name,
        confidence=decision.confidence,
        preserve_surface=decision.preserve_surface,
        reason=decision.reason,
    )
    return decision


def _followup_questions_from_text(text: str) -> list[FollowUpQuestion] | None:
    payload = _extract_json_object(text)
    if payload is None:
        return None

    try:
        parsed = FollowUpQuestionsModel.model_validate(payload)
    except ValidationError as exc:
        _debug("followup_agent.parse_failed", error_type=type(exc).__name__, error=str(exc), payload=payload)
        return None

    return parsed.questions[:2]


def _is_redundant_followup(question: FollowUpQuestion, state: FlightUiState) -> bool:
    text = f"{question.label} {question.prompt}".lower()
    stage_terms = {
        "collecting_details": (
            "origin",
            "destination",
            "from where",
            "where are you flying",
            "to where",
            "departure date",
            "travel date",
            "date would",
            "what date",
            "passenger",
            "traveler",
            "show available flights",
            "show flights",
        ),
        "showing_options": (
            "which flight",
            "which option",
            "choose",
            "select",
            "pick",
            "book this",
            "reserve",
            "offer id",
        ),
        "checkout": (
            "checkout now",
            "confirm now",
            "confirm checkout",
            "purchase",
            "pay now",
            "complete booking",
            "book now",
            "place order",
        ),
        "confirmed": (
            "confirm booking",
            "checkout",
            "pay",
            "purchase",
        ),
    }.get(state.conversation_stage, ())
    return any(term in text for term in stage_terms)


def _followup_topic(question: FollowUpQuestion) -> str | None:
    text = f"{question.label} {question.prompt}".lower()
    if any(term in text for term in ("bag", "baggage", "carry-on", "carry on", "checked")):
        return "baggage"
    if any(term in text for term in ("refund", "refundable", "change", "cancel", "flexible", "fare rule", "fare policy")):
        return "fare_flexibility"
    if any(term in text for term in ("service fee", "fee", "fees", "charge", "charges", "total", "price breakdown")):
        return "service_fee"
    if any(term in text for term in ("compare", "tradeoff", "trade-off", "best option", "which option")):
        return "compare"
    if any(term in text for term in ("hold", "held", "reserved")):
        return "hold"
    if any(term in text for term in ("what happens next", "after confirmation", "next step", "next steps")):
        return "next_steps"
    if any(term in text for term in ("how does this", "how it works", "booking assistant")):
        return "assistant_help"
    if any(term in text for term in ("what can i ask", "kinds of questions", "what kinds")):
        return "assistant_scope"
    return None


def _usable_followup_questions(
    questions: list[FollowUpQuestion] | None,
    state: FlightUiState,
) -> list[FollowUpQuestion] | None:
    if questions is None or len(questions) != 2:
        return None
    if any(_is_redundant_followup(question, state) for question in questions):
        return None
    return questions


def _curated_followup_questions(
    questions: list[FollowUpQuestion] | None,
    state: FlightUiState,
) -> list[FollowUpQuestion]:
    templates = _followup_templates_for_state(state)
    selected: list[FollowUpQuestion] = []
    selected_topics: set[str] = set()

    def select_template(template: FollowUpTemplate) -> None:
        if len(selected) >= 2 or template.topic in selected_topics:
            return
        if _is_redundant_followup(template.question, state):
            return
        selected_topics.add(template.topic)
        selected.append(template.question)

    if questions is not None:
        for question in questions:
            if _is_redundant_followup(question, state):
                continue
            topic = _followup_topic(question)
            if topic is None:
                continue
            for template in templates:
                if template.topic == topic:
                    select_template(template)
                    break

    for template in templates:
        select_template(template)

    return selected[:2]


def _component_types_from_a2ui_value(value: Any) -> list[str]:
    if not isinstance(value, dict):
        return []
    messages = value.get("messages")
    if not isinstance(messages, list):
        return []

    component_types: set[str] = set()
    for message in messages:
        if not isinstance(message, dict):
            continue
        update = message.get("updateComponents")
        if not isinstance(update, dict):
            continue
        components = update.get("components")
        if not isinstance(components, list):
            continue
        for component in components:
            if isinstance(component, dict) and isinstance(component.get("component"), str):
                component_types.add(component["component"])
    return sorted(component_types)


def _followup_questions_event(
    state: FlightUiState,
    questions: list[FollowUpQuestion],
    *,
    source: str,
) -> dict[str, Any] | None:
    if len(questions) != 2:
        return None
    return {
        "type": "CUSTOM",
        "name": "followup.questions",
        "value": {
            "surfaceId": state.surface_id,
            "source": source,
            "questions": [question.model_dump(mode="json") for question in questions],
        },
    }


async def _generate_followup_questions_event(
    *,
    prompt: str,
    assistant_text: str,
    state: FlightUiState,
    a2ui_value: Any,
    thread_id: str,
    run_id: str,
) -> dict[str, Any] | None:
    component_types = _component_types_from_a2ui_value(a2ui_value)
    final_text = ""

    if followup_runner is not None and settings.llm_enabled:
        followup_input = {
            "user_prompt": prompt,
            "assistant_text": assistant_text,
            "compact_state": compact_state_dump(state),
            "active_transaction": _is_active_transaction_stage(state),
            "surface_component_types": component_types,
        }
        try:
            content = types.Content(
                role="user",
                parts=[types.Part(text=json.dumps(followup_input, default=str, sort_keys=True))],
            )
            async with asyncio.timeout(settings.followup_turn_timeout_seconds):
                async for event in followup_runner.run_async(
                    user_id=thread_id or "demo-user",
                    session_id=thread_id or "default-session",
                    invocation_id=f"{run_id}-followups" if run_id else None,
                    new_message=content,
                    state_delta={
                        "cache_session_id": thread_id or "flight-demo-thread",
                        "flight_ui_state": compact_state_dump(state),
                    },
                ):
                    if event.is_final_response() and event.content and event.content.parts:
                        text_parts = [part.text for part in event.content.parts if getattr(part, "text", None)]
                        final_text = "\n".join(text_parts).strip()
                        _debug("followup_agent.final_text", text=final_text)
        except Exception as exc:
            _debug("followup_agent.error", error_type=type(exc).__name__, error=str(exc))

        questions = _usable_followup_questions(_followup_questions_from_text(final_text), state)
        if questions is not None:
            _debug(
                "followup_agent.generated",
                source="llm",
                questions=[question.model_dump(mode="json") for question in questions],
                component_types=component_types,
            )
            return _followup_questions_event(state, questions, source="llm")
        if final_text:
            _debug("followup_agent.rejected", reason="redundant_or_invalid_questions", response=final_text)

    if not settings.allow_fallback_model:
        _debug("followup_agent.skipped", reason="llm_unavailable_or_invalid_no_fallback")
        return None

    questions = _fallback_followups_for_state(state)
    _debug(
        "followup_agent.generated",
        source="fallback",
        questions=[question.model_dump(mode="json") for question in questions],
        component_types=component_types,
    )
    return _followup_questions_event(state, questions, source="fallback")


def _emit_side_question_payload(text: str, state: FlightUiState) -> list[dict[str, Any]]:
    _debug(
        "ui.emit.side_question",
        assistant_text=text,
        state=compact_state_dump(state),
        reason="generic_answer_with_continue_action",
    )
    return _emit_generic_answer_payload(text, state, include_continue_action=True)


def _money(value: float) -> str:
    return f"${value:.0f}" if float(value).is_integer() else f"${value:.2f}"


def _deterministic_side_question_answer(prompt: str, state: FlightUiState, session_id: str | None = None) -> str:
    normalized = prompt.strip()
    lowered = normalized.lower()
    stage_hint = {
        "collecting_details": "The trip details form is still open.",
        "showing_options": "The flight options are still open.",
        "checkout": "Checkout is still open.",
    }.get(state.conversation_stage, "Please try that again.")

    if any(term in lowered for term in ("how does this booking assistant work", "how does this work", "what can i ask", "what kinds of questions")):
        if _is_active_transaction_stage(state):
            return (
                "You can ask a side question at any point without losing the booking step. "
                "If your message is a booking action, the router sends it to the workflow skill. "
                "If it is an explanation or policy question, the question agent answers it and the current card stays resumable. "
                f"{stage_hint}"
            )
        return (
            "You can ask for a route like New York to Paris, then use the cards to enter trip details, compare offers, "
            "select a fare, and confirm checkout. You can also ask policy, baggage, fee, or fare-rule questions during the flow."
        )

    if any(term in lowered for term in ("what happens next", "after confirmation", "next step", "next steps")):
        hold = session_cache.get_hold(session_id) if session_id else None
        if hold is not None:
            return (
                f"The itinerary is held under confirmation code {hold.confirmation_code}. "
                f"The hold stays active until {hold.held_until.isoformat()}. "
                "A production system would move from here into ticketing, payment capture, or support follow-up."
            )
        if state.conversation_stage == "collecting_details":
            return f"Next, complete the trip details card so I can search inventory and show available fares. {stage_hint}"
        if state.conversation_stage == "showing_options":
            return f"Next, review the visible options and choose one fare to create a server-side checkout quote. {stage_hint}"
        if state.conversation_stage == "checkout":
            return f"Next, confirm checkout to create a booking hold from the selected cart item. {stage_hint}"

    if any(term in lowered for term in ("hold", "held", "reserved")):
        hold = session_cache.get_hold(session_id) if session_id else None
        if hold is not None:
            return (
                f"This itinerary is held until {hold.held_until.isoformat()} with confirmation code {hold.confirmation_code}. "
                "The hold data is stored server-side so the browser is not the source of truth."
            )
        return (
            "A hold is created only after checkout is confirmed. Before that, the selected offer and quote live in the server-side cart. "
            f"{stage_hint}"
        )

    if any(term in lowered for term in ("compare", "tradeoff", "trade-off", "which option", "best option")):
        offers = session_cache.get_search_results(session_id) if session_id else []
        if offers:
            cheapest = min(offers, key=lambda offer: offer.price_usd)
            nonstop = [offer for offer in offers if offer.stop_count == 0]
            refundable = [offer for offer in offers if offer.refundable]
            details = [
                f"{cheapest.airline} {cheapest.flight_number} is the lowest visible fare at {_money(cheapest.price_usd)}",
            ]
            if nonstop:
                first_nonstop = sorted(nonstop, key=lambda offer: offer.price_usd)[0]
                details.append(f"{first_nonstop.airline} {first_nonstop.flight_number} is a nonstop option")
            if refundable:
                first_refundable = sorted(refundable, key=lambda offer: offer.price_usd)[0]
                details.append(f"{first_refundable.airline} {first_refundable.flight_number} is marked refundable")
            return (
                "Here is the current tradeoff: "
                + "; ".join(details)
                + ". Review price, stops, baggage, and refund rules before choosing. "
                + stage_hint
            )
        return f"Once flight options are visible, I can compare price, stops, baggage, and fare flexibility across them. {stage_hint}"

    if any(term in lowered for term in ("service fee", "service fees", "fee", "fees", "charge", "charges", "price breakdown", "total")):
        cart = session_cache.get_cart(session_id) if session_id else None
        if cart is not None:
            fare_subtotal = cart.quote.offer.price_usd * cart.passengers
            return (
                f"The service fee is {_money(cart.quote.service_fee_usd)}. "
                "It is added by the booking service on top of the selected fare. "
                f"For this checkout, the fare subtotal is {_money(fare_subtotal)} for {cart.passengers} traveler(s), "
                f"the service fee is {_money(cart.quote.service_fee_usd)}, and the total is {_money(cart.total_price_usd)}. "
                f"{stage_hint}"
            )
        return (
            "The service fee is the booking-service charge added when a selected offer is quoted. "
            "In this demo it starts at $24 for one traveler and adds $10 for each additional traveler. "
            f"{stage_hint}"
        )

    if any(term in lowered for term in ("bag", "baggage", "carry-on", "carry on", "checked bag")):
        offers = session_cache.get_search_results(session_id) if session_id else []
        cart = session_cache.get_cart(session_id) if session_id else None
        if cart is not None:
            offer = cart.quote.offer
            return (
                f"For the selected fare, {'carry-on is included' if offer.carry_on_included else 'carry-on is not included'} "
                f"and {offer.bags_included} checked bag(s) are included. "
                "Baggage rules come from the server-side fare data for the selected offer. "
                f"{stage_hint}"
            )
        if offers:
            bag_summary = "; ".join(
                f"{offer.airline} {offer.flight_number}: {offer.bags_included} checked bag(s), "
                f"{'carry-on included' if offer.carry_on_included else 'no carry-on included'}"
                for offer in offers[:3]
            )
            return (
                f"The visible offers include baggage details: {bag_summary}. "
                "Exact baggage rules can vary by fare brand and airline, so checkout should rely on the selected offer's server-side fare data. "
                f"{stage_hint}"
            )
        return (
            "Baggage rules depend on the airline and fare brand. In this demo, each flight offer shows whether carry-on is included "
            "and how many checked bags are included once the available flights are displayed. "
            f"{stage_hint}"
        )

    if any(term in lowered for term in ("refundable", "refund", "change", "flexible", "fare rule", "fare rules")):
        cart = session_cache.get_cart(session_id) if session_id else None
        if cart is not None:
            offer = cart.quote.offer
            refund_text = "refundable" if offer.refundable else "not marked refundable"
            return (
                f"The selected fare is {refund_text}. Change policy: {offer.change_policy}. "
                f"Cancellation policy: {offer.cancellation_policy}. "
                "Those rules come from the selected server-side offer, not from the browser. "
                f"{stage_hint}"
            )
        return (
            "Refund and change rules depend on the fare brand. Once offers are shown, each card includes the change and cancellation policy "
            "from server-side fare data. "
            f"{stage_hint}"
        )

    if "polic" in lowered:
        return (
            "Flight policies usually cover changes, cancellations, baggage, refunds, and fare restrictions. "
            "Each offer shows the fare policy from the server-side offer data, and checkout uses the selected cart item "
            "as the source of truth. "
            f"{stage_hint}"
        )
    return stage_hint


def _emit_tool_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    state = FlightUiState.model_validate(payload.get("state") or {})
    messages = payload.get("a2ui_messages")
    assistant_text = payload.get("assistant_text")
    if not isinstance(messages, list) or not isinstance(assistant_text, str):
        _debug("ui.emit.skipped", reason="invalid_tool_payload", payload=payload)
        return []
    _debug(
        "ui.emit",
        assistant_text=assistant_text,
        state=compact_state_dump(state),
        a2ui=_component_summary(messages),
    )
    return [
        *_text_events(assistant_text),
        _agui_state_event(state),
        _agui_a2ui_event(state, messages),
    ]


class _LocalToolContext:
    def __init__(self, initial_state: FlightUiState, cache_session_id: str) -> None:
        self.state = {
            "cache_session_id": cache_session_id,
            "flight_ui_state": compact_state_dump(initial_state),
        }


def _is_bootstrap_welcome_prompt(prompt: str) -> bool:
    return prompt.strip() == BOOTSTRAP_WELCOME_PROMPT


def _emit_bootstrap_welcome(state: FlightUiState, session_id: str) -> list[dict[str, Any]]:
    _debug("bootstrap.welcome", session_id=session_id, state=compact_state_dump(state))
    if _is_resumable_transaction_stage(state):
        return _emit_continue_booking(state, session_id)
    result = booking_actions.show_welcome(tool_context=_LocalToolContext(state, session_id))  # type: ignore[arg-type]
    return _emit_tool_payload(result)


def _emit_continue_booking(state: FlightUiState, session_id: str) -> list[dict[str, Any]]:
    _debug("action.continue_booking", session_id=session_id, state=compact_state_dump(state))
    result = booking_actions.continue_booking(tool_context=_LocalToolContext(state, session_id))  # type: ignore[arg-type]
    return _emit_tool_payload(result)


async def _run_deterministic_turn(prompt: str, state: FlightUiState, session_id: str) -> list[dict[str, Any]]:
    _debug("router.deterministic.start", prompt=prompt, session_id=session_id, state=compact_state_dump(state))
    decision = _classify_router_intent(prompt, state)
    _debug(
        "router.decision",
        path="deterministic",
        target=decision.target.value,
        intent=decision.intent.value,
        source=decision.source,
        skill_name=decision.skill_name,
        confidence=decision.confidence,
        preserve_surface=decision.preserve_surface,
        reason=decision.reason,
    )

    if decision.target == RouterTarget.QUESTION_AGENT:
        text = _deterministic_side_question_answer(prompt, state, session_id)
        if decision.preserve_surface:
            return _emit_side_question_payload(text, state)
        return _emit_generic_answer_payload(text, state)

    tool_context = _LocalToolContext(state, session_id)

    if _is_continue_booking_action(prompt):
        _debug("router.deterministic.match", route="continue_booking")
        result = booking_actions.continue_booking(tool_context=tool_context)  # type: ignore[arg-type]
        return _emit_tool_payload(result)

    trip_details_payload = _extract_action_payload(prompt, "submit trip details")
    if trip_details_payload:
        _debug("router.deterministic.match", route="submit_trip_details", payload=trip_details_payload)
        result = await booking_actions.submit_trip_details(
            origin=str(trip_details_payload.get("origin", "")).upper(),
            destination=str(trip_details_payload.get("destination", "")).upper(),
            origin_label=str(trip_details_payload.get("origin_label", "")),
            destination_label=str(trip_details_payload.get("destination_label", "")),
            passengers=_coerce_passengers(trip_details_payload.get("passengers", 1)),
            departure_date=str(trip_details_payload.get("departure_date", "")),
            tool_context=tool_context,  # type: ignore[arg-type]
        )
        return _emit_tool_payload(result)

    choose_offer_payload = _extract_action_payload(prompt, "choose offer")
    if choose_offer_payload:
        _debug("router.deterministic.match", route="choose_offer", payload=choose_offer_payload)
        result = booking_actions.choose_offer(
            offer_id=str(choose_offer_payload.get("offer_id", "")).upper(),
            passengers=_coerce_passengers(choose_offer_payload.get("passengers", 1)),
            tool_context=tool_context,  # type: ignore[arg-type]
        )
        return _emit_tool_payload(result)

    if state.conversation_stage == "showing_options" and _looks_like_workflow_continuation(prompt, state):
        offer_match = OFFER_ID_PATTERN.search(prompt)
        if offer_match:
            _debug("router.deterministic.match", route="choose_offer_from_text", offer_id=offer_match.group(0))
            result = booking_actions.choose_offer(
                offer_id=offer_match.group(0).upper(),
                passengers=_coerce_passengers(state.latest_request.passengers if state.latest_request else 1),
                tool_context=tool_context,  # type: ignore[arg-type]
            )
            return _emit_tool_payload(result)

    checkout_payload = _extract_action_payload(prompt, "checkout offer")
    if checkout_payload:
        _debug("router.deterministic.match", route="checkout_offer", payload=checkout_payload)
        result = booking_actions.checkout_offer(
            offer_id=str(checkout_payload.get("offer_id", "")).upper(),
            passengers=_coerce_passengers(checkout_payload.get("passengers", 1)),
            tool_context=tool_context,  # type: ignore[arg-type]
        )
        return _emit_tool_payload(result)

    if state.conversation_stage == "checkout" and _looks_like_workflow_continuation(prompt, state):
        offer_id = state.selected_offer_id or ""
        _debug("router.deterministic.match", route="checkout_offer_from_text", offer_id=offer_id)
        result = booking_actions.checkout_offer(
            offer_id=offer_id,
            passengers=_coerce_passengers(state.latest_request.passengers if state.latest_request else 1),
            tool_context=tool_context,  # type: ignore[arg-type]
        )
        return _emit_tool_payload(result)

    if parse_trip_intent(prompt) is not None:
        _debug("router.deterministic.match", route="capture_trip_intent")
        result = booking_actions.capture_trip_intent(prompt, tool_context=tool_context)  # type: ignore[arg-type]
        return _emit_tool_payload(result)

    if decision.intent == RouterIntent.WORKFLOW_CONTINUATION:
        _debug("router.deterministic.match", route="workflow_continuation_without_action")
        return _emit_side_question_payload(_deterministic_side_question_answer(prompt, state, session_id), state)

    _debug("router.deterministic.match", route="show_welcome")
    result = booking_actions.show_welcome(tool_context=tool_context)  # type: ignore[arg-type]
    return _emit_tool_payload(result)


async def _run_question_agent_turn(
    prompt: str,
    state: FlightUiState,
    thread_id: str,
    run_id: str,
    *,
    preserve_surface: bool,
) -> QuestionAgentTurnResult:
    final_text = ""
    used_llm = False
    llm_attempted = question_runner is not None and settings.llm_enabled
    _debug(
        "question_agent.turn.start",
        prompt=prompt,
        thread_id=thread_id,
        run_id=run_id,
        provider=settings.model_provider,
        model=settings.adk_model,
        llm_enabled=settings.llm_enabled,
        question_runner=question_runner is not None,
        preserve_surface=preserve_surface,
        state=compact_state_dump(state),
    )

    if llm_attempted:
        try:
            content = types.Content(role="user", parts=[types.Part(text=prompt)])
            async with asyncio.timeout(settings.llm_turn_timeout_seconds):
                async for event in question_runner.run_async(
                    user_id=thread_id or "demo-user",
                    session_id=thread_id or "default-session",
                    invocation_id=f"{run_id}-question" if run_id else None,
                    new_message=content,
                    state_delta={
                        "cache_session_id": thread_id or "flight-demo-thread",
                        "flight_ui_state": compact_state_dump(state),
                    },
                ):
                    for function_response in event.get_function_responses():
                        _debug("question_agent.function_response", response=getattr(function_response, "response", None))

                    if event.is_final_response() and event.content and event.content.parts:
                        text_parts = [part.text for part in event.content.parts if getattr(part, "text", None)]
                        final_text = "\n".join(text_parts).strip()
                        used_llm = bool(final_text)
                        _debug("question_agent.final_text", text=final_text)
        except Exception as exc:
            _debug("question_agent.turn.error", error_type=type(exc).__name__, error=str(exc))
            if not settings.allow_fallback_model:
                raise

    if not final_text:
        if llm_attempted and not settings.allow_fallback_model:
            raise RuntimeError("Question agent returned no final response.")
        final_text = _deterministic_side_question_answer(prompt, state, thread_id)
        _debug("question_agent.turn.fallback", reason="no_final_text_or_unavailable", text=final_text)

    events = _emit_side_question_payload(final_text, state) if preserve_surface else _emit_generic_answer_payload(final_text, state)
    _debug(
        "question_agent.turn.end",
        llm_attempted=llm_attempted,
        llm_responded=used_llm,
        fallback_used=not used_llm,
        preserve_surface=preserve_surface,
        event_count=len(events),
    )
    return QuestionAgentTurnResult(
        events=events,
        used_llm=used_llm,
        fallback_used=not used_llm,
        final_text=final_text,
    )


async def _run_adk_turn(prompt: str, state: FlightUiState, thread_id: str, run_id: str) -> AsyncIterator[dict[str, Any]]:
    yielded_event_count = 0
    if _is_bootstrap_welcome_prompt(prompt):
        welcome_events = _emit_bootstrap_welcome(state, thread_id)
        _debug(
            "agent.turn.bootstrap_welcome",
            event_count=len(welcome_events),
            thread_id=thread_id,
            run_id=run_id,
        )
        for event in welcome_events:
            yielded_event_count += 1
            yield event
        _debug("agent.turn.end", llm_responded=False, fallback_used=False, yielded_event_count=yielded_event_count)
        return

    if _is_continue_booking_action(prompt):
        continue_events = _emit_continue_booking(state, thread_id)
        _debug(
            "agent.turn.continue_booking",
            event_count=len(continue_events),
            thread_id=thread_id,
            run_id=run_id,
        )
        for event in continue_events:
            yielded_event_count += 1
            yield event
        _debug("agent.turn.end", llm_responded=False, fallback_used=False, yielded_event_count=yielded_event_count)
        return

    decision = await _classify_turn_with_router_agent(prompt, state, thread_id, run_id)
    _debug(
        "agent.turn.start",
        prompt=prompt,
        thread_id=thread_id,
        run_id=run_id,
        provider=settings.model_provider,
        model=settings.adk_model,
        llm_enabled=settings.llm_enabled,
        adk_runner=adk_runner is not None,
        state=compact_state_dump(state),
    )
    _debug(
        "router.decision",
        path="adk",
        target=decision.target.value,
        intent=decision.intent.value,
        source=decision.source,
        skill_name=decision.skill_name,
        confidence=decision.confidence,
        preserve_surface=decision.preserve_surface,
        reason=decision.reason,
    )

    if decision.target == RouterTarget.QUESTION_AGENT:
        question_result = await _run_question_agent_turn(
            prompt,
            state,
            thread_id,
            run_id,
            preserve_surface=decision.preserve_surface,
        )
        _debug(
            "agent.turn.llm_outcome",
            llm_responded=question_result.used_llm,
            outcome=decision.intent.value,
            fallback_used=question_result.fallback_used,
            routed_to=decision.target.value,
            router_source=decision.source,
            router_skill_name=decision.skill_name,
            event_count=len(question_result.events),
        )
        for event in question_result.events:
            yielded_event_count += 1
            yield event
        _debug(
            "agent.turn.end",
            llm_responded=question_result.used_llm,
            fallback_used=question_result.fallback_used,
            yielded_event_count=yielded_event_count,
        )
        return

    if adk_runner is None or not settings.llm_enabled:
        _debug("agent.turn.path", path="deterministic", reason="adk_unavailable_or_llm_disabled")
        fallback_events = await _run_deterministic_turn(prompt, state, session_id=thread_id)
        _debug(
            "agent.turn.llm_outcome",
            llm_responded=False,
            outcome="not_attempted",
            reason="adk_unavailable_or_llm_disabled",
            fallback_used=True,
            fallback_event_count=len(fallback_events),
        )
        for event in fallback_events:
            yielded_event_count += 1
            yield event
        _debug("agent.turn.end", llm_responded=False, fallback_used=True, yielded_event_count=yielded_event_count)
        return

    content = types.Content(role="user", parts=[types.Part(text=prompt)])
    saw_tool_payload = False
    final_text = ""

    try:
        async with asyncio.timeout(settings.llm_turn_timeout_seconds):
            async for event in adk_runner.run_async(
                user_id=thread_id or "demo-user",
                session_id=thread_id or "default-session",
                invocation_id=run_id or None,
                new_message=content,
                state_delta={
                    "cache_session_id": thread_id or "flight-demo-thread",
                    "flight_ui_state": compact_state_dump(state),
                },
            ):
                for function_response in event.get_function_responses():
                    response = getattr(function_response, "response", None)
                    _debug("agent.function_response", response=response)
                    if isinstance(response, dict) and response.get("kind") == "flight_ui_update":
                        saw_tool_payload = True
                        for outgoing in _emit_tool_payload(response):
                            yielded_event_count += 1
                            yield outgoing

                if event.is_final_response() and event.content and event.content.parts:
                    text_parts = [part.text for part in event.content.parts if getattr(part, "text", None)]
                    final_text = "\n".join(text_parts).strip()
                    _debug("agent.final_text", text=final_text)
    except Exception as exc:
        _debug("agent.turn.error", error_type=type(exc).__name__, error=str(exc))
        if not settings.allow_fallback_model:
            _debug(
                "agent.turn.llm_outcome",
                llm_responded=False,
                outcome="error",
                fallback_used=False,
                error_type=type(exc).__name__,
            )
            raise
        _debug("agent.turn.path", path="deterministic", reason="llm_error_fallback")
        fallback_events = await _run_deterministic_turn(prompt, state, session_id=thread_id)
        _debug(
            "agent.turn.llm_outcome",
            llm_responded=False,
            outcome="error",
            fallback_used=True,
            fallback_event_count=len(fallback_events),
            error_type=type(exc).__name__,
        )
        for event in fallback_events:
            yielded_event_count += 1
            yield event
        _debug("agent.turn.end", llm_responded=False, fallback_used=True, yielded_event_count=yielded_event_count)
        return

    if not saw_tool_payload:
        if final_text:
            if _is_active_transaction_stage(state):
                _debug("agent.turn.path", path="side_question_generic_a2ui", reason="final_text_during_active_transaction")
                generic_events = _emit_side_question_payload(final_text, state)
                outcome = "side_question_generic_a2ui"
            else:
                _debug("agent.turn.path", path="generic_a2ui_answer", reason="final_text_without_tool")
                generic_events = _emit_generic_answer_payload(final_text, state)
                outcome = "generic_a2ui_answer"
            _debug(
                "agent.turn.llm_outcome",
                llm_responded=True,
                outcome=outcome,
                fallback_used=False,
                final_text=final_text,
                fallback_event_count=0,
                generic_event_count=len(generic_events),
            )
            for event in generic_events:
                yielded_event_count += 1
                yield event
        elif settings.allow_fallback_model:
            _debug("agent.turn.path", path="deterministic", reason="no_response_fallback")
            fallback_events = await _run_deterministic_turn(prompt, state, session_id=thread_id)
            _debug(
                "agent.turn.llm_outcome",
                llm_responded=False,
                outcome="no_response",
                fallback_used=True,
                fallback_event_count=len(fallback_events),
            )
            for event in fallback_events:
                yielded_event_count += 1
                yield event
        else:
            _debug(
                "agent.turn.llm_outcome",
                llm_responded=False,
                outcome="no_response",
                fallback_used=False,
            )
    else:
        _debug(
            "agent.turn.llm_outcome",
            llm_responded=True,
            outcome="tool_payload",
            fallback_used=False,
            final_text=final_text,
        )
    _debug("agent.turn.end", llm_responded=saw_tool_payload or bool(final_text), fallback_used=False, yielded_event_count=yielded_event_count)


async def _agent_event_stream(payload: dict[str, Any]) -> AsyncIterator[str]:
    prompt = _latest_prompt(payload)
    thread_id = str(payload.get("thread_id") or "flight-demo-thread")
    state = _state_from_session(thread_id)
    run_id = str(payload.get("run_id") or "")
    parent_run_id_value = payload.get("parent_run_id")
    parent_run_id = str(parent_run_id_value) if parent_run_id_value else None
    inbound_state = payload.get("state")

    _debug(
        "request.parsed",
        thread_id=thread_id,
        run_id=run_id,
        parent_run_id=parent_run_id,
        prompt=prompt,
        state=compact_state_dump(state),
        state_source="session_cache",
        ignored_browser_state=isinstance(inbound_state, dict) and bool(inbound_state),
    )
    session_cache.record_turn(thread_id, run_id, parent_run_id, state.conversation_stage, prompt)
    started_event = {"type": "RUN_STARTED"}
    _debug("sse.send", event=started_event)
    yield _sse(started_event)
    assistant_text_parts: list[str] = []
    current_state = state
    async for event in _run_adk_turn(prompt, state, thread_id, run_id):
        if event.get("type") == "TEXT_MESSAGE_CONTENT" and isinstance(event.get("delta"), str):
            assistant_text_parts.append(event["delta"])
        if event.get("type") == "STATE_SNAPSHOT" and isinstance(event.get("snapshot"), dict):
            try:
                current_state = FlightUiState.model_validate(event["snapshot"])
                session_cache.set_workflow_state(thread_id, current_state)
            except ValidationError as exc:
                _debug("state.persist.skipped", error_type=type(exc).__name__, error=str(exc), snapshot=event.get("snapshot"))
        _debug("sse.send", event=event)
        yield _sse(event)
        if event.get("type") == "CUSTOM" and event.get("name") == "a2ui.messages":
            followup_event = await _generate_followup_questions_event(
                prompt=prompt,
                assistant_text="".join(assistant_text_parts).strip(),
                state=current_state,
                a2ui_value=event.get("value"),
                thread_id=thread_id,
                run_id=run_id,
            )
            if followup_event is not None:
                _debug("sse.send", event=followup_event)
                yield _sse(followup_event)
    finished_event = {"type": "RUN_FINISHED"}
    _debug("sse.send", event=finished_event)
    yield _sse(finished_event)


app = FastAPI(title="Declarative Flight Backend")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/agents/flight")
async def run_flight_agent(request: Request) -> StreamingResponse:
    payload = await request.json()
    _debug(
        "request.received",
        path=str(request.url.path),
        client=getattr(request.client, "host", None),
        payload=payload if isinstance(payload, dict) else {"non_dict_payload": type(payload).__name__},
    )
    return StreamingResponse(
        _agent_event_stream(payload if isinstance(payload, dict) else {}),
        media_type="text/event-stream",
    )


@app.get("/healthz")
async def healthz() -> dict[str, Any]:
    return {"status": "ok"}


@app.get("/runtime/status")
async def runtime_status() -> dict[str, Any]:
    return {
        "llm_enabled": settings.llm_enabled,
        "agent_demo_mode": settings.agent_demo_mode,
        "adk_model": settings.adk_model,
        "model_provider": settings.model_provider,
        "adk_live_enabled": settings.llm_enabled and adk_runner is not None,
        "question_agent_live_enabled": settings.llm_enabled and question_runner is not None,
        "router_agent_live_enabled": settings.llm_enabled and router_runner is not None,
        "followup_agent_live_enabled": settings.llm_enabled and followup_runner is not None,
        "app_name": settings.app_name,
        "llm_eval_mode": settings.llm_eval_mode,
        "allow_fallback_model": settings.allow_fallback_model,
        "followup_turn_timeout_seconds": settings.followup_turn_timeout_seconds,
        "search_phase_delay_ms": settings.search_phase_delay_ms,
        "cache_backend": session_cache.backend_name,
        "redis_url": settings.redis_url,
        "require_redis": settings.require_redis,
        "cache": session_cache.diagnostics(),
    }


@app.get("/runtime/cache")
async def runtime_cache_sessions() -> dict[str, Any]:
    return session_cache.diagnostics()


@app.post("/runtime/cache/probe")
async def runtime_cache_probe() -> dict[str, Any]:
    return {
        "probe": session_cache.probe_write(),
        "cache": session_cache.diagnostics(),
    }


@app.get("/runtime/cache/probe")
async def runtime_cache_probe_from_browser() -> dict[str, Any]:
    return {
        "probe": session_cache.probe_write(),
        "cache": session_cache.diagnostics(),
    }


@app.get("/runtime/cache/{session_id}")
async def runtime_cache_snapshot(session_id: str) -> dict[str, Any]:
    return {
        "backend": session_cache.backend_name,
        "key": f"flight-session:{session_id}",
        "value": session_cache.snapshot(session_id),
    }


@app.get("/runtime/cache/{session_id}/summary")
async def runtime_cache_summary(session_id: str) -> dict[str, Any]:
    return session_cache.summary(session_id)


@app.get("/runtime/evaluation-prompts")
async def runtime_evaluation_prompts() -> dict[str, Any]:
    return {
        "mode": settings.llm_eval_mode,
        "prompts": LLM_EVALUATION_PROMPTS,
    }
