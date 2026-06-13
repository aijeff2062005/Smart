from types import SimpleNamespace

import pytest

from src.agents.chatbot_qa_agent import ChatbotQAAgent
from src.agents.structured_outputs.chatbot_qa import ChatbotQAResponse, ChatbotQAUnitResponse
from src.agents.structured_outputs.intent_routing_agent import (
    IntentRoutingOutput,
    IntentRoutingUnit,
    InteractionMode,
    PrimaryIntent,
)
from src.constants import GENERAL_CONVERSATION_RESPONSE_STATE_KEY


def test_build_agent_response_reads_state_and_prefers_composed_text():
    routing_output = IntentRoutingOutput(
        routing_units=[
            IntentRoutingUnit(
                primary_intent=PrimaryIntent.GENERAL_CONVERSATION,
                interaction_mode=InteractionMode.STANDALONE_QUERY,
                normalized_user_query="Xin chao",
                reasoning_brief="Greeting",
            )
        ]
    )
    state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        GENERAL_CONVERSATION_RESPONSE_STATE_KEY: "Chao ban",
        "response_composer_final_response": "Xin chao ban, minh co the ho tro gi?",
    }

    result = ChatbotQAAgent._build_agent_response(state)

    assert result is not None
    assert result.final_response == "Xin chao ban, minh co the ho tro gi?"
    assert len(result.unit_responses) == 1
    assert result.unit_responses[0].assistant_response == "Chao ban"
    assert result.extra_data == {}


def test_build_agent_response_falls_back_to_joined_unit_text():
    routing_output = IntentRoutingOutput(
        routing_units=[
            IntentRoutingUnit(
                primary_intent=PrimaryIntent.GENERAL_CONVERSATION,
                interaction_mode=InteractionMode.STANDALONE_QUERY,
                normalized_user_query="Xin chao",
                reasoning_brief="Greeting",
            )
        ]
    )
    state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        GENERAL_CONVERSATION_RESPONSE_STATE_KEY: "Chao ban",
    }

    result = ChatbotQAAgent._build_agent_response(state)

    assert result is not None
    assert result.final_response == "Chao ban"


def test_build_agent_response_allows_composer_only_response_without_units():
    state = {
        "response_composer_final_response": "Anh/chị dự định mua để ở hay đầu tư ạ?",
    }

    result = ChatbotQAAgent._build_agent_response(state)

    assert result is not None
    assert result.unit_responses == []
    assert result.final_response == "Anh/chị dự định mua để ở hay đầu tư ạ?"


def test_chatbot_qa_response_schema_does_not_include_legacy_conversation_context_fields():
    schema = ChatbotQAResponse.model_json_schema()

    assert "conversation_context_used" not in schema.get("properties", {})
    assert "next_conversation_context" not in schema.get("properties", {})
    assert "conversation_state" not in schema.get("properties", {})
    assert "minItems" not in schema.get("properties", {}).get("unit_responses", {})


def test_unit_response_derives_agent_name_and_hides_redundant_fields_from_schema():
    unit = ChatbotQAUnitResponse(
        unit_index=0,
        routing_unit=IntentRoutingUnit(
            primary_intent=PrimaryIntent.GENERAL_CONVERSATION,
            interaction_mode=InteractionMode.STANDALONE_QUERY,
            normalized_user_query="Xin chao",
            reasoning_brief="Greeting",
        ),
        assistant_response="Chao ban",
    )
    schema = unit.model_json_schema()

    assert unit.agent_name == "GeneralConversationAgent"
    assert "agent_name" not in schema.get("properties", {})
    assert "debug_payload" not in schema.get("properties", {})
    assert "extra_data" not in schema.get("properties", {})


class _FakeStreamingEvent:
    def __init__(self, author: str, text: str):
        self.author = author
        self.content = SimpleNamespace(parts=[SimpleNamespace(text=text)])

    def is_final_response(self) -> bool:
        return False


class _FakeRuntime:
    def __init__(self, events):
        self._events = events
        self.session_service = object()

    async def run_async(self, **_kwargs):
        for event in self._events:
            yield event


