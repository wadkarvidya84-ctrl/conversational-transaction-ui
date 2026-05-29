import unittest
import os
import asyncio

os.environ["REQUIRE_REDIS"] = "false"

from app.agents.adk_workflow import FlightAdvisoryRuntime
from app.a2ui_models import FollowUpQuestion
from app.main import (
    BOOTSTRAP_WELCOME_PROMPT,
    RouterIntent,
    RouterTarget,
    _classify_router_intent,
    _router_decision_from_text,
    _curated_followup_questions,
    _emit_generic_answer_payload,
    _emit_side_question_payload,
    _fallback_followups_for_state,
    _followup_questions_from_text,
    _followup_questions_event,
    _usable_followup_questions,
    _deterministic_side_question_answer,
    _run_adk_turn,
    _run_deterministic_turn,
    booking_actions,
)
from app.models import FlightSearchRequest, FlightUiState
from app.services.flight_service import FlightService
from app.session_cache import FlightSessionCache
from app.settings import AppSettings
from app.skills.flight_booking_skill import FlightBookingSkill, compact_state_dump
from app.tools.flight_domain_tools import FlightDomainTools


class LocalToolContext:
    def __init__(self) -> None:
        self.state = {
            "cache_session_id": "test-error-surface",
            "flight_ui_state": compact_state_dump(FlightUiState()),
        }


