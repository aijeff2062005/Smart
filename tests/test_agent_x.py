from types import SimpleNamespace

import pytest

from src.agents.agent_x import AgentX
from src.agents.chatbot_qa_agent import ChatbotQAAgent
from src.agents.customer_info_collector_agent import CustomerInfoCollectorAgent
from src.agents.structured_outputs.chatbot_qa import ChatbotQAUnitResponse
from src.agents.structured_outputs.intent_routing_agent import (
    IntentRoutingOutput,
    IntentRoutingUnit,
    InteractionMode,
    PrimaryIntent,
)
from src.constants import (
    ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY,
    ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY,
    ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY,
    BUYER_MATCHING_PROCESS_RESULT_STATE_KEY,
    BUYER_MATCHING_RESPONSE_MODEL_NAME,
    BUYER_MATCHING_RESPONSE_STATE_KEY,
    GENERAL_CONVERSATION_RESPONSE_STATE_KEY,
    INTENT_ROUTING_OUTPUT_STATE_KEY,
    INTERESTED_PROPERTY_IDS_STATE_KEY,
    PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY,
    PROPERTY_DETAIL_ATTACHMENTS_STATE_KEY,
    PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY,
    PROPERTY_DETAIL_RESPONSE_STATE_KEY,
    RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY,
    RESPONSE_COMPOSER_MODEL_NAME,
)


def test_agent_x_reuses_injected_subagents():
    chatbot_qa_agent = ChatbotQAAgent(enable_exact_caching=False, enable_tracing=False)
    customer_info_collector_agent = CustomerInfoCollectorAgent(enable_exact_caching=False, enable_tracing=False)

    agent_x = AgentX(
        chatbot_qa_agent=chatbot_qa_agent,
        customer_info_collector_agent=customer_info_collector_agent,
        enable_exact_caching=False,
        enable_tracing=False,
    )

    assert agent_x._chatbot_qa_agent is chatbot_qa_agent
    assert agent_x._customer_info_collector_agent is customer_info_collector_agent


def test_build_response_state_always_exposes_interested_property_ids():
    assert AgentX._build_response_state({}) == {
        "interested_property_id": [],
    }


def test_build_response_state_exposes_customer_info_snapshot():
    assert AgentX._build_response_state(
        {
            "customer_info": {
                "name": "Lan",
                "phone": "0901234567",
                "email": None,
                "budget": "10-15 tỷ",
                "purpose": "BUY",
                "location": None,
                "timeline": None,
            },
            "current_stage": "qualification",
        }
    ) == {
        "customer_info": {
            "name": "Lan",
            "phone": "0901234567",
            "email": None,
            "budget": 15000000000,
            "purpose": "BUY",
            "location": None,
            "timeline": None,
        },
        "current_stage": "qualification",
        "interested_property_id": [],
    }


def test_build_response_state_exposes_latest_segments_with_normalized_segment_sub():
    assert AgentX._build_response_state(
        {
            "current_stage": "qualification",
            "segment_main": " buyer ",
            "segment_sub": "  Buy-to-Stay  ",
        }
    ) == {
        "current_stage": "qualification",
        "latest_segments": "BUYER/Buy-to-Stay",
        "interested_property_id": [],
    }


@pytest.mark.parametrize(
    ("budget_text", "expected_value"),
    [
        ("10-15 tỷ", 15000000000),
        ("3 đến 5 tỷ", 5000000000),
        ("dưới 10 tỷ", 10000000000),
        ("khoảng 10 tỷ", 10000000000),
        ("20 triệu", 20000000),
        ("không rõ ngân sách", None),
    ],
)
def test_build_response_state_normalizes_budget_text_to_exact_numeric_output(budget_text, expected_value):
    state = {
        "customer_info": {
            "name": "Lan",
            "budget": budget_text,
            "purpose": "BUY",
        }
    }

    response_state = AgentX._build_response_state(state)

    assert response_state["customer_info"]["budget"] == expected_value

