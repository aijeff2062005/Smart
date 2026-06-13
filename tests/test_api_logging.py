import logging

import main
from fastapi.testclient import TestClient

from src.agents.structured_outputs.chatbot_qa import ChatbotQAResponse, ChatbotQAUnitResponse
from src.agents.structured_outputs.intent_routing_agent import (
    IntentRoutingUnit,
    InteractionMode,
    PrimaryIntent,
)
from src.agents.structured_outputs.property_detail_agent import PropertyDetailFilters, PropertyDetailQueryPlan


def _build_unit_response(*, assistant_response: str, unit_index: int = 0) -> ChatbotQAUnitResponse:
    return ChatbotQAUnitResponse(
        unit_index=unit_index,
        routing_unit=IntentRoutingUnit(
            primary_intent=PrimaryIntent.GENERAL_CONVERSATION,
            interaction_mode=InteractionMode.STANDALONE_QUERY,
            normalized_user_query="Xin chao",
            reasoning_brief="General conversation.",
        ),
        assistant_response=assistant_response,
    )


def test_trigger_chatbot_qa_logs_request_and_response(monkeypatch, caplog):
    async def fake_process_message(_self, *, message: str, user_id: str, session_id: str):
        _ = (message, user_id, session_id)
        return ChatbotQAResponse(
            unit_responses=[
                _build_unit_response(assistant_response="Phan hoi 1", unit_index=0),
                _build_unit_response(assistant_response="Phan hoi 2", unit_index=1),
            ],
            final_response="Phan hoi tong hop",
        )

    async def fake_get_response_state(_self, *, user_id: str, session_id: str):
        _ = (user_id, session_id)
        return {}

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.AgentX, "process_message", fake_process_message)
    monkeypatch.setattr(main.AgentX, "get_response_state", fake_get_response_state)

    with caplog.at_level(logging.INFO, logger="src.api.routes.agent_x"), TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agent-x/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Xin chao",
            },
        )

    assert response.status_code == 200
    assert "API request | endpoint=agent_x_messages | user_id=user-1 | session_id=session-1" in caplog.text
    assert "message=Xin chao" in caplog.text
    assert "API response | endpoint=agent_x_messages | user_id=user-1 | session_id=session-1" in caplog.text
    assert "response=Phan hoi tong hop" in caplog.text
    assert "unit_outputs=0:GeneralConversationAgent=Phan hoi 1; 1:GeneralConversationAgent=Phan hoi 2" in caplog.text
    assert "payload_summary" not in caplog.text
    assert '"message": "Xin chao"' not in caplog.text
    assert '"response": "Phan hoi tong hop"' not in caplog.text


def test_stream_chatbot_qa_logs_authoritative_final_response(monkeypatch, caplog):
    async def fake_stream_message(_self, *, message: str, on_text_delta, user_id: str, session_id: str):
        _ = (message, user_id, session_id)
        await on_text_delta("Phan hoi sach")
        await on_text_delta("phan rewrite bi lech")
        return ChatbotQAResponse(
            unit_responses=[
                _build_unit_response(assistant_response="Phan hoi sach", unit_index=0),
            ],
            final_response="Phan hoi sach",
        )

    async def fake_get_response_state(_self, *, user_id: str, session_id: str):
        _ = (user_id, session_id)
        return {}

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.AgentX, "stream_message", fake_stream_message)
    monkeypatch.setattr(main.AgentX, "get_response_state", fake_get_response_state)

    with (
        caplog.at_level(logging.INFO, logger="src.api.routes.agent_x"),
        TestClient(main.app) as client,
        client.websocket_connect("/api/v1/agent-x/messages/ws") as websocket,
    ):
        websocket.send_json({"user_id": "user-1", "session_id": "session-1", "data": "Xin chao"})
        websocket.receive_json()
        websocket.receive_json()
        completed_event = websocket.receive_json()

    assert completed_event["status"] == "completed"
    assert "API response | endpoint=agent_x_messages_ws | user_id=user-1 | session_id=session-1" in caplog.text
    assert "response=Phan hoi sach" in caplog.text
    assert "response=Phan hoi sachphan rewrite bi lech" not in caplog.text


def test_trigger_general_conversation_logs_request_and_response(monkeypatch, caplog):
    async def fake_process_message(_self, *, message: str, user_id: str, session_id: str):
        _ = (message, user_id, session_id)
        return "Chao ban!"

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.GeneralConversationAgent, "process_message", fake_process_message)

    with caplog.at_level(logging.INFO, logger="src.api.routes.agents"), TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agents/general-conversation/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Xin chao",
                "customer_info": {"segment": "vip"},
                "sale_profile": {"sale_id": "sale-1"},
            },
        )

    assert response.status_code == 200
    assert "API request | endpoint=general_conversation_messages | user_id=user-1 | session_id=session-1" in caplog.text
    assert "message=Xin chao" in caplog.text
    assert "customer_info_keys=segment" in caplog.text
    assert "sale_profile_keys=sale_id" in caplog.text
    assert (
        "API response | endpoint=general_conversation_messages | user_id=user-1 | session_id=session-1 | response=Chao ban!"
        in caplog.text
    )
    assert "payload_summary" not in caplog.text
    assert '"customer_info": {' not in caplog.text
    assert '"sale_profile": {' not in caplog.text
    assert '"response": "Chao ban!"' not in caplog.text


def test_trigger_property_detail_query_plan_logs_trace_summary(monkeypatch, caplog):
    async def fake_understand_query(_self, *, message: str, user_id: str, session_id: str):
        _ = (message, user_id, session_id)
        return PropertyDetailQueryPlan(
            semantic_query="midtown phu my hung 2 phong ngu",
            filters=PropertyDetailFilters(rooms_gte=2, rooms_lte=2),
            clarification_question=None,
        )

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.PropertyDetailAgent, "understand_query", fake_understand_query)

    with caplog.at_level(logging.INFO, logger="src.api.routes.agents"), TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agents/property-detail/query-plan",
            json={
                "user_id": "user-2",
                "session_id": "session-2",
                "message": "Cho toi xem can Midtown 2 phong ngu",
                "customer_info": {},
                "sale_profile": {},
            },
        )

    assert response.status_code == 200
    assert "API response | endpoint=property_detail_query_plan | user_id=user-2 | session_id=session-2" in caplog.text
    assert "query_plan=semantic_query=midtown phu my hung 2 phong ngu" in caplog.text
    assert "filters=rooms_gte,rooms_lte" in caplog.text
    assert "payload_summary" not in caplog.text
    assert '"semantic_query": "midtown phu my hung 2 phong ngu"' not in caplog.text
    assert '"rooms_gte": 2' not in caplog.text
    assert '"rooms_lte": 2' not in caplog.text