class ErrorSurfaceTests(unittest.TestCase):
    def test_router_sends_active_side_question_to_question_agent(self) -> None:
        state = FlightUiState(conversation_stage="showing_options", latest_result_ids=["AUR-701"])

        decision = _classify_router_intent("Can you explain me policies in detail.", state)

        self.assertEqual(decision.target, RouterTarget.QUESTION_AGENT)
        self.assertEqual(decision.intent, RouterIntent.SIDE_QUESTION)
        self.assertTrue(decision.preserve_surface)

    def test_router_keeps_workflow_actions_in_flight_agent(self) -> None:
        state = FlightUiState(conversation_stage="showing_options", latest_result_ids=["AUR-701"])

        action_decision = _classify_router_intent('Choose offer {"offer_id":"AUR-701","passengers":1}', state)
        route_decision = _classify_router_intent("Find me a flight from New York to Paris", state)

        self.assertEqual(action_decision.target, RouterTarget.FLIGHT_WORKFLOW_AGENT)
        self.assertEqual(action_decision.intent, RouterIntent.WORKFLOW_ACTION)
        self.assertEqual(route_decision.target, RouterTarget.FLIGHT_WORKFLOW_AGENT)
        self.assertEqual(route_decision.intent, RouterIntent.NEW_FLIGHT_SEARCH)

    def test_router_sends_unmatched_non_workflow_question_to_question_agent(self) -> None:
        decision = _classify_router_intent("Can you compare refund policies?", FlightUiState())

        self.assertEqual(decision.target, RouterTarget.QUESTION_AGENT)
        self.assertEqual(decision.intent, RouterIntent.GENERAL_QUESTION)
        self.assertFalse(decision.preserve_surface)

    def test_router_agent_json_decision_is_validated(self) -> None:
        state = FlightUiState(conversation_stage="showing_options", latest_result_ids=["AUR-701"])
        decision = _router_decision_from_text(
            """
            ```json
            {
              "target": "flight_workflow_agent",
              "intent": "workflow_continuation",
              "skill_name": "flight-offers",
              "preserve_surface": false,
              "confidence": 0.82,
              "reason": "user is choosing among visible offers"
            }
            ```
            """,
            state,
        )

        self.assertIsNotNone(decision)
        self.assertEqual(decision.target, RouterTarget.FLIGHT_WORKFLOW_AGENT)  # type: ignore[union-attr]
        self.assertEqual(decision.intent, RouterIntent.WORKFLOW_CONTINUATION)  # type: ignore[union-attr]
        self.assertEqual(decision.skill_name, "flight-offers")  # type: ignore[union-attr]
        self.assertEqual(decision.source, "router_agent")  # type: ignore[union-attr]

    def test_router_agent_side_question_preserves_active_surface(self) -> None:
        state = FlightUiState(conversation_stage="checkout", selected_offer_id="AUR-701")
        decision = _router_decision_from_text(
            '{"target":"question_agent","intent":"general_question","skill_name":null,'
            '"preserve_surface":false,"confidence":0.75,"reason":"policy question"}',
            state,
        )

        self.assertIsNotNone(decision)
        self.assertEqual(decision.target, RouterTarget.QUESTION_AGENT)  # type: ignore[union-attr]
        self.assertEqual(decision.intent, RouterIntent.SIDE_QUESTION)  # type: ignore[union-attr]
        self.assertTrue(decision.preserve_surface)  # type: ignore[union-attr]

    def test_invalid_offer_returns_a2ui_error_surface(self) -> None:
        result = booking_actions.choose_offer("UNKNOWN-OFFER", LocalToolContext())  # type: ignore[arg-type]

        self.assertEqual(result["kind"], "flight_ui_update")
        self.assertEqual(
            result["assistant_text"],
            "The selected offer could not be quoted with the expected contract.",
        )

        components = result["a2ui_messages"][-1]["updateComponents"]["components"]
        component_ids = {component["id"] for component in components}

        self.assertIn("error_card", component_ids)
        self.assertIn("error_title", component_ids)
        self.assertEqual(result["state"]["advisory"], result["assistant_text"])

    def test_generic_answer_fallback_uses_basic_a2ui_components(self) -> None:
        events = _emit_generic_answer_payload(
            "Paris travel ideas\n- Visit the Louvre\n- Walk through Le Marais\nBook timed tickets for popular museums.",
            FlightUiState(),
        )

        self.assertEqual(events[0]["type"], "TEXT_MESSAGE_CONTENT")
        self.assertEqual(events[1]["type"], "TEXT_MESSAGE_END")
        self.assertEqual(events[2]["type"], "STATE_SNAPSHOT")
        self.assertEqual(events[3]["type"], "CUSTOM")
        self.assertEqual(events[3]["name"], "a2ui.messages")

        messages = events[3]["value"]["messages"]
        components = messages[-1]["updateComponents"]["components"]
        component_types = {component["component"] for component in components}

        self.assertLessEqual(component_types, {"Card", "Column", "Text", "List"})
        self.assertIn("generic_answer_card", {component["id"] for component in components})

    def test_side_question_preserves_active_transaction_surface(self) -> None:
        state = FlightUiState(conversation_stage="showing_options", latest_result_ids=["AUR-701"])
        events = _emit_side_question_payload("A layover is time between connecting flights.", state)

        self.assertEqual([event["type"] for event in events], ["TEXT_MESSAGE_CONTENT", "TEXT_MESSAGE_END", "STATE_SNAPSHOT", "CUSTOM"])
        self.assertEqual(events[2]["snapshot"]["conversation_stage"], "showing_options")
        self.assertEqual(events[3]["name"], "a2ui.messages")

        components = events[3]["value"]["messages"][-1]["updateComponents"]["components"]
        component_ids = {component["id"] for component in components}
        self.assertIn("generic_answer_card", component_ids)
        self.assertIn("generic_answer_action", component_ids)
        action = next(component for component in components if component["id"] == "generic_answer_action")
        self.assertEqual(action["action"]["event"]["name"], "continue_booking")
        self.assertEqual(action["action"]["event"]["context"]["stage"], "showing_options")

    def test_followup_questions_are_sent_as_separate_custom_event(self) -> None:
        state = FlightUiState(conversation_stage="checkout")
        questions = _fallback_followups_for_state(state)
        event = _followup_questions_event(state, questions, source="fallback")

        self.assertIsNotNone(event)
        self.assertEqual(event["type"], "CUSTOM")  # type: ignore[index]
        self.assertEqual(event["name"], "followup.questions")  # type: ignore[index]
        self.assertEqual(len(event["value"]["questions"]), 2)  # type: ignore[index]
        self.assertEqual(event["value"]["source"], "fallback")  # type: ignore[index]

    def test_redundant_followup_questions_are_rejected(self) -> None:
        state = FlightUiState(conversation_stage="collecting_details")
        questions = [
            FollowUpQuestion(label="Departure date", prompt="What departure date do you want?"),
            FollowUpQuestion(label="Travelers", prompt="How many passengers are traveling?"),
        ]

        self.assertIsNone(_usable_followup_questions(questions, state))
        fallback_questions = _fallback_followups_for_state(state)
        joined = " ".join(f"{question.label} {question.prompt}".lower() for question in fallback_questions)
        self.assertNotIn("departure date", joined)
        self.assertNotIn("passenger", joined)

    def test_followup_questions_are_curated_to_stage_safe_complete_questions(self) -> None:
        state = FlightUiState(conversation_stage="collecting_details")
        generated = [
            FollowUpQuestion(label="Bags?", prompt="Do these flights include baggage?"),
            FollowUpQuestion(label="Departure date", prompt="What departure date do you want?"),
        ]

        questions = _curated_followup_questions(generated, state)

        self.assertEqual(len(questions), 2)
        self.assertEqual(questions[0].prompt, "How do baggage rules usually work before I choose a fare?")
        prompts = " ".join(question.prompt.lower() for question in questions)
        self.assertNotIn("departure date", prompts)
        self.assertNotIn("passenger", prompts)

    def test_followup_question_prompt_has_hard_length_limit(self) -> None:
        long_prompt = (
            "Can you explain every possible baggage restriction, refund condition, cancellation scenario, "
            "service fee edge case, and fare rule that may apply before I continue?"
        )

        questions = _followup_questions_from_text(
            f'{{"questions":[{{"label":"Too long","prompt":"{long_prompt}"}},'
            '{"label":"Bags","prompt":"Are bags included?"}]}'
        )

        self.assertIsNone(questions)

    def test_deterministic_side_question_does_not_show_welcome(self) -> None:
        state = FlightUiState(conversation_stage="showing_options", latest_result_ids=["AUR-701"])
        events = asyncio.run(_run_deterministic_turn("Can you explain me policies in detail.", state, "test-side-question"))

        self.assertEqual([event["type"] for event in events], ["TEXT_MESSAGE_CONTENT", "TEXT_MESSAGE_END", "STATE_SNAPSHOT", "CUSTOM"])
        self.assertIn("policies", events[0]["delta"])
        self.assertEqual(events[2]["snapshot"]["conversation_stage"], "showing_options")

    def test_question_fallback_does_not_echo_failed_route_query(self) -> None:
        text = _deterministic_side_question_answer(
            "I am looking for flght from new york to paris",
            FlightUiState(),
        )

        self.assertNotIn("flght", text)
        self.assertNotIn("Ready when you are", text)

    def test_service_fee_question_fallback_answers_fee_instead_of_stage_only(self) -> None:
        text = _deterministic_side_question_answer(
            "Explain me the service fees",
            FlightUiState(conversation_stage="checkout"),
        )

        self.assertIn("service fee", text.lower())
        self.assertIn("$24", text)
        self.assertNotEqual(text, "Checkout is still open.")

    def test_baggage_followup_fallback_answers_instead_of_stage_only(self) -> None:
        text = _deterministic_side_question_answer(
            "How do baggage rules usually work for these flights?",
            FlightUiState(conversation_stage="collecting_details"),
        )

        self.assertIn("Baggage rules", text)
        self.assertIn("carry-on", text)
        self.assertNotEqual(text, "The trip details form is still open.")

    def test_compare_followup_fallback_answers_visible_options(self) -> None:
        service = FlightService()
        offers = service.search(
            FlightSearchRequest(
                origin="JFK",
                destination="CDG",
                departure_date="2026-04-22",
                passengers=1,
            )
        )
        session_cache_id = "test-compare-followup"
        from app.main import session_cache

        session_cache.set_search_results(session_cache_id, offers)
        text = _deterministic_side_question_answer(
            "Can you compare the tradeoffs across the visible flight options?",
            FlightUiState(conversation_stage="showing_options"),
            session_cache_id,
        )

        self.assertIn("tradeoff", text.lower())
        self.assertIn("lowest visible fare", text)
        self.assertNotEqual(text, "The flight options are still open.")

    def test_bootstrap_prompt_returns_welcome_card_without_cached_workflow(self) -> None:
        async def collect_events() -> list[dict]:
            events: list[dict] = []
            state = FlightUiState()
            async for event in _run_adk_turn(BOOTSTRAP_WELCOME_PROMPT, state, "test-bootstrap", "run-bootstrap"):
                events.append(event)
            return events

        events = asyncio.run(collect_events())

        self.assertEqual(events[0]["type"], "TEXT_MESSAGE_CONTENT")
        self.assertEqual(events[2]["type"], "STATE_SNAPSHOT")
        self.assertEqual(events[3]["type"], "CUSTOM")

        components = events[3]["value"]["messages"][-1]["updateComponents"]["components"]
        self.assertIn("welcome_prompt_card", {component["id"] for component in components})