def test_build_response_state_prefers_buyer_interested_property_ids_over_property_detail():
    response_state = AgentX._build_response_state(
        {
            BUYER_MATCHING_PROCESS_RESULT_STATE_KEY: {
                "semantic_resolution": {
                    "candidates": [
                        {"id": "buyer-1"},
                        {"id": "buyer-2"},
                        {"id": "buyer-1"},
                    ]
                }
            },
            PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY: {
                "semantic_resolution": {
                    "candidates": [
                        {"id": "property-1"},
                    ]
                }
            },
        }
    )

    assert response_state["interested_property_id"] == ["buyer-1", "buyer-2"]


def test_build_response_state_falls_back_to_property_detail_interested_property_ids():
    response_state = AgentX._build_response_state(
        {
            PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY: {
                "semantic_resolution": {
                    "candidates": [
                        {"id": "property-1"},
                        {"id": "property-2"},
                    ]
                }
            }
        }
    )

    assert response_state["interested_property_id"] == ["property-1", "property-2"]


def test_build_response_state_returns_empty_interested_property_ids_when_no_candidates():
    response_state = AgentX._build_response_state(
        {
            INTERESTED_PROPERTY_IDS_STATE_KEY: ["stale-id"],
            BUYER_MATCHING_PROCESS_RESULT_STATE_KEY: {"semantic_resolution": {"candidates": []}},
            PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY: {"semantic_resolution": {"candidates": []}},
        }
    )

    assert response_state["interested_property_id"] == []


def test_agent_x_build_agent_response_matches_adk_export_baseline_for_property_detail_customer_qna():
    expected_response = (
        "Dự án The Global City tại TP Thủ Đức (đường Đỗ Xuân Hợp, phường Bình Trưng) hiện có 3 lựa chọn nổi bật "
        "với các phân khúc khác nhau:\n\n"
        "1.  **Căn hộ cao cấp 4 phòng ngủ:** Diện tích 143,2m², giá khoảng 20,7 tỷ đồng. Đây là căn góc, "
        "nội thất cao cấp, hướng Đông Nam, pháp lý sổ hồng riêng.\n"
        "2.  **Căn hộ 1 phòng ngủ view nhạc nước:** Diện tích 56m², giá khoảng 7,25 tỷ đồng. Pháp lý đang trong "
        "giai đoạn hợp đồng mua bán, mã căn B2.07-15.\n"
        "3.  **SOHO văn phòng kinh doanh:** Diện tích 95m² (tổng sử dụng 475m² với 1 trệt 4 lầu), giá 36 tỷ đồng. "
        "Đang có sẵn hợp đồng thuê 45 triệu/tháng, pháp lý đã có sổ.\n\n"
        "Anh/chị muốn mình đi sâu vào chi tiết pháp lý, layout hay mức giá chốt của căn nào trước để hỗ trợ tốt hơn?"
    )
    routing_output = IntentRoutingOutput(
        routing_units=[
            IntentRoutingUnit(
                primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                interaction_mode=InteractionMode.STANDALONE_QUERY,
                normalized_user_query="Thông tin dự án The Global City",
                reasoning_brief="Yêu cầu thông tin về một dự án cụ thể.",
            )
        ]
    )
    session_state = {
        INTENT_ROUTING_OUTPUT_STATE_KEY: routing_output.model_dump(mode="json"),
        PROPERTY_DETAIL_RESPONSE_STATE_KEY: expected_response,
        RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY: expected_response,
        PROPERTY_DETAIL_ATTACHMENTS_STATE_KEY: [
            {
                "url": "https://example.com/global-city.jpg",
                "size": 0,
                "file_name": "global-city.jpg",
                "file_type": "JPG",
            }
        ],
    }

    result = AgentX._build_agent_response(session_state)

    assert result is not None
    assert result.final_response == expected_response
    assert result.unit_responses == [
        ChatbotQAUnitResponse(
            unit_index=0,
            routing_unit=routing_output.routing_units[0],
            assistant_response=expected_response,
        )
    ]
    assert result.extra_data == {
        "attachments": [
            {
                "url": "https://example.com/global-city.jpg",
                "size": 0,
                "file_name": "global-city.jpg",
                "file_type": "JPG",
            }
        ]
    }


