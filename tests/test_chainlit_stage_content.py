from types import SimpleNamespace

from chainlit_app import (
    HIDE_ADK_DEBUG_ACTION,
    SHOW_ADK_DEBUG_ACTION,
    _build_adk_debug_controls,
    _build_adk_debug_session_refs,
    _build_adk_debug_sidebar_key,
    _build_attachment_elements,
    _build_data_collector_tracking_payload,
    _build_debug_content,
    _build_stage_content,
    _merge_adk_debug_session_refs,
    _serialize_adk_session,
)

from src.agents.structured_outputs.chatbot_qa import ChatbotQAResponse, ChatbotQAUnitResponse
from src.agents.structured_outputs.intent_routing_agent import (
    IntentRoutingUnit,
    InteractionMode,
    PrimaryIntent,
)
from src.constants import (
    CHATBOT_QA_AGENT_APP_NAME,
)


def test_build_stage_content_for_routing_only():
    content = _build_stage_content(
        active_stage="routing",
        stage_history={"routing"},
    )

    assert "[>] Route câu hỏi" in content
    assert "Truy vấn property" not in content
    assert "Sinh câu trả lời" not in content


def test_build_stage_content_for_property_querying():
    content = _build_stage_content(
        active_stage="property_querying",
        stage_history={"routing", "property_querying"},
    )

    assert "[x] Route câu hỏi" in content
    assert "[>] Truy vấn property" in content
    assert "[ ] Sinh câu trả lời" in content


def test_build_stage_content_for_market_querying():
    content = _build_stage_content(
        active_stage="market_querying",
        stage_history={"routing", "market_querying"},
    )

    assert "[x] Route câu hỏi" in content
    assert "[>] Phân tích market insight" in content
    assert "[ ] Sinh câu trả lời" in content


def test_build_debug_content_includes_property_query_payload():
    result = ChatbotQAResponse(
        unit_responses=[
            ChatbotQAUnitResponse(
                unit_index=0,
                agent_name="PropertyDetailAgent",
                routing_unit=IntentRoutingUnit(
                    primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                    interaction_mode=InteractionMode.STANDALONE_QUERY,
                    normalized_user_query="Can Midtown 8 ty",
                    reasoning_brief="Property detail query",
                ),
                assistant_response="Thong tin can ho",
                debug_payload={
                    "query_plan": {"semantic_query": "Midtown 8 ty"},
                    "semantic_resolution": {"milvus_filter_expr": "price >= 7000000000"},
                },
            )
        ]
    )

    content = _build_debug_content(result)

    assert "### Agent routing" in content
    assert "**Unit 0 query data**" in content
    assert '"semantic_query": "Midtown 8 ty"' in content
    assert '"milvus_filter_expr": "price >= 7000000000"' in content


def test_build_attachment_elements_returns_chainlit_images():
    result = ChatbotQAResponse(
        extra_data={
            "attachments": [
                {
                    "url": "https://example.com/listing-1.jpg",
                    "file_name": "listing-1.jpg",
                },
                {
                    "url": "https://example.com/listing-2.jpg",
                },
            ]
        },
        unit_responses=[
            ChatbotQAUnitResponse(
                unit_index=0,
                agent_name="PropertyDetailAgent",
                routing_unit=IntentRoutingUnit(
                    primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                    interaction_mode=InteractionMode.STANDALONE_QUERY,
                    normalized_user_query="Cho tôi xem hình căn này",
                    reasoning_brief="Property detail query",
                ),
                assistant_response="Đây là hình của căn đang được nhắc tới.",
            )
        ],
    )

    elements = _build_attachment_elements(result)

    assert len(elements) == 2
    assert [element.url for element in elements] == [
        "https://example.com/listing-1.jpg",
        "https://example.com/listing-2.jpg",
    ]
    assert [element.name for element in elements] == [
        "listing-1.jpg",
        "attachment-2",
    ]
    assert all(element.display == "inline" for element in elements)


