from datetime import datetime

import main
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from src.agents.structured_outputs.chatbot_qa import ChatbotQAResponse, ChatbotQAUnitResponse
from src.agents.structured_outputs.intent_routing_agent import (
    IntentRoutingUnit,
    InteractionMode,
    PrimaryIntent,
)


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


def test_trigger_chatbot_qa_returns_expected_response(monkeypatch):
    async def fake_process_message(self, *, message: str, user_id: str, session_id: str, state_updates=None):
        assert message == "Xin chao"
        assert user_id == "user-1"
        assert session_id == "session-1"
        assert state_updates is None
        return ChatbotQAResponse(
            extra_data={
                "attachments": [
                    {
                        "url": "https://example.com/main.jpg",
                        "size": 0,
                        "file_name": "main.jpg",
                        "file_type": "JPG",
                    }
                ]
            },
            unit_responses=[
                _build_unit_response(assistant_response="Phan hoi 1", unit_index=0),
                _build_unit_response(assistant_response="Phan hoi 2", unit_index=1),
            ],
            final_response="Phan hoi tong hop",
        )

    async def fake_get_response_state(self, *, user_id: str, session_id: str):
        assert user_id == "user-1"
        assert session_id == "session-1"
        return {
            "customer_info": {
                "name": "Nguyen Van A",
                "budget": 15000000000,
            },
            "current_stage": "qualification",
            "interested_property_id": ["listing-1", "listing-2"],
        }

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.AgentX, "process_message", fake_process_message)
    monkeypatch.setattr(main.AgentX, "get_response_state", fake_get_response_state)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agent-x/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Xin chao",
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "user_id": "user-1",
        "session_id": "session-1",
        "response": "Phan hoi tong hop",
        "extra_data": {
            "attachments": [
                {
                    "url": "https://example.com/main.jpg",
                    "size": 0,
                    "file_name": "main.jpg",
                    "file_type": "JPG",
                }
            ]
        },
        "state": {
            "customer_info": {
                "name": "Nguyen Van A",
                "budget": 15000000000,
            },
            "current_stage": "qualification",
            "interested_property_id": ["listing-1", "listing-2"],
        },
    }


def test_trigger_chatbot_qa_keeps_business_answer_without_greeting_for_adk_export_baseline(monkeypatch):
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

    async def fail_resolve_first_contact_greeting(self, *, user_id: str, session_id: str, customer_info=None, local_timestamp=None):
        raise AssertionError("/messages must not resolve first-contact greeting")

    async def fake_process_message(self, *, message: str, user_id: str, session_id: str, state_updates=None):
        assert message == "Thông tin về The Global City"
        assert user_id == "user-1"
        assert session_id == "session-1"
        assert state_updates == {"qna_mode": True, "user_type": "customer"}
        return ChatbotQAResponse(
            extra_data={
                "attachments": [
                    {
                        "url": "https://example.com/global-city.jpg",
                        "size": 0,
                        "file_name": "global-city.jpg",
                        "file_type": "JPG",
                    }
                ]
            },
            unit_responses=[
                _build_unit_response(
                    assistant_response=expected_response,
                    unit_index=0,
                )
            ],
            final_response=expected_response,
        )

    async def fake_get_response_state(self, *, user_id: str, session_id: str):
        assert user_id == "user-1"
        assert session_id == "session-1"
        return {"interested_property_id": []}

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.AgentX, "resolve_first_contact_greeting", fail_resolve_first_contact_greeting)
    monkeypatch.setattr(main.AgentX, "process_message", fake_process_message)
    monkeypatch.setattr(main.AgentX, "get_response_state", fake_get_response_state)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agent-x/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Thông tin về The Global City",
                "customer_info": {
                    "user_type": "customer",
                    "qna_mode": True,
                },
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "user_id": "user-1",
        "session_id": "session-1",
        "response": expected_response,
        "extra_data": {
            "attachments": [
                {
                    "url": "https://example.com/global-city.jpg",
                    "size": 0,
                    "file_name": "global-city.jpg",
                    "file_type": "JPG",
                }
            ]
        },
        "state": {
            "interested_property_id": [],
        },
    }