def test_append_last_free_turn_warning_appends_message_once():
    base_text = "Đây là thông tin bạn cần."

    updated = AgentX._append_last_free_turn_warning(base_text)

    assert updated == (
        "Đây là thông tin bạn cần.\n\n"
        "Đây là lượt hỏi miễn phí cuối cùng. Vui lòng đăng nhập để tiếp tục các câu hỏi tiếp theo."
    )
    assert AgentX._append_last_free_turn_warning(updated) == updated


def test_after_agent_callback_finalizes_anonymous_quota_and_appends_warning():
    agent = AgentX(enable_exact_caching=False, enable_tracing=False)
    callback_context = SimpleNamespace(
        state={
            RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY: "Xin chao ban",
            ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY: 2,
            ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY: "2026-05-27T04:00:00+00:00",
            ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY: True,
        }
    )

    agent._after_agent_callback(callback_context)

    assert callback_context.state[ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY] == 3
    assert callback_context.state[ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY] is False
    assert (
        "Đây là lượt hỏi miễn phí cuối cùng. Vui lòng đăng nhập để tiếp tục các câu hỏi tiếp theo."
        in callback_context.state[RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY]
    )


def test_agent_x_streaming_uses_composer_for_general_conversation_turns():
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

    assert AgentX._resolve_streaming_authors(routing_output) == {RESPONSE_COMPOSER_MODEL_NAME}


class _FakeStreamingEvent:
    def __init__(self, author: str, text: str, *, final: bool = False):
        self.author = author
        self.content = SimpleNamespace(parts=[SimpleNamespace(text=text)])
        self._final = final

    def is_final_response(self) -> bool:
        return self._final


@pytest.mark.anyio
async def test_process_message_reads_chatbot_branch_response_from_shared_state(monkeypatch):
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
    fake_runtime = SimpleNamespace()

    async def fake_run_async(**_kwargs):
        if False:
            yield None

    fake_runtime.run_async = fake_run_async
    fake_runtime.session_service = object()

    async def fake_load_session_state(_self, *, user_id: str, session_id: str, streaming: bool = False):
        assert user_id == "user-1"
        assert session_id == "session-1"
        assert streaming is False
        return {
            "intent_routing": routing_output.model_dump(mode="json"),
            GENERAL_CONVERSATION_RESPONSE_STATE_KEY: "Xin chao ban",
            "current_stage": "awareness",
        }

    agent = AgentX(enable_exact_caching=False, enable_tracing=False)
    monkeypatch.setattr(agent, "_get_runtime", lambda **_kwargs: fake_runtime)
    monkeypatch.setattr(agent, "_load_session_state", fake_load_session_state.__get__(agent, AgentX))

    result = await agent.process_message(
        message="Xin chao",
        user_id="user-1",
        session_id="session-1",
    )

    assert result is not None
    assert result.final_response == "Xin chao ban"


