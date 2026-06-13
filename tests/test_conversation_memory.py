from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from src.agents.callbacks.conversation_memory import (
    ConversationUnitMemoryState,
    ConversationUnitSnapshot,
    build_listing_reference_query_context,
    build_updated_conversation_unit_memory,
    find_candidate_for_listing_reference,
    get_query_memory_reuse_state_key,
    resolve_unit_execution_inputs,
)
from src.agents.callbacks.orchestration_state import build_unit_responses_from_state
from src.agents.chatbot_qa_agent import ChatbotQAAgent
from src.agents.property_detail_agent.property_detail_query import PropertyDetailAgent as PropertyDetailQueryAgent
from src.agents.property_detail_agent.property_detail_response import PropertyDetailResponseAgent
from src.agents.structured_outputs.chatbot_qa import ChatbotQAUnitResponse
from src.agents.structured_outputs.intent_routing_agent import (
    IntentRoutingOutput,
    IntentRoutingUnit,
    InteractionMode,
    PrimaryIntent,
)
from src.agents.structured_outputs.property_detail_agent import PropertyDetailQueryPlan
from src.constants import (
    CONVERSATION_UNIT_MEMORY_STATE_KEY,
    PROPERTY_DETAIL_ATTACHMENTS_STATE_KEY,
    PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY,
    PROPERTY_DETAIL_QUERY_MODEL_NAME,
    PROPERTY_DETAIL_QUERY_PLAN_STATE_KEY,
    PROPERTY_DETAIL_RESPONSE_STATE_KEY,
)


def _build_property_routing_unit(
    interaction_mode: InteractionMode,
    *,
    normalized_user_query: str = "Kiểm tra căn Midtown đang được nhắc tới.",
    reasoning_brief: str = "Property detail follow-up.",
) -> IntentRoutingUnit:
    return IntentRoutingUnit(
        primary_intent=PrimaryIntent.PROPERTY_DETAIL,
        interaction_mode=interaction_mode,
        normalized_user_query=normalized_user_query,
        reasoning_brief=reasoning_brief,
    )


def _build_property_snapshot(
    *,
    interaction_mode: InteractionMode = InteractionMode.STANDALONE_QUERY,
    process_result: dict | None = None,
    assistant_response: str | None = "Đây là thông tin căn Midtown.",
    updated_at: str | None = None,
) -> ConversationUnitSnapshot:
    return ConversationUnitSnapshot(
        primary_intent=PrimaryIntent.PROPERTY_DETAIL,
        routing_unit=_build_property_routing_unit(interaction_mode),
        normalized_user_query="Kiểm tra căn Midtown đang được nhắc tới.",
        query_plan={"semantic_query": "Midtown", "filters": {}, "clarification_question": None},
        process_result=process_result,
        assistant_response=assistant_response,
        extra_data={"attachments": [{"url": "https://example.com/midtown.jpg"}]},
        updated_at=updated_at or datetime.now(UTC).isoformat(),
    )