def test_trigger_chatbot_qa_returns_400_for_invalid_payload(monkeypatch):
    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agent-x/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
            },
        )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "Invalid request payload.",
        "extra_data": {},
        "state": {},
    }


def test_trigger_chatbot_qa_accepts_sale_profile(monkeypatch):
    async def fake_process_message(self, *, message: str, user_id: str, session_id: str, state_updates=None):
        assert message == "Xin chao"
        assert user_id == "user-1"
        assert session_id == "session-1"
        assert state_updates is None
        return ChatbotQAResponse(
            extra_data={},
            unit_responses=[_build_unit_response(assistant_response="Phan hoi")],
        )

    async def fake_get_response_state(self, *, user_id: str, session_id: str):
        assert user_id == "user-1"
        assert session_id == "session-1"
        return {}

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.AgentX, "process_message", fake_process_message)
    monkeypatch.setattr(main.AgentX, "get_response_state", fake_get_response_state)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agent-x/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Xin chao",
                "sale_profile": {
                    "sales_gender": "male",
                    "sales_name": "",
                    "personalization": None,
                },
            },
        )

    assert response.status_code == 200
    assert response.json()["response"] == "Phan hoi"


def test_trigger_chatbot_qa_returns_login_button_for_blocked_response(monkeypatch):
    async def fake_process_message(self, *, message: str, user_id: str, session_id: str, state_updates=None):
        return ChatbotQAResponse(
            extra_data={"buttons": [{"name": "Đăng nhập", "type": "event", "event": "AUTH_LOGIN", "payload": {}}]},
            unit_responses=[_build_unit_response(assistant_response="Vui lòng đăng nhập để có thể xem được thông tin này.")],
            final_response="Vui lòng đăng nhập để có thể xem được thông tin này.",
        )

    async def fake_get_response_state(self, *, user_id: str, session_id: str):
        return {"interested_property_id": []}

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.AgentX, "process_message", fake_process_message)
    monkeypatch.setattr(main.AgentX, "get_response_state", fake_get_response_state)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agent-x/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Vinhomes Grand Park còn căn nào?",
            },
        )

    assert response.status_code == 200
    assert response.json()["extra_data"] == {
        "buttons": [{"name": "Đăng nhập", "type": "event", "event": "AUTH_LOGIN", "payload": {}}]
    }


def test_trigger_chatbot_qa_rejects_top_level_qna_mode(monkeypatch):
    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agent-x/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Xin chao",
                "qna_mode": True,
            },
        )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "Invalid request payload.",
        "extra_data": {},
        "state": {},
    }


def test_trigger_chatbot_qa_returns_503_when_agent_returns_none(monkeypatch):
    async def fake_process_message(self, *, message: str, user_id: str, session_id: str, state_updates=None):
        assert state_updates is None
        return None

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.AgentX, "process_message", fake_process_message)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agent-x/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Xin chao",
            },
        )

    assert response.status_code == 503
    assert response.json() == {
        "detail": "AgentX is temporarily unavailable.",
        "extra_data": {},
        "state": {},
    }


def test_trigger_chatbot_qa_rejects_conversation_context(monkeypatch):
    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agent-x/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Xin chao",
                "conversation_context": "Khach vua hoi o luot truoc.",
            },
        )

    assert response.status_code == 400
    assert response.json() == {
        "detail": "Invalid request payload.",
        "extra_data": {},
        "state": {},
    }