@pytest.mark.anyio
async def test_process_message_persists_conversation_memory(monkeypatch):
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
    fake_runtime = SimpleNamespace()

    async def fake_run_async(**_kwargs):
        if False:
            yield _kwargs

    fake_runtime.run_async = fake_run_async
    fake_runtime.session_service = object()

    session_state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        GENERAL_CONVERSATION_RESPONSE_STATE_KEY: "Xin chao ban",
    }
    agent = AgentX(enable_exact_caching=False, enable_tracing=False)
    captured: dict[str, object] = {}

    async def fake_load_session_state(_self, *, user_id: str, session_id: str, streaming: bool = False):
        assert user_id == "user-1"
        assert session_id == "session-1"
        assert streaming is False
        return session_state

    async def fake_persist_conversation_unit_memory(*, session_state, user_id, session_id, streaming=False):
        captured["session_state"] = session_state
        captured["user_id"] = user_id
        captured["session_id"] = session_id
        captured["streaming"] = streaming

    monkeypatch.setattr(agent, "_get_runtime", lambda **_kwargs: fake_runtime)
    monkeypatch.setattr(agent, "_load_session_state", fake_load_session_state.__get__(agent, AgentX))
    monkeypatch.setattr(
        agent._chatbot_qa_agent,
        "_persist_conversation_unit_memory",
        fake_persist_conversation_unit_memory,
    )

    result = await agent.process_message(
        message="Xin chao",
        user_id="user-1",
        session_id="session-1",
    )

    assert result is not None
    assert captured == {
        "session_state": session_state,
        "user_id": "user-1",
        "session_id": "session-1",
        "streaming": False,
    }


@pytest.mark.anyio
async def test_stream_message_persists_conversation_memory(monkeypatch):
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
    fake_runtime = SimpleNamespace()

    async def fake_run_async(**_kwargs):
        if False:
            yield _kwargs

    fake_runtime.run_async = fake_run_async
    fake_runtime.session_service = object()

    session_state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        GENERAL_CONVERSATION_RESPONSE_STATE_KEY: "Xin chao ban",
    }
    agent = AgentX(enable_exact_caching=False, enable_tracing=False)
    captured: dict[str, object] = {}
    streamed_chunks: list[str] = []

    async def fake_load_session_state(_self, *, user_id: str, session_id: str, streaming: bool = False):
        assert user_id == "user-1"
        assert session_id == "session-1"
        assert streaming is True
        return session_state

    async def fake_persist_conversation_unit_memory(*, session_state, user_id, session_id, streaming=False):
        captured["session_state"] = session_state
        captured["user_id"] = user_id
        captured["session_id"] = session_id
        captured["streaming"] = streaming

    async def on_text_delta(delta_text: str):
        streamed_chunks.append(delta_text)

    monkeypatch.setattr(agent, "_get_runtime", lambda **_kwargs: fake_runtime)
    monkeypatch.setattr(agent, "_load_session_state", fake_load_session_state.__get__(agent, AgentX))
    monkeypatch.setattr(
        agent._chatbot_qa_agent,
        "_persist_conversation_unit_memory",
        fake_persist_conversation_unit_memory,
    )

    result = await agent.stream_message(
        message="Xin chao",
        on_text_delta=on_text_delta,
        user_id="user-1",
        session_id="session-1",
    )

    assert result is not None
    assert streamed_chunks == ["Xin chao ban"]
    assert captured == {
        "session_state": session_state,
        "user_id": "user-1",
        "session_id": "session-1",
        "streaming": True,
    }


@pytest.mark.anyio
async def test_stream_message_ignores_final_snapshot_events(monkeypatch):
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
    fake_runtime = SimpleNamespace()

    async def fake_run_async(**_kwargs):
        yield _FakeStreamingEvent("general_conversation_agent", "Xin")
        yield _FakeStreamingEvent("general_conversation_agent", "Xin chao")
        yield _FakeStreamingEvent("general_conversation_agent", "Xin chao ban rewritten", final=True)

    fake_runtime.run_async = fake_run_async
    fake_runtime.session_service = object()
    agent = AgentX(enable_exact_caching=False, enable_tracing=False)
    streamed_chunks: list[str] = []

    async def fake_load_session_state(_self, *, user_id: str, session_id: str, streaming: bool = False):
        assert user_id == "user-1"
        assert session_id == "session-1"
        assert streaming is True
        return session_state

    async def fake_persist_conversation_unit_memory(
        *,
        session_state: object,
        user_id: str,
        session_id: str,
        streaming: bool = False,
    ):
        _ = (session_state, user_id, session_id, streaming)

    async def on_text_delta(delta_text: str):
        streamed_chunks.append(delta_text)

    monkeypatch.setattr(agent, "_get_runtime", lambda **_kwargs: fake_runtime)
    monkeypatch.setattr(agent, "_load_session_state", fake_load_session_state.__get__(agent, AgentX))
    monkeypatch.setattr(
        agent._chatbot_qa_agent,
        "_persist_conversation_unit_memory",
        fake_persist_conversation_unit_memory,
    )

    result = await agent.stream_message(
        message="Xin chao",
        on_text_delta=on_text_delta,
        user_id="user-1",
        session_id="session-1",
    )

    assert result is not None
    assert result.final_response == "Xin chao ban"
    assert streamed_chunks == ["Xin chao ban"]