def test_build_updated_conversation_unit_memory_preserves_other_intents():
    existing_memory = ConversationUnitMemoryState(
        snapshots={
            PrimaryIntent.MARKET_INSIGHT.value: ConversationUnitSnapshot(
                primary_intent=PrimaryIntent.MARKET_INSIGHT,
                routing_unit=IntentRoutingUnit(
                    primary_intent=PrimaryIntent.MARKET_INSIGHT,
                    interaction_mode=InteractionMode.STANDALONE_QUERY,
                    normalized_user_query="Giá căn hộ Quận 1",
                    reasoning_brief="Market insight.",
                ),
                normalized_user_query="Giá căn hộ Quận 1",
                query_plan={"semantic_query": "Quận 1"},
                process_result={"semantic_resolution": {"semantic_query": "Quận 1", "candidates": []}},
                assistant_response="Giá Quận 1 đang ở mức cao.",
                extra_data={},
                updated_at="2026-04-07T00:00:00+00:00",
            )
        }
    )
    unit_response = ChatbotQAUnitResponse(
        unit_index=0,
        routing_unit=_build_property_routing_unit(InteractionMode.STANDALONE_QUERY),
        assistant_response="Đây là thông tin căn Midtown.",
    )
    state = {
        CONVERSATION_UNIT_MEMORY_STATE_KEY: existing_memory.model_dump(mode="json"),
        PROPERTY_DETAIL_QUERY_PLAN_STATE_KEY: {
            "semantic_query": "Midtown",
            "filters": {},
            "clarification_question": None,
        },
        PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY: {
            "semantic_resolution": {
                "semantic_query": "Midtown",
                "filters": {},
                "candidates": [],
            },
            "additional_data": [
                {
                    "image": "https://example.com/midtown.jpg",
                }
            ],
        },
        PROPERTY_DETAIL_ATTACHMENTS_STATE_KEY: [
            {
                "url": "https://example.com/midtown.jpg",
                "file_name": "midtown.jpg",
            }
        ],
    }

    updated_memory = build_updated_conversation_unit_memory(state, [unit_response])

    assert set(updated_memory.snapshots) == {
        PrimaryIntent.MARKET_INSIGHT.value,
        PrimaryIntent.PROPERTY_DETAIL.value,
    }
    assert updated_memory.get_snapshot(PrimaryIntent.PROPERTY_DETAIL) is not None
    assert updated_memory.get_snapshot(PrimaryIntent.PROPERTY_DETAIL).process_result == state[
        PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY
    ]


def test_build_updated_conversation_unit_memory_persists_selection_reference_map():
    unit_response = ChatbotQAUnitResponse(
        unit_index=0,
        routing_unit=_build_property_routing_unit(InteractionMode.STANDALONE_QUERY),
        assistant_response="Đây là shortlist căn Midtown.",
    )
    state = {
        PROPERTY_DETAIL_QUERY_PLAN_STATE_KEY: {
            "semantic_query": "Midtown",
            "filters": {},
            "clarification_question": None,
        },
        PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY: {
            "semantic_resolution": {
                "semantic_query": "Midtown",
                "filters": {},
                "candidates": [
                    {
                        "id": 101,
                        "subject": "Căn hộ Midtown số 1",
                    },
                    {
                        "id": 202,
                        "subject": "Căn hộ Midtown số 2",
                    },
                ],
            },
            "additional_data": [],
        },
    }

    updated_memory = build_updated_conversation_unit_memory(state, [unit_response])

    selection_map = updated_memory.get_snapshot(PrimaryIntent.PROPERTY_DETAIL).extra_data["selection_reference_map"]
    assert selection_map["by_ordinal"]["1"]["reference_listing_id"] == "101"
    assert selection_map["by_ordinal"]["2"]["reference_listing_id"] == "202"
    assert selection_map["default_reference"] is None


def test_resolve_unit_execution_inputs_does_not_skip_query_for_contextual_followup():
    snapshot = _build_property_snapshot(
        interaction_mode=InteractionMode.CONTEXTUAL_FOLLOWUP,
        process_result={
            "semantic_resolution": {
                "semantic_query": "Midtown",
                "filters": {},
                "candidates": [],
            },
            "additional_data": [],
        },
    )
    state = {
        CONVERSATION_UNIT_MEMORY_STATE_KEY: ConversationUnitMemoryState(
            snapshots={PrimaryIntent.PROPERTY_DETAIL.value: snapshot}
        ).model_dump(mode="json")
    }

    execution_inputs = resolve_unit_execution_inputs(_build_property_routing_unit(InteractionMode.CONTEXTUAL_FOLLOWUP), state)

    assert execution_inputs.has_snapshot is True
    assert execution_inputs.should_skip_query is False
    assert execution_inputs.process_result is None