def test_stream_chatbot_qa_websocket_keeps_connection_open_after_completed(monkeypatch):
    seen_messages: list[str] = []
    seen_state_updates: list[dict | None] = []

    async def fake_stream_message(self, *, message: str, on_text_delta, user_id: str, session_id: str, state_updates=None):
        seen_messages.append(message)
        seen_state_updates.append(state_updates)
        assert user_id == "user-1"
        assert session_id == "session-1"

        if message == "Xin chao":
            await on_text_delta("Phan hoi 1")
            await on_text_delta(" va phan hoi 2")
            assistant_response = "Phan hoi 1 va phan hoi 2"
        else:
            await on_text_delta("Luot 2")
            assistant_response = "Luot 2"

        return ChatbotQAResponse(
            extra_data=(
                {
                    "attachments": [
                        {
                            "url": "https://example.com/main.jpg",
                            "size": 0,
                            "file_name": "main.jpg",
                            "file_type": "JPG",
                        }
                    ]
                }
                if message == "Xin chao"
                else {}
            ),
            unit_responses=[_build_unit_response(assistant_response=assistant_response)],
        )

    async def fake_get_response_state(self, *, user_id: str, session_id: str):
        assert user_id == "user-1"
        assert session_id == "session-1"
        return {
            "customer_info": {
                "name": "Nguyen Van A",
                "budget": 15000000000,
            },
            "current_stage": "qualification",
            "interested_property_id": ["listing-1", "listing-2"],
        }

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.AgentX, "stream_message", fake_stream_message)
    monkeypatch.setattr(main.AgentX, "get_response_state", fake_get_response_state)

    with TestClient(main.app) as client, client.websocket_connect("/api/v1/agent-x/messages/ws") as websocket:
        websocket.send_json(
            {
                "event": "message",
                "user_id": "user-1",
                "session_id": "session-1",
                "data": "Xin chao",
                "customer_info": {"qna_mode": True},
            }
        )

        first_streaming_event = websocket.receive_json()
        second_streaming_event = websocket.receive_json()
        completed_event = websocket.receive_json()

        assert first_streaming_event["author"] == "AgentX"
        assert second_streaming_event["author"] == "AgentX"
        assert completed_event["author"] == "AgentX"
        assert completed_event["data"] == "Phan hoi 1 va phan hoi 2"
        assert completed_event["state"] == {
            "customer_info": {
                "name": "Nguyen Van A",
                "budget": 15000000000,
            },
            "current_stage": "qualification",
            "interested_property_id": ["listing-1", "listing-2"],
        }
        assert datetime.fromisoformat(first_streaming_event["created_at"])
        assert datetime.fromisoformat(second_streaming_event["created_at"])
        assert datetime.fromisoformat(completed_event["created_at"])

        websocket.send_json(
            {
                "event": "message",
                "user_id": "user-1",
                "session_id": "session-1",
                "data": "Cho toi hoi tiep",
            }
        )

        second_turn_streaming_event = websocket.receive_json()
        second_turn_completed_event = websocket.receive_json()

        assert second_turn_streaming_event["author"] == "AgentX"
        assert second_turn_completed_event["author"] == "AgentX"
        assert second_turn_completed_event["data"] == "Luot 2"

    assert seen_messages == ["Xin chao", "Cho toi hoi tiep"]
    assert seen_state_updates == [{"qna_mode": True}, None]


def test_stream_chatbot_qa_websocket_accepts_qna_mode_in_customer_info(monkeypatch):
    seen_state_updates: list[dict | None] = []

    async def fake_stream_message(self, *, message: str, on_text_delta, user_id: str, session_id: str, state_updates=None):
        seen_state_updates.append(state_updates)
        await on_text_delta("Phan hoi")
        return ChatbotQAResponse(unit_responses=[_build_unit_response(assistant_response="Phan hoi")], extra_data={})

    async def fake_get_response_state(self, *, user_id: str, session_id: str):
        return {"interested_property_id": []}

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.AgentX, "stream_message", fake_stream_message)
    monkeypatch.setattr(main.AgentX, "get_response_state", fake_get_response_state)

    with TestClient(main.app) as client, client.websocket_connect("/api/v1/agent-x/messages/ws") as websocket:
        websocket.send_json(
            {
                "event": "message",
                "user_id": "user-1",
                "session_id": "session-1",
                "data": "Xin chao",
                "customer_info": {"qna_mode": True},
            }
        )

        websocket.receive_json()
        completed_event = websocket.receive_json()

        assert completed_event["data"] == "Phan hoi"
        assert completed_event["state"] == {"interested_property_id": []}

    assert seen_state_updates == [{"qna_mode": True}]