@pytest.mark.anyio
async def test_stream_message_streams_composer_for_general_greeting_with_playbook(monkeypatch):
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
    composer_response = "Chào anh/chị, để tư vấn chính xác nhất, anh/chị đang cần hỗ trợ về bất động sản theo hướng nào?"
    session_state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        GENERAL_CONVERSATION_RESPONSE_STATE_KEY: "Chào anh/chị, mình có thể hỗ trợ anh/chị theo hướng tìm nhà để ở?",
        PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY: "Anh/chị đang cần hỗ trợ về bất động sản theo hướng nào?",
        RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY: composer_response,
    }
    fake_runtime = SimpleNamespace()

    async def fake_run_async(**_kwargs):
        yield _FakeStreamingEvent(
            "general_conversation_agent",
            "Chào anh/chị, mình có thể hỗ trợ anh/chị theo hướng tìm nhà để ở?",
        )
        yield _FakeStreamingEvent(
            "response_composer_agent",
            "Chào anh/chị, để tư vấn chính xác nhất, anh/chị đang cần hỗ trợ",
        )
        yield _FakeStreamingEvent(
            "response_composer_agent",
            composer_response,
        )

    fake_runtime.run_async = fake_run_async
    fake_runtime.session_service = object()
    agent = AgentX(enable_exact_caching=False, enable_tracing=False)
    streamed_chunks: list[str] = []

    async def fake_load_session_state(_self, *, user_id: str, session_id: str, streaming: bool = False):
        assert user_id == "user-1"
        assert session_id == "session-1"
        assert streaming is True
        return session_state

    async def fake_persist_conversation_unit_memory(
        *,
        session_state: object,
        user_id: str,
        session_id: str,
        streaming: bool = False,
    ):
        _ = (session_state, user_id, session_id, streaming)

    async def on_text_delta(delta_text: str):
        streamed_chunks.append(delta_text)

    monkeypatch.setattr(agent, "_get_runtime", lambda **_kwargs: fake_runtime)
    monkeypatch.setattr(agent, "_load_session_state", fake_load_session_state.__get__(agent, AgentX))
    monkeypatch.setattr(
        agent._chatbot_qa_agent,
        "_persist_conversation_unit_memory",
        fake_persist_conversation_unit_memory,
    )

    result = await agent.stream_message(
        message="Xin chao",
        on_text_delta=on_text_delta,
        user_id="user-1",
        session_id="session-1",
    )

    assert result is not None
    assert "".join(streamed_chunks) == composer_response