def test_resolve_unit_execution_inputs_does_not_reuse_pending_clarification_snapshot():
    snapshot = _build_property_snapshot(
        interaction_mode=InteractionMode.CONTEXTUAL_FOLLOWUP,
        process_result={
            "semantic_resolution": {
                "semantic_query": "Midtown",
                "filters": {},
                "clarification_question": "Bạn muốn căn nào trong Midtown?",
                "candidates": [],
            },
            "additional_data": [],
        },
    )
    state = {
        CONVERSATION_UNIT_MEMORY_STATE_KEY: ConversationUnitMemoryState(
            snapshots={PrimaryIntent.PROPERTY_DETAIL.value: snapshot}
        ).model_dump(mode="json")
    }

    execution_inputs = resolve_unit_execution_inputs(
        _build_property_routing_unit(InteractionMode.CONTEXTUAL_FOLLOWUP),
        state,
    )

    assert execution_inputs.has_snapshot is True
    assert execution_inputs.should_skip_query is False
    assert execution_inputs.process_result is None
    assert execution_inputs.assistant_response is None


def test_resolve_unit_execution_inputs_does_not_skip_direct_answer_without_grounded_process_result():
    snapshot = _build_property_snapshot(
        interaction_mode=InteractionMode.DIRECT_ANSWER,
        process_result=None,
        assistant_response="Mình nhắc lại: căn Midtown đang khoảng 8 tỷ.",
    )
    state = {
        CONVERSATION_UNIT_MEMORY_STATE_KEY: ConversationUnitMemoryState(
            snapshots={PrimaryIntent.PROPERTY_DETAIL.value: snapshot}
        ).model_dump(mode="json")
    }

    execution_inputs = resolve_unit_execution_inputs(_build_property_routing_unit(InteractionMode.DIRECT_ANSWER), state)

    assert execution_inputs.has_snapshot is True
    assert execution_inputs.should_skip_query is False
    assert execution_inputs.process_result is None
    assert execution_inputs.assistant_response == "Mình nhắc lại: căn Midtown đang khoảng 8 tỷ."


def test_resolve_unit_execution_inputs_reuses_grounded_process_result_for_direct_answer():
    snapshot = _build_property_snapshot(
        interaction_mode=InteractionMode.DIRECT_ANSWER,
        process_result={
            "semantic_resolution": {
                "semantic_query": "Midtown",
                "filters": {},
                "candidates": [
                    {
                        "id": 101,
                        "subject": "Căn số 1",
                    }
                ],
            },
            "additional_data": [],
        },
        assistant_response="Mình nhắc lại: căn Midtown đang khoảng 8 tỷ.",
    )
    state = {
        CONVERSATION_UNIT_MEMORY_STATE_KEY: ConversationUnitMemoryState(
            snapshots={PrimaryIntent.PROPERTY_DETAIL.value: snapshot}
        ).model_dump(mode="json")
    }

    execution_inputs = resolve_unit_execution_inputs(_build_property_routing_unit(InteractionMode.DIRECT_ANSWER), state)

    assert execution_inputs.has_snapshot is True
    assert execution_inputs.should_skip_query is True
    assert execution_inputs.process_result == snapshot.process_result


def test_resolve_unit_execution_inputs_does_not_skip_direct_answer_for_stale_snapshot():
    snapshot = _build_property_snapshot(
        interaction_mode=InteractionMode.DIRECT_ANSWER,
        process_result={
            "semantic_resolution": {
                "semantic_query": "Midtown",
                "filters": {},
                "candidates": [
                    {
                        "id": 101,
                        "subject": "Căn số 1",
                    }
                ],
            },
            "additional_data": [],
        },
        assistant_response="Mình nhắc lại: căn Midtown đang khoảng 8 tỷ.",
        updated_at="2020-01-01T00:00:00+00:00",
    )
    state = {
        CONVERSATION_UNIT_MEMORY_STATE_KEY: ConversationUnitMemoryState(
            snapshots={PrimaryIntent.PROPERTY_DETAIL.value: snapshot}
        ).model_dump(mode="json")
    }

    execution_inputs = resolve_unit_execution_inputs(_build_property_routing_unit(InteractionMode.DIRECT_ANSWER), state)

    assert execution_inputs.has_snapshot is True
    assert execution_inputs.should_skip_query is False
    assert execution_inputs.process_result is None