def test_build_attachment_elements_uses_current_chainlit_thread_id(monkeypatch):
    monkeypatch.setattr("chainlit_app._get_attachment_thread_id", lambda: "runtime-thread")
    result = ChatbotQAResponse(
        extra_data={
            "attachments": [
                {
                    "url": "https://example.com/listing-1.jpg",
                    "file_name": "listing-1.jpg",
                }
            ]
        },
        unit_responses=[
            ChatbotQAUnitResponse(
                unit_index=0,
                agent_name="PropertyDetailAgent",
                routing_unit=IntentRoutingUnit(
                    primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                    interaction_mode=InteractionMode.STANDALONE_QUERY,
                    normalized_user_query="Cho tôi xem hình căn này",
                    reasoning_brief="Property detail query",
                ),
                assistant_response="Đây là hình của căn đang được nhắc tới.",
            )
        ],
    )

    elements = _build_attachment_elements(result)

    assert len(elements) == 1
    assert elements[0].thread_id == "runtime-thread"


def test_build_attachment_elements_ignores_invalid_entries():
    result = ChatbotQAResponse(
        extra_data={
            "attachments": [
                {"file_name": "missing-url.jpg"},
                "https://example.com/not-a-dict.jpg",
                {"url": ""},
            ]
        },
        unit_responses=[
            ChatbotQAUnitResponse(
                unit_index=0,
                agent_name="PropertyDetailAgent",
                routing_unit=IntentRoutingUnit(
                    primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                    interaction_mode=InteractionMode.STANDALONE_QUERY,
                    normalized_user_query="Cho tôi xem hình căn này",
                    reasoning_brief="Property detail query",
                ),
                assistant_response="Đây là hình của căn đang được nhắc tới.",
            )
        ],
    )

    assert _build_attachment_elements(result) == []


def test_build_adk_debug_session_refs_for_property_detail_flow():
    result = ChatbotQAResponse(
        unit_responses=[
            ChatbotQAUnitResponse(
                unit_index=0,
                agent_name="PropertyDetailAgent",
                routing_unit=IntentRoutingUnit(
                    primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                    interaction_mode=InteractionMode.STANDALONE_QUERY,
                    normalized_user_query="Cho tôi căn 2pn ở Midtown",
                    reasoning_brief="Property detail query",
                ),
                assistant_response="Có 2 căn phù hợp.",
            )
        ]
    )

    refs = _build_adk_debug_session_refs(root_session_id="root-session", result=result)

    assert refs == [
        {
            "app_name": CHATBOT_QA_AGENT_APP_NAME,
            "session_id": "root-session",
            "label": "chatbot-qa-root",
        },
    ]


def test_build_adk_debug_session_refs_for_market_insight_flow():
    result = ChatbotQAResponse(
        unit_responses=[
            ChatbotQAUnitResponse(
                unit_index=0,
                agent_name="MarketInsightAgent",
                routing_unit=IntentRoutingUnit(
                    primary_intent=PrimaryIntent.MARKET_INSIGHT,
                    interaction_mode=InteractionMode.STANDALONE_QUERY,
                    normalized_user_query="So sánh giá căn hộ Quận 1 và Thủ Đức năm 2025",
                    reasoning_brief="Market insight comparison query",
                ),
                assistant_response="Giá Quận 1 vẫn cao hơn Thủ Đức.",
            )
        ]
    )

    refs = _build_adk_debug_session_refs(root_session_id="root-session", result=result)

    assert refs == [
        {
            "app_name": CHATBOT_QA_AGENT_APP_NAME,
            "session_id": "root-session",
            "label": "chatbot-qa-root",
        },
    ]