@pytest.mark.anyio
async def test_stream_message_ignores_child_agent_delta_when_composer_is_final_author(monkeypatch):
    routing_output = IntentRoutingOutput(
        routing_units=[
            IntentRoutingUnit(
                primary_intent=PrimaryIntent.BUYER_MATCHING,
                interaction_mode=InteractionMode.STANDALONE_QUERY,
                normalized_user_query="Tìm căn hộ",
                reasoning_brief="Buyer matching request",
            )
        ]
    )
    composer_response = "Anh/chị mua để ở hay đầu tư?"
    session_state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        BUYER_MATCHING_RESPONSE_STATE_KEY: "Mình cần thêm ngân sách dự kiến để lọc căn phù hợp.",
        PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY: "Anh/chị mua để ở hay đầu tư?",
        RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY: composer_response,
    }
    fake_runtime = SimpleNamespace()

    async def fake_run_async(**_kwargs):
        yield _FakeStreamingEvent(
            BUYER_MATCHING_RESPONSE_MODEL_NAME,
            "Mình cần thêm ngân sách dự kiến để lọc căn phù hợp.",
        )
        yield _FakeStreamingEvent(
            "response_composer_agent",
            composer_response,
        )

    fake_runtime.run_async = fake_run_async
    fake_runtime.session_service = object()
    agent = AgentX(enable_exact_caching=False, enable_tracing=False)
    streamed_chunks: list[str] = []

    async def fake_load_session_state(_self, *, user_id: str, session_id: str, streaming: bool = False):
        assert user_id == "user-1"
        assert session_id == "session-1"
        assert streaming is True
        return session_state

    async def fake_persist_conversation_unit_memory(
        *,
        session_state: object,
        user_id: str,
        session_id: str,
        streaming: bool = False,
    ):
        _ = (session_state, user_id, session_id, streaming)

    async def on_text_delta(delta_text: str):
        streamed_chunks.append(delta_text)

    monkeypatch.setattr(agent, "_get_runtime", lambda **_kwargs: fake_runtime)
    monkeypatch.setattr(agent, "_load_session_state", fake_load_session_state.__get__(agent, AgentX))
    monkeypatch.setattr(
        agent._chatbot_qa_agent,
        "_persist_conversation_unit_memory",
        fake_persist_conversation_unit_memory,
    )

    result = await agent.stream_message(
        message="Tìm căn hộ",
        on_text_delta=on_text_delta,
        user_id="user-1",
        session_id="session-1",
    )

    assert result is not None
    assert streamed_chunks == [composer_response]


@pytest.mark.anyio
async def test_stream_message_falls_back_to_single_child_response_without_composition(monkeypatch):
    routing_output = IntentRoutingOutput(
        routing_units=[
            IntentRoutingUnit(
                primary_intent=PrimaryIntent.BUYER_MATCHING,
                interaction_mode=InteractionMode.STANDALONE_QUERY,
                normalized_user_query="Tìm căn hộ",
                reasoning_brief="Buyer matching request",
            )
        ]
    )
    child_response = "Mình cần thêm ngân sách dự kiến để lọc căn phù hợp."
    session_state = {
        "intent_routing": routing_output.model_dump(mode="json"),
        BUYER_MATCHING_RESPONSE_STATE_KEY: child_response,
    }
    fake_runtime = SimpleNamespace()

    async def fake_run_async(**_kwargs):
        yield _FakeStreamingEvent(BUYER_MATCHING_RESPONSE_MODEL_NAME, child_response)

    fake_runtime.run_async = fake_run_async
    fake_runtime.session_service = object()
    agent = AgentX(enable_exact_caching=False, enable_tracing=False)
    streamed_chunks: list[str] = []

    async def fake_load_session_state(_self, *, user_id: str, session_id: str, streaming: bool = False):
        assert user_id == "user-1"
        assert session_id == "session-1"
        assert streaming is True
        return session_state

    async def fake_persist_conversation_unit_memory(
        *,
        session_state: object,
        user_id: str,
        session_id: str,
        streaming: bool = False,
    ):
        _ = (session_state, user_id, session_id, streaming)

    async def on_text_delta(delta_text: str):
        streamed_chunks.append(delta_text)

    monkeypatch.setattr(agent, "_get_runtime", lambda **_kwargs: fake_runtime)
    monkeypatch.setattr(agent, "_load_session_state", fake_load_session_state.__get__(agent, AgentX))
    monkeypatch.setattr(
        agent._chatbot_qa_agent,
        "_persist_conversation_unit_memory",
        fake_persist_conversation_unit_memory,
    )

    result = await agent.stream_message(
        message="Tìm căn hộ",
        on_text_delta=on_text_delta,
        user_id="user-1",
        session_id="session-1",
    )

    assert result is not None
    assert result.final_response == child_response
    assert streamed_chunks == [child_response]