def test_property_detail_query_before_agent_keeps_fresh_query_for_contextual_followup():
    process_result = {
        "semantic_resolution": {
            "semantic_query": "Midtown",
            "filters": {},
            "candidates": [],
        },
        "additional_data": [],
    }
    snapshot = _build_property_snapshot(
        interaction_mode=InteractionMode.CONTEXTUAL_FOLLOWUP,
        process_result=process_result,
    )
    reuse_state_key = get_query_memory_reuse_state_key(PrimaryIntent.PROPERTY_DETAIL)
    assert reuse_state_key is not None
    agent = PropertyDetailQueryAgent(enable_exact_caching=False, enable_tracing=False)
    callback_context = SimpleNamespace(
        state={
            "intent_routing": IntentRoutingOutput(
                routing_units=[_build_property_routing_unit(InteractionMode.CONTEXTUAL_FOLLOWUP)]
            ).model_dump(mode="json"),
            CONVERSATION_UNIT_MEMORY_STATE_KEY: ConversationUnitMemoryState(
                snapshots={PrimaryIntent.PROPERTY_DETAIL.value: snapshot}
            ).model_dump(mode="json"),
            reuse_state_key: True,
        },
    )
    response = agent._before_agent_callback(callback_context)

    assert response is None
    assert callback_context.state[reuse_state_key] is False
    assert PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY not in callback_context.state
    assert PROPERTY_DETAIL_QUERY_PLAN_STATE_KEY not in callback_context.state


def test_property_detail_query_after_model_does_not_short_circuit_from_stale_reuse_flag():
    reuse_state_key = get_query_memory_reuse_state_key(PrimaryIntent.PROPERTY_DETAIL)
    assert reuse_state_key is not None

    agent = PropertyDetailQueryAgent(enable_exact_caching=False, enable_tracing=False)
    callback_context = SimpleNamespace(
        state={reuse_state_key: True},
        skip_model=False,
    )
    llm_response = SimpleNamespace(
        partial=False,
        content=SimpleNamespace(parts=[]),
    )

    agent._after_model_callback(callback_context, llm_response)

    assert callback_context.state[reuse_state_key] is False
    assert callback_context.state[PROPERTY_DETAIL_ATTACHMENTS_STATE_KEY] == []
    assert PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY in callback_context.state
    assert (
        callback_context.state[PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY]["semantic_resolution"]["semantic_query"]
        == "property_detail_clarification_required"
    )


def test_build_listing_reference_query_context_exposes_recent_shortlists_without_resolving_prose():
    buyer_snapshot = ConversationUnitSnapshot(
        primary_intent=PrimaryIntent.BUYER_MATCHING,
        routing_unit=IntentRoutingUnit(
            primary_intent=PrimaryIntent.BUYER_MATCHING,
            interaction_mode=InteractionMode.STANDALONE_QUERY,
            normalized_user_query="Gợi ý shortlist buyer matching",
            reasoning_brief="Buyer matching shortlist.",
        ),
        normalized_user_query="Gợi ý shortlist buyer matching",
        query_plan={"semantic_query": "Midtown", "filters": {}, "clarification_question": None},
        process_result={
            "semantic_resolution": {
                "semantic_query": "Midtown",
                "filters": {},
                "candidates": [
                    {
                        "id": 101,
                        "subject": "Căn số 1",
                    },
                    {
                        "id": 202,
                        "subject": "Căn số 2",
                    },
                ],
            },
            "additional_data": [],
        },
        assistant_response="Mình gợi ý 2 căn phù hợp.",
        extra_data={
            "selection_reference_map": {
                "by_ordinal": {
                    "1": {
                        "reference_listing_id": 101,
                    },
                    "2": {
                        "reference_listing_id": 202,
                    },
                },
                "default_reference": None,
            }
        },
        updated_at=datetime.now(UTC).isoformat(),
    )
    state = {
        CONVERSATION_UNIT_MEMORY_STATE_KEY: ConversationUnitMemoryState(
            snapshots={PrimaryIntent.BUYER_MATCHING.value: buyer_snapshot}
        ).model_dump(mode="json")
    }

    context = build_listing_reference_query_context(
        state,
        primary_intent=PrimaryIntent.PROPERTY_DETAIL,
    )

    shortlist_context = context["shortlist_contexts"][0]
    assert shortlist_context["primary_intent"] == PrimaryIntent.BUYER_MATCHING.value
    assert shortlist_context["selection_reference_map"]["by_ordinal"]["2"]["reference_listing_id"] == "202"
    assert shortlist_context["candidates"][1]["id"] == 202


