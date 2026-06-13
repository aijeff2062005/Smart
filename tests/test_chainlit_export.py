from chainlit_app import (
    EXPORT_SCHEMA_VERSION,
    _build_conversation_export_filename,
    _build_conversation_export_payload,
    _build_turn_result_summary,
    _serialize_chatbot_qa_response,
)

from src.agents.structured_outputs.chatbot_qa import ChatbotQAResponse, ChatbotQAUnitResponse
from src.agents.structured_outputs.intent_routing_agent import (
    IntentRoutingUnit,
    InteractionMode,
    PrimaryIntent,
)


def test_serialize_chatbot_qa_response_includes_agent_name():
    result = ChatbotQAResponse(
        final_response="Có 1 căn phù hợp.",
        extra_data={"attachments": [{"url": "https://example.com/listing.jpg"}]},
        unit_responses=[
            ChatbotQAUnitResponse(
                unit_index=0,
                routing_unit=IntentRoutingUnit(
                    primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                    interaction_mode=InteractionMode.STANDALONE_QUERY,
                    normalized_user_query="Tìm căn hộ Midtown",
                    reasoning_brief="Property detail query",
                ),
                assistant_response="Có 1 căn phù hợp.",
            )
        ],
    )

    payload = _serialize_chatbot_qa_response(result)

    assert payload["final_response"] == "Có 1 căn phù hợp."
    assert payload["unit_responses"][0]["agent_name"] == "PropertyDetailAgent"
    assert payload["unit_responses"][0]["routing_unit"]["primary_intent"] == "property_detail"


def test_build_turn_result_summary_collects_verification_fields():
    result = ChatbotQAResponse(
        final_response="Có 1 căn phù hợp.",
        extra_data={"attachments": [{"url": "https://example.com/listing.jpg"}]},
        unit_responses=[
            ChatbotQAUnitResponse(
                unit_index=0,
                routing_unit=IntentRoutingUnit(
                    primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                    interaction_mode=InteractionMode.STANDALONE_QUERY,
                    normalized_user_query="Tìm căn hộ Midtown",
                    reasoning_brief="Property detail query",
                ),
                assistant_response="Có 1 căn phù hợp.",
            )
        ],
    )

    serialized = _serialize_chatbot_qa_response(result)
    summary = _build_turn_result_summary(serialized, "Có 1 căn phù hợp.")

    assert summary["unit_count"] == 1
    assert summary["agent_names"] == ["PropertyDetailAgent"]
    assert summary["primary_intents"] == ["property_detail"]
    assert summary["interaction_modes"] == ["standalone_query"]
    assert summary["attachment_count"] == 1
    assert summary["response_length"] == len("Có 1 căn phù hợp.")
    assert summary["has_final_response"] is True


def test_build_conversation_export_payload_includes_session_and_state():
    payload = _build_conversation_export_payload(
        turns=[
            {
                "turn_id": "turn-1",
                "created_at": "2026-04-09T10:00:00Z",
                "request_id": "request-1",
                "trace_name": "CHAINLIT on_message",
                "user_message": "Xin chào",
                "assistant_message": "Chào bạn",
                "status": "success",
                "summary": {
                    "primary_intents": ["general_conversation"],
                    "attachment_count": 0,
                    "unit_count": 1,
                },
            }
        ],
        user_id="user-1",
        session_id="session-1",
        thread_id="thread-1",
        session_started_at="2026-04-09T09:59:00Z",
        current_state={"current_stage": "qualified"},
        session_debug={
            "current_stage": "qualified",
            "customer_info": {"name": "Lan"},
            "state_keys": ["current_stage"],
        },
        source_metadata={
            "channel": "chainlit",
            "agent": "AgentX",
            "git_revision": "9514a2c",
        },
        exported_at="2026-04-09T10:01:00Z",
    )

    assert payload["schema_version"] == EXPORT_SCHEMA_VERSION
    assert payload["exported_at"] == "2026-04-09T10:01:00Z"
    assert payload["session"] == {
        "thread_id": "thread-1",
        "user_id": "user-1",
        "session_id": "session-1",
        "started_at": "2026-04-09T09:59:00Z",
    }
    assert payload["turn_count"] == 1
    assert payload["turns"][0]["request_id"] == "request-1"
    assert payload["current_state"] == {"current_stage": "qualified"}
    assert payload["session_debug"]["customer_info"] == {"name": "Lan"}
    assert payload["source"]["git_revision"] == "9514a2c"
    assert payload["verification"]["current_stage"] == "qualified"
    assert payload["verification"]["has_customer_info"] is True
    assert payload["verification"]["replay_user_messages"] == ["Xin chào"]
    assert payload["verification"]["last_primary_intents"] == ["general_conversation"]


def test_build_conversation_export_filename_sanitizes_session_id():
    file_name = _build_conversation_export_filename("session:qa/qc demo")

    assert file_name == "agentx-conversation-session-qa-qc-demo.json"