def test_stream_chatbot_qa_websocket_returns_login_button_for_blocked_response(monkeypatch):
    async def fake_stream_message(self, *, message: str, on_text_delta, user_id: str, session_id: str, state_updates=None):
        await on_text_delta("Vui lòng đăng nhập để có thể xem được thông tin này.")
        return ChatbotQAResponse(
            unit_responses=[
                _build_unit_response(assistant_response="Vui lòng đăng nhập để có thể xem được thông tin này.")
            ],
            extra_data={"buttons": [{"name": "Đăng nhập", "type": "event", "event": "AUTH_LOGIN", "payload": {}}]},
            final_response="Vui lòng đăng nhập để có thể xem được thông tin này.",
        )

    async def fake_get_response_state(self, *, user_id: str, session_id: str):
        return {"interested_property_id": []}

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.AgentX, "stream_message", fake_stream_message)
    monkeypatch.setattr(main.AgentX, "get_response_state", fake_get_response_state)

    with TestClient(main.app) as client, client.websocket_connect("/api/v1/agent-x/messages/ws") as websocket:
        websocket.send_json(
            {
                "event": "message",
                "user_id": "user-1",
                "session_id": "session-1",
                "data": "Vinhomes Grand Park còn căn nào?",
            }
        )

        websocket.receive_json()
        completed_event = websocket.receive_json()

        assert completed_event["extra_data"] == {
            "buttons": [{"name": "Đăng nhập", "type": "event", "event": "AUTH_LOGIN", "payload": {}}]
        }


@pytest.mark.parametrize(
    ("payload", "expected_detail"),
    [
        ({"user_id": "user-1", "session_id": "session-1"}, "Invalid request payload."),
        (
            {
                "user_id": "user-1",
                "session_id": "session-1",
                "data": "Xin chao",
                "conversation_context": "Khach vua hoi o luot truoc.",
            },
            "Invalid request payload.",
        ),
        (
            {
                "user_id": "user-1",
                "session_id": "session-1",
                "data": "Xin chao",
                "sale_profile": {"sale_id": "sale-1"},
            },
            "sale_profile is not supported for websocket requests.",
        ),
        (
            {
                "user_id": "user-1",
                "session_id": "session-1",
                "data": "Xin chao",
                "qna_mode": True,
            },
            "Invalid request payload.",
        ),
        (
            {
                "user_id": "user-1",
                "session_id": "session-1",
                "data": "Xin chao",
                "unexpected": True,
            },
            "Invalid request payload.",
        ),
    ],
)
def test_stream_chatbot_qa_websocket_returns_error_for_invalid_payload(monkeypatch, payload, expected_detail):
    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)

    with TestClient(main.app) as client, client.websocket_connect("/api/v1/agent-x/messages/ws") as websocket:
        websocket.send_json(payload)
        error_event = websocket.receive_json()
        assert error_event["detail"] == expected_detail
        assert error_event["code"] == 1008
        with pytest.raises(WebSocketDisconnect) as exc_info:
            websocket.receive_json()
        assert exc_info.value.code == 1008


def test_stream_chatbot_qa_websocket_returns_error_when_agent_returns_none(monkeypatch):
    async def fake_stream_message(self, *, message: str, on_text_delta, user_id: str, session_id: str, state_updates=None):
        assert state_updates is None
        return None

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.AgentX, "stream_message", fake_stream_message)

    with TestClient(main.app) as client, client.websocket_connect("/api/v1/agent-x/messages/ws") as websocket:
        websocket.send_json({"user_id": "user-1", "session_id": "session-1", "data": "Xin chao"})
        error_event = websocket.receive_json()
        assert error_event["detail"] == "AgentX is temporarily unavailable."
        assert error_event["code"] == 1013


def test_stream_chatbot_qa_websocket_returns_error_when_agent_raises(monkeypatch):
    async def fake_stream_message(self, *, message: str, on_text_delta, user_id: str, session_id: str, state_updates=None):
        assert state_updates is None
        raise RuntimeError("boom")

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.AgentX, "stream_message", fake_stream_message)

    with TestClient(main.app) as client, client.websocket_connect("/api/v1/agent-x/messages/ws") as websocket:
        websocket.send_json({"user_id": "user-1", "session_id": "session-1", "data": "Xin chao"})
        error_event = websocket.receive_json()
        assert error_event["detail"] == "Internal server error."
        assert error_event["code"] == 1011