class LightweightStateCacheTests(unittest.IsolatedAsyncioTestCase):
    async def test_search_keeps_full_offers_in_cache_not_agui_state(self) -> None:
        settings = AppSettings(
            app_name="test",
            llm_provider="",
            adk_model="",
            debug_logging=False,
            google_api_key_present=False,
            openai_api_key_present=False,
            allow_fallback_model=True,
            llm_turn_timeout_seconds=1,
            followup_turn_timeout_seconds=1,
            llm_eval_mode="test",
            search_phase_delay_ms=0,
            redis_url="redis://localhost:0/0",
            redis_ttl_seconds=60,
            require_redis=False,
        )
        service = FlightService()
        cache = FlightSessionCache(settings)
        cache._redis = None  # type: ignore[attr-defined]
        skill = FlightBookingSkill(
            domain_tools=FlightDomainTools(service=service),
            advisory_runtime=FlightAdvisoryRuntime(service=service, settings=settings),
            session_cache=cache,
            settings=settings,
        )
        context = LocalToolContext()
        context.state["cache_session_id"] = "test-lightweight-state"

        result = await skill.submit_trip_details(
            origin="JFK",
            destination="CDG",
            departure_date="2026-04-22",
            passengers=2,
            tool_context=context,  # type: ignore[arg-type]
            origin_label="New York",
            destination_label="Paris",
        )

        self.assertEqual(result["kind"], "flight_ui_update")
        self.assertEqual(result["state"]["latest_result_ids"], ["AUR-701", "LUM-712", "AUR-725", "LUM-744"])
        self.assertNotIn("latest_results", result["state"])
        self.assertNotIn("latest_quote", result["state"])
        self.assertNotIn("latest_hold", result["state"])
        self.assertEqual(len(cache.get_search_results("test-lightweight-state")), 4)
        cached_state = cache.get_workflow_state("test-lightweight-state")
        self.assertIsNotNone(cached_state)
        self.assertEqual(cached_state.conversation_stage, "showing_options")  # type: ignore[union-attr]

        cached_payload = cache.snapshot("test-lightweight-state")
        self.assertIn("workflow_state", cached_payload)
        self.assertNotIn("latest_results", cached_payload["workflow_state"])
        self.assertNotIn("latest_quote", cached_payload["workflow_state"])
        self.assertNotIn("cart", cached_payload["workflow_state"])

        continued_result = skill.continue_booking(context)  # type: ignore[arg-type]
        self.assertEqual(continued_result["kind"], "flight_ui_update")
        continued_components = continued_result["a2ui_messages"][-1]["updateComponents"]["components"]
        self.assertIn("offer_list", {component["id"] for component in continued_components})

        quote_result = skill.choose_offer("AUR-701", context, passengers=2)  # type: ignore[arg-type]
        self.assertEqual(quote_result["kind"], "flight_ui_update")
        cart = cache.get_cart("test-lightweight-state")
        self.assertIsNotNone(cart)
        self.assertEqual(cart.selected_offer_id, "AUR-701")  # type: ignore[union-attr]
        self.assertEqual(cart.quote.offer.offer_id, "AUR-701")  # type: ignore[union-attr]
        self.assertEqual(quote_result["state"]["selected_offer_id"], "AUR-701")
        self.assertNotIn("latest_quote", quote_result["state"])
        self.assertNotIn("cart", quote_result["state"])
        cached_state = cache.get_workflow_state("test-lightweight-state")
        self.assertIsNotNone(cached_state)
        self.assertEqual(cached_state.conversation_stage, "checkout")  # type: ignore[union-attr]
        self.assertEqual(cached_state.selected_offer_id, "AUR-701")  # type: ignore[union-attr]

        checkout_continue_result = skill.continue_booking(context)  # type: ignore[arg-type]
        self.assertEqual(checkout_continue_result["kind"], "flight_ui_update")
        checkout_components = checkout_continue_result["a2ui_messages"][-1]["updateComponents"]["components"]
        self.assertIn("checkout_summary_card", {component["id"] for component in checkout_components})

        hold_result = skill.checkout_offer("AUR-701", context, passengers=2)  # type: ignore[arg-type]
        self.assertEqual(hold_result["kind"], "flight_ui_update")
        self.assertIsNone(cache.get_cart("test-lightweight-state"))
        self.assertIsNotNone(cache.get_hold("test-lightweight-state"))
        cached_state = cache.get_workflow_state("test-lightweight-state")
        self.assertIsNotNone(cached_state)
        self.assertEqual(cached_state.conversation_stage, "confirmed")  # type: ignore[union-attr]


if __name__ == "__main__":
    unittest.main()