@pytest.mark.anyio
async def test_stream_message_streams_runtime_deltas_without_calling_process_message(monkeypatch):
    routing_output = IntentRoutingOutput(
        routing_units=[
            IntentRoutingUnit(
                primary_intent=PrimaryIntent.GENERAL_CONVERSATION,
                interaction_mode=InteractionMode.STANDALONE_QUERY,
                normalized_user_query="Xin chao",
                reasoning_brief="Greeting",
            )
        ]
    )
    session_state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        GENERAL_CONVERSATION_RESPONSE_STATE_KEY: "Xin chao ban",
    }
    fake_runtime = _FakeRuntime(
        [
            _FakeStreamingEvent("intent_routing_agent", '{"routing_units":[...]}'),
            _FakeStreamingEvent("general_conversation_agent", "Xin"),
            _FakeStreamingEvent("general_conversation_agent", "Xin chao"),
            _FakeStreamingEvent("general_conversation_agent", "Xin chao ban"),
        ]
    )

    async def fake_get_or_create_session(*_args, **_kwargs):
        return SimpleNamespace(state=session_state)

    async def fail_process_message(*_args, **_kwargs):
        raise AssertionError("stream_message must not delegate to process_message")

    streamed_chunks: list[str] = []
    agent = ChatbotQAAgent(enable_exact_caching=False, enable_tracing=False)

    async def on_text_delta(delta_text: str) -> None:
        streamed_chunks.append(delta_text)

    monkeypatch.setattr(agent, "_get_runtime", lambda **_kwargs: fake_runtime)
    monkeypatch.setattr(
        "src.agents.chatbot_qa_agent.get_or_create_session",
        fake_get_or_create_session,
    )
    monkeypatch.setattr(agent, "process_message", fail_process_message)

    result = await agent.stream_message(
        message="Xin chao",
        on_text_delta=on_text_delta,
        user_id="user-1",
        session_id="session-1",
    )

    assert result is not None
    assert result.final_response == "Xin chao ban"
    assert streamed_chunks == ["Xin", " chao", " ban"]


def test_build_agent_response_collects_attachments_from_process_result_state():
    routing_output = IntentRoutingOutput(
        routing_units=[
            IntentRoutingUnit(
                primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                interaction_mode=InteractionMode.STANDALONE_QUERY,
                normalized_user_query="Cho toi xem hinh can Midtown",
                reasoning_brief="Property detail query",
            )
        ]
    )
    state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        "property_detail_response": "Day la can Midtown.",
        "property_detail_process_result": {
            "semantic_resolution": {
                "semantic_query": "can Midtown",
                "filters": {},
                "candidates": [
                    {
                        "id": 1,
                        "images": [
                            "https://example.com/cover.jpg",
                            "https://example.com/gallery-1.jpg",
                        ],
                    }
                ],
            },
        },
    }

    result = ChatbotQAAgent._build_agent_response(state)

    assert result is not None
    assert result.extra_data == {
        "attachments": [
            {
                "url": "https://example.com/cover.jpg",
                "size": 0,
                "file_name": "cover.jpg",
                "file_type": "JPG",
            },
            {
                "url": "https://example.com/gallery-1.jpg",
                "size": 0,
                "file_name": "gallery-1.jpg",
                "file_type": "JPG",
            },
        ]
    }
    assert result.unit_responses[0].agent_name == "PropertyDetailAgent"


def test_build_agent_response_collects_attachments_from_buyer_matching_attachment_state():
    routing_output = IntentRoutingOutput(
        routing_units=[
            IntentRoutingUnit(
                primary_intent=PrimaryIntent.BUYER_MATCHING,
                interaction_mode=InteractionMode.STANDALONE_QUERY,
                normalized_user_query="Tôi có 3 tỷ tìm căn hộ ở Thủ Đức",
                reasoning_brief="Buyer matching query",
            )
        ]
    )
    state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        "buyer_matching_response": "Mình tìm được một số căn phù hợp.",
        "buyer_matching_process_result": {
            "semantic_resolution": {
                "semantic_query": "căn hộ phù hợp",
                "filters": {},
                "candidates": [],
            }
        },
        "buyer_matching_attachments": [
            {
                "url": "https://example.com/buyer-cover.jpg",
                "size": 0,
                "file_name": "buyer-cover.jpg",
                "file_type": "JPG",
            }
        ],
    }

    result = ChatbotQAAgent._build_agent_response(state)

    assert result is not None
    assert result.extra_data == {
        "attachments": [
            {
                "url": "https://example.com/buyer-cover.jpg",
                "size": 0,
                "file_name": "buyer-cover.jpg",
                "file_type": "JPG",
            }
        ]
    }
    assert result.unit_responses[0].agent_name == "BuyerMatchingAgent"


def test_build_agent_response_preserves_login_button_from_state_extra_data():
    routing_output = IntentRoutingOutput(
        routing_units=[
            IntentRoutingUnit(
                primary_intent=PrimaryIntent.OUT_OF_SCOPE,
                interaction_mode=InteractionMode.STANDALONE_QUERY,
                normalized_user_query="Vinhomes Grand Park còn căn nào?",
                reasoning_brief="Blocked anonymous question",
            )
        ]
    )
    state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        "out_of_scope_response": "Vui lòng đăng nhập để có thể xem được thông tin này.",
        "extra_data": {
            "buttons": [
                {
                    "name": "Đăng nhập",
                    "type": "event",
                    "event": "AUTH_LOGIN",
                    "payload": {},
                }
            ]
        },
    }

    result = ChatbotQAAgent._build_agent_response(state)

    assert result is not None
    assert result.extra_data == {
        "buttons": [
            {
                "name": "Đăng nhập",
                "type": "event",
                "event": "AUTH_LOGIN",
                "payload": {},
            }
        ]
    }