def test_find_candidate_for_listing_reference_prefers_more_recent_snapshot_over_intent_preference():
    now = datetime.now(UTC)
    property_snapshot = ConversationUnitSnapshot(
        primary_intent=PrimaryIntent.PROPERTY_DETAIL,
        routing_unit=IntentRoutingUnit(
            primary_intent=PrimaryIntent.PROPERTY_DETAIL,
            interaction_mode=InteractionMode.DIRECT_ANSWER,
            normalized_user_query="Căn số 1",
            reasoning_brief="Property snapshot.",
        ),
        normalized_user_query="Căn số 1",
        query_plan={"semantic_query": "Midtown", "filters": {}, "clarification_question": None},
        process_result={
            "semantic_resolution": {
                "semantic_query": "Midtown",
                "filters": {},
                "candidates": [
                    {
                        "id": 101,
                        "subject": "Property snapshot cũ",
                    }
                ],
            },
            "additional_data": [],
        },
        assistant_response="Thông tin property cũ.",
        extra_data={},
        updated_at=(now - timedelta(days=1)).isoformat(),
    )
    buyer_snapshot = ConversationUnitSnapshot(
        primary_intent=PrimaryIntent.BUYER_MATCHING,
        routing_unit=IntentRoutingUnit(
            primary_intent=PrimaryIntent.BUYER_MATCHING,
            interaction_mode=InteractionMode.STANDALONE_QUERY,
            normalized_user_query="Shortlist mới",
            reasoning_brief="Buyer matching snapshot.",
        ),
        normalized_user_query="Shortlist mới",
        query_plan={"semantic_query": "Midtown", "filters": {}, "clarification_question": None},
        process_result={
            "semantic_resolution": {
                "semantic_query": "Midtown",
                "filters": {},
                "candidates": [
                    {
                        "id": 101,
                        "subject": "Buyer snapshot mới",
                    }
                ],
            },
            "additional_data": [],
        },
        assistant_response="Thông tin buyer mới.",
        extra_data={},
        updated_at=now.isoformat(),
    )
    state = {
        CONVERSATION_UNIT_MEMORY_STATE_KEY: ConversationUnitMemoryState(
            snapshots={
                PrimaryIntent.PROPERTY_DETAIL.value: property_snapshot,
                PrimaryIntent.BUYER_MATCHING.value: buyer_snapshot,
            }
        ).model_dump(mode="json")
    }

    candidate = find_candidate_for_listing_reference(
        state,
        listing_id=101,
        preferred_intent=PrimaryIntent.PROPERTY_DETAIL,
    )

    assert candidate is not None
    assert candidate["subject"] == "Buyer snapshot mới"


def test_build_unit_responses_from_state_skips_duplicate_intents():
    routing_output = IntentRoutingOutput(
        routing_units=[
            _build_property_routing_unit(InteractionMode.DIRECT_ANSWER),
            _build_property_routing_unit(
                InteractionMode.DIRECT_ANSWER,
                normalized_user_query="Nhắc lại căn số 2",
                reasoning_brief="Duplicate property intent.",
            ),
        ]
    )
    state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        PROPERTY_DETAIL_RESPONSE_STATE_KEY: "Đây là thông tin căn Midtown.",
    }

    unit_responses = build_unit_responses_from_state(state)

    assert len(unit_responses) == 1
    assert unit_responses[0].unit_index == 0
    assert unit_responses[0].assistant_response == "Đây là thông tin căn Midtown."