def test_build_adk_debug_session_refs_still_use_single_root_session_for_multi_unit_response():
    result = ChatbotQAResponse(
        unit_responses=[
            ChatbotQAUnitResponse(
                unit_index=0,
                agent_name="GeneralConversationAgent",
                routing_unit=IntentRoutingUnit(
                    primary_intent=PrimaryIntent.GENERAL_CONVERSATION,
                    interaction_mode=InteractionMode.STANDALONE_QUERY,
                    normalized_user_query="Chào bạn",
                    reasoning_brief="Greeting",
                ),
                assistant_response="Chào bạn.",
            ),
            ChatbotQAUnitResponse(
                unit_index=1,
                agent_name="PropertyDetailAgent",
                routing_unit=IntentRoutingUnit(
                    primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                    interaction_mode=InteractionMode.STANDALONE_QUERY,
                    normalized_user_query="Cho tôi căn 2pn ở Midtown",
                    reasoning_brief="Property detail query",
                ),
                assistant_response="Có 2 căn phù hợp.",
            ),
        ],
        final_response="Chào bạn, hiện có 2 căn phù hợp ở Midtown.",
    )

    refs = _build_adk_debug_session_refs(root_session_id="root-session", result=result)

    assert refs == [
        {
            "app_name": CHATBOT_QA_AGENT_APP_NAME,
            "session_id": "root-session",
            "label": "chatbot-qa-root",
        }
    ]


def test_merge_adk_debug_session_refs_deduplicates_by_app_name_and_session_id():
    merged_refs = _merge_adk_debug_session_refs(
        existing_refs=[
            {
                "app_name": CHATBOT_QA_AGENT_APP_NAME,
                "session_id": "root-session",
                "label": "chatbot-qa-root",
            }
        ],
        new_refs=[
            {
                "app_name": CHATBOT_QA_AGENT_APP_NAME,
                "session_id": "root-session",
                "label": "chatbot-qa-root-duplicate",
            },
        ],
    )

    assert merged_refs == [
        {
            "app_name": CHATBOT_QA_AGENT_APP_NAME,
            "session_id": "root-session",
            "label": "chatbot-qa-root",
        },
    ]


def test_build_adk_debug_sidebar_key_changes_when_snapshots_change():
    initial_key = _build_adk_debug_sidebar_key(
        root_session_id="root-session",
        session_snapshots=[
            {
                "label": "chatbot-qa-root",
                "app_name": CHATBOT_QA_AGENT_APP_NAME,
                "session_id": "root-session",
                "status": "ok",
                "event_count": 1,
            }
        ],
    )

    updated_key = _build_adk_debug_sidebar_key(
        root_session_id="root-session",
        session_snapshots=[
            {
                "label": "chatbot-qa-root",
                "app_name": CHATBOT_QA_AGENT_APP_NAME,
                "session_id": "root-session",
                "status": "ok",
                "event_count": 2,
            }
        ],
    )

    assert initial_key != updated_key


def test_build_data_collector_tracking_payload_reports_disabled():
    payload = _build_data_collector_tracking_payload(
        root_session_id="root-session",
        session_snapshots=[],
    )

    assert payload == {
        "root_session_id": "root-session",
        "status": "disabled",
        "reason": "customer-data-collector-disabled",
        "tracked_session_count": 0,
    }


def test_build_adk_debug_controls_exposes_show_and_hide_actions():
    actions = _build_adk_debug_controls()

    assert [action.name for action in actions] == [
        SHOW_ADK_DEBUG_ACTION,
        HIDE_ADK_DEBUG_ACTION,
    ]
    assert [action.label for action in actions] == [
        "Mở debug panel",
        "Ẩn debug panel",
    ]


def test_serialize_adk_session_includes_recent_event_authors_and_state():
    session = SimpleNamespace(
        app_name=CHATBOT_QA_AGENT_APP_NAME,
        user_id="user-1",
        id="session-1",
        state={"foo": "bar"},
        events=[
            SimpleNamespace(author="user"),
            SimpleNamespace(author="agent"),
            SimpleNamespace(author="tool"),
        ],
        last_update_time=1_700_000_000.0,
    )

    payload = _serialize_adk_session(session, label="property-detail")

    assert payload["label"] == "property-detail"
    assert payload["app_name"] == CHATBOT_QA_AGENT_APP_NAME
    assert payload["user_id"] == "user-1"
    assert payload["session_id"] == "session-1"
    assert payload["event_count"] == 3
    assert payload["recent_event_authors"] == ["user", "agent", "tool"]
    assert payload["state"] == {"foo": "bar"}
    assert payload["last_update_time"] == "2023-11-14T22:13:20+00:00"