def test_build_agent_response_collects_attachments_from_dedicated_attachment_state():
    routing_output = IntentRoutingOutput(
        routing_units=[
            IntentRoutingUnit(
                primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                interaction_mode=InteractionMode.STANDALONE_QUERY,
                normalized_user_query="Thong tin can ho Midtown",
                reasoning_brief="Property detail query",
            )
        ]
    )
    state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        "property_detail_response": "Day la thong tin can ho phu hop.",
        "property_detail_process_result": {
            "semantic_resolution": {
                "clarification_question": None,
                "key_facts": [],
            },
            "additional_data": [
                {
                    "body": "Mo ta da duoc sanitize nen khong con field image",
                }
            ],
        },
        "property_detail_attachments": [
            {
                "url": "https://example.com/cover.jpg",
                "size": 0,
                "file_name": "cover.jpg",
                "file_type": "JPG",
            },
            {
                "url": "https://example.com/gallery-1.jpg",
                "size": 0,
                "file_name": "gallery-1.jpg",
                "file_type": "JPG",
            },
        ],
    }

    result = ChatbotQAAgent._build_agent_response(state)

    assert result is not None
    assert result.extra_data == {
        "attachments": [
            {
                "url": "https://example.com/cover.jpg",
                "size": 0,
                "file_name": "cover.jpg",
                "file_type": "JPG",
            },
            {
                "url": "https://example.com/gallery-1.jpg",
                "size": 0,
                "file_name": "gallery-1.jpg",
                "file_type": "JPG",
            },
        ]
    }
    assert result.unit_responses[0].agent_name == "PropertyDetailAgent"


def test_build_agent_response_collects_property_detail_attachments_without_routing_output():
    state = {
        "response_composer_final_response": "Day la thong tin tong quan du an.",
        "property_detail_response": "Day la thong tin tong quan du an.",
        "property_detail_attachments": [
            {
                "url": "https://example.com/project-1.jpg",
                "size": 0,
                "file_name": "project-1.jpg",
                "file_type": "JPG",
            }
        ],
    }

    result = ChatbotQAAgent._build_agent_response(state)

    assert result is not None
    assert result.extra_data == {
        "attachments": [
            {
                "url": "https://example.com/project-1.jpg",
                "size": 0,
                "file_name": "project-1.jpg",
                "file_type": "JPG",
            }
        ]
    }


def test_build_agent_response_collects_buyer_matching_attachments_without_routing_output():
    state = {
        "response_composer_final_response": "Mình tìm được một số căn phù hợp.",
        "buyer_matching_response": "Mình tìm được một số căn phù hợp.",
        "buyer_matching_attachments": [
            {
                "url": "https://example.com/buyer-1.jpg",
                "size": 0,
                "file_name": "buyer-1.jpg",
                "file_type": "JPG",
            }
        ],
    }

    result = ChatbotQAAgent._build_agent_response(state)

    assert result is not None
    assert result.extra_data == {
        "attachments": [
            {
                "url": "https://example.com/buyer-1.jpg",
                "size": 0,
                "file_name": "buyer-1.jpg",
                "file_type": "JPG",
            }
        ]
    }


def test_build_agent_response_dedupes_attachments_between_dedicated_and_routing_sources():
    routing_output = IntentRoutingOutput(
        routing_units=[
            IntentRoutingUnit(
                primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                interaction_mode=InteractionMode.STANDALONE_QUERY,
                normalized_user_query="Thong tin ve The Global City",
                reasoning_brief="Property detail query",
            )
        ]
    )
    state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        "property_detail_response": "Day la thong tin tong quan du an.",
        "property_detail_attachments": [
            {
                "url": "https://example.com/shared.jpg",
                "size": 0,
                "file_name": "shared.jpg",
                "file_type": "JPG",
            }
        ],
        "property_detail_process_result": {
            "semantic_resolution": {
                "candidates": [
                    {
                        "id": 1,
                        "images": [
                            "https://example.com/shared.jpg",
                            "https://example.com/extra.jpg",
                        ],
                    }
                ]
            }
        },
    }

    result = ChatbotQAAgent._build_agent_response(state)

    assert result is not None
    assert result.extra_data == {
        "attachments": [
            {
                "url": "https://example.com/shared.jpg",
                "size": 0,
                "file_name": "shared.jpg",
                "file_type": "JPG",
            },
            {
                "url": "https://example.com/extra.jpg",
                "size": 0,
                "file_name": "extra.jpg",
                "file_type": "JPG",
            },
        ]
    }