def test_property_detail_query_before_agent_still_short_circuits_direct_answer_from_grounded_snapshot():
    snapshot = _build_property_snapshot(
        interaction_mode=InteractionMode.DIRECT_ANSWER,
        process_result={
            "semantic_resolution": {
                "semantic_query": "Midtown",
                "filters": {},
                "candidates": [
                    {
                        "id": 101,
                        "subject": "Căn số 1",
                    },
                    {
                        "id": 202,
                        "subject": "Căn số 2",
                    },
                ],
            },
            "additional_data": [],
        },
    )
    agent = PropertyDetailQueryAgent(enable_exact_caching=False, enable_tracing=False)
    callback_context = SimpleNamespace(
        state={
            "intent_routing": IntentRoutingOutput(
                routing_units=[
                    _build_property_routing_unit(
                        InteractionMode.DIRECT_ANSWER,
                        normalized_user_query="Pháp lý căn số 1 ra sao?",
                    )
                ]
            ).model_dump(mode="json"),
            CONVERSATION_UNIT_MEMORY_STATE_KEY: ConversationUnitMemoryState(
                snapshots={PrimaryIntent.PROPERTY_DETAIL.value: snapshot}
            ).model_dump(mode="json"),
        },
    )
    response = agent._before_agent_callback(callback_context)

    assert response is not None
    assert response.parts
    assert callback_context.state[PROPERTY_DETAIL_QUERY_MODEL_NAME] == PropertyDetailQueryPlan.model_validate(
        snapshot.query_plan
    ).model_dump(mode="json", exclude_none=True)
    assert callback_context.state[PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY] == snapshot.process_result


def test_property_detail_response_before_agent_does_not_short_circuit_from_assistant_memory_only():
    snapshot = _build_property_snapshot(
        interaction_mode=InteractionMode.DIRECT_ANSWER,
        process_result=None,
        assistant_response="Mình nhắc lại: căn Midtown đang khoảng 8 tỷ.",
    )
    agent = PropertyDetailResponseAgent(enable_exact_caching=False, enable_tracing=False)
    callback_context = SimpleNamespace(
        state={
            "intent_routing": IntentRoutingOutput(
                routing_units=[_build_property_routing_unit(InteractionMode.DIRECT_ANSWER)]
            ).model_dump(mode="json"),
            CONVERSATION_UNIT_MEMORY_STATE_KEY: ConversationUnitMemoryState(
                snapshots={PrimaryIntent.PROPERTY_DETAIL.value: snapshot}
            ).model_dump(mode="json"),
        },
    )
    response = agent._before_agent_callback(callback_context)

    assert response is None
    assert callback_context.state[PROPERTY_DETAIL_RESPONSE_STATE_KEY] is None


@pytest.mark.anyio
async def test_persist_conversation_unit_memory_appends_state_delta(monkeypatch):
    state = {
        "intent_routing": IntentRoutingOutput(
            routing_units=[_build_property_routing_unit(InteractionMode.STANDALONE_QUERY)]
        ).model_dump(mode="json"),
        PROPERTY_DETAIL_QUERY_PLAN_STATE_KEY: {
            "semantic_query": "Midtown",
            "filters": {},
            "clarification_question": None,
        },
        PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY: {
            "semantic_resolution": {
                "semantic_query": "Midtown",
                "filters": {},
                "candidates": [],
            },
            "additional_data": [],
        },
        PROPERTY_DETAIL_RESPONSE_STATE_KEY: "Đây là thông tin căn Midtown.",
    }
    captured = {}
    agent = ChatbotQAAgent(enable_exact_caching=False, enable_tracing=False)

    async def fake_append_event_with_session_retry(session_service, *, app_name, user_id, session_id, event, max_attempts=3):
        del session_service, max_attempts
        captured["app_name"] = app_name
        captured["user_id"] = user_id
        captured["session_id"] = session_id
        captured["state_delta"] = event.actions.state_delta

    monkeypatch.setattr(
        "src.agents.chatbot_qa_agent.append_event_with_session_retry",
        fake_append_event_with_session_retry,
    )
    def fake_get_runtime(streaming=False):
        assert isinstance(streaming, bool)
        return SimpleNamespace(session_service=object())

    monkeypatch.setattr(agent, "_get_runtime", fake_get_runtime)

    await agent._persist_conversation_unit_memory(
        session_state=state,
        user_id="user-1",
        session_id="session-1",
    )

    assert captured["app_name"] == "chatbot_qa_agent"
    memory_payload = captured["state_delta"][CONVERSATION_UNIT_MEMORY_STATE_KEY]
    assert PrimaryIntent.PROPERTY_DETAIL.value in memory_payload["snapshots"]
