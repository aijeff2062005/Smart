import main
from fastapi.testclient import TestClient

from src.agents.structured_outputs.buyer_matching_agent import BuyerMatchingFilters, BuyerMatchingQueryPlan
from src.agents.structured_outputs.intent_routing_agent import (
    IntentRoutingOutput,
    IntentRoutingUnit,
    InteractionMode,
    PrimaryIntent,
)
from src.agents.structured_outputs.market_insight_agent import MarketInsightQueryPlan
from src.agents.structured_outputs.property_detail_agent import PropertyDetailFilters, PropertyDetailQueryPlan
from src.schemas.market_insight import (
    MarketInsightProcessResult,
    MarketInsightSemanticCandidate,
    MarketInsightSemanticResolution,
)
from src.schemas.property_detail import PropertyDetailProcessResult, PropertyDetailSemanticResolution


def _build_process_result() -> PropertyDetailProcessResult:
    return PropertyDetailProcessResult(
        semantic_resolution=PropertyDetailSemanticResolution(
            semantic_query="can ho Midtown 8 ty",
            filters={"price_gte": 7600000000, "price_lte": 8400000000},
            milvus_filter_expr="price >= 7600000000 and price <= 8400000000",
            clarification_question=None,
            candidates=[],
        )
    )


def _build_market_insight_process_result() -> MarketInsightProcessResult:
    return MarketInsightProcessResult(
        semantic_resolution=MarketInsightSemanticResolution(
            semantic_query="so sánh giá căn hộ Quận 1 và Thủ Đức năm 2025",
            alternate_queries=["căn hộ Quận 1 năm 2025", "căn hộ Thủ Đức năm 2025"],
            clarification_question=None,
            candidates=[
                MarketInsightSemanticCandidate(
                    id=1,
                    content="Tiêu đề: Quận 1\nChủ đề: Giá căn hộ\nNội dung: Mặt bằng giá tiếp tục ở mức cao.",
                    title="Quận 1",
                    topic="Giá căn hộ",
                    body="Mặt bằng giá tiếp tục ở mức cao.",
                    semantic_score=0.81,
                )
            ],
        )
    )


def test_trigger_intent_routing_agent_returns_structured_response(monkeypatch):
    async def fake_process_message(self, *, message: str, user_id: str, session_id: str):
        assert message == "Can nay gia bao nhieu?"
        assert user_id == "user-1"
        assert session_id == "session-1"
        return IntentRoutingOutput(
            routing_units=[
                IntentRoutingUnit(
                    primary_intent=PrimaryIntent.PROPERTY_DETAIL,
                    interaction_mode=InteractionMode.CONTEXTUAL_FOLLOWUP,
                    normalized_user_query="Kiem tra gia can dang duoc nhac toi.",
                    reasoning_brief="Nguoi dung hoi tiep ve mot can cu the.",
                )
            ]
        )

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.IntentRoutingAgent, "process_message", fake_process_message)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agents/intent-routing/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Can nay gia bao nhieu?",
                "customer_info": {"segment": "vip"},
                "sale_profile": {"sale_id": "sale-1"},
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "user_id": "user-1",
        "session_id": "session-1",
        "routing": {
            "skip_downstream_response": False,
            "routing_units": [
                {
                    "primary_intent": "property_detail",
                    "interaction_mode": "contextual_followup",
                    "normalized_user_query": "Kiem tra gia can dang duoc nhac toi.",
                    "reasoning_brief": "Nguoi dung hoi tiep ve mot can cu the.",
                }
            ]
        },
        "extra_data": {},
        "state": {},
    }


def test_trigger_general_conversation_agent_returns_text_response(monkeypatch):
    async def fake_process_message(self, *, message: str, user_id: str, session_id: str):
        assert message == "Xin chao"
        return "Chao ban!"

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.GeneralConversationAgent, "process_message", fake_process_message)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agents/general-conversation/messages",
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
        "response": "Chao ban!",
        "extra_data": {},
        "state": {},
    }


def test_trigger_property_detail_query_plan_returns_structured_plan(monkeypatch):
    async def fake_understand_query(self, *, message: str, user_id: str, session_id: str):
        assert message == "Cho toi thong tin can Midtown 8 ty"
        return PropertyDetailQueryPlan(
            semantic_query="can ho Midtown 8 ty",
            filters=PropertyDetailFilters(
                price_gte=7600000000,
                price_lte=8400000000,
            ),
            clarification_question=None,
        )

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.PropertyDetailAgent, "understand_query", fake_understand_query)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agents/property-detail/query-plan",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Cho toi thong tin can Midtown 8 ty",
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "user_id": "user-1",
        "session_id": "session-1",
        "query_plan": {
            "reference_listing_id": None,
            "semantic_query": "can ho Midtown 8 ty",
            "filters": {
                "price_gte": 7600000000,
                "price_lte": 8400000000,
                "listing_type": None,
                "size_gte": None,
                "size_lte": None,
                "rooms_gte": None,
                "rooms_lte": None,
                "floors_gte": None,
                "floors_lte": None,
                "toilets_gte": None,
                "toilets_lte": None,
                "property_type": None,
                "apartment_type": None,
                "house_type": None,
                "land_type": None,
                "commercial_type": None,
                "property_direction": None,
                "balcony_direction": None,
                "furnishing_status": None,
                "legal_information": None,
                "province_name": None,
                "district_name": None,
                "ward_name": None,
            },
            "clarification_question": None,
        },
        "extra_data": {},
        "state": {},
    }


def test_trigger_buyer_matching_query_plan_returns_structured_plan(monkeypatch):
    async def fake_understand_query(self, *, message: str, user_id: str, session_id: str):
        assert message == "Mình cần căn 2 phòng ngủ, ngân sách 3 tỷ"
        return BuyerMatchingQueryPlan(
            semantic_query="căn hộ 2 phòng ngủ để ở dưới 3 tỷ",
            filters=BuyerMatchingFilters(
                price_lte=3000000000,
                rooms_gte=2,
                rooms_lte=2,
            ),
            clarification_question=None,
        )

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.BuyerMatchingAgent, "understand_query", fake_understand_query)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agents/buyer-matching/query-plan",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Mình cần căn 2 phòng ngủ, ngân sách 3 tỷ",
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "user_id": "user-1",
        "session_id": "session-1",
        "query_plan": {
            "reference_listing_id": None,
            "semantic_query": "căn hộ 2 phòng ngủ để ở dưới 3 tỷ",
            "filters": {
                "price_gte": None,
                "price_lte": 3000000000,
                "listing_type": None,
                "size_gte": None,
                "size_lte": None,
                "rooms_gte": 2,
                "rooms_lte": 2,
                "floors_gte": None,
                "floors_lte": None,
                "toilets_gte": None,
                "toilets_lte": None,
                "property_type": None,
                "apartment_type": None,
                "house_type": None,
                "land_type": None,
                "commercial_type": None,
                "property_direction": None,
                "balcony_direction": None,
                "furnishing_status": None,
                "legal_information": None,
                "province_name": None,
                "district_name": None,
                "ward_name": None,
            },
            "clarification_question": None,
        },
        "extra_data": {},
        "state": {},
    }


def test_trigger_property_detail_response_agent_returns_text(monkeypatch):
    async def fake_process_message(
        self,
        *,
        message: str,
        process_result,
        user_id: str,
        session_id: str,
    ):
        assert message == "Can nay gia bao nhieu?"
        assert user_id == "user-1"
        assert session_id == "session-1"
        assert process_result == _build_process_result().model_dump()
        return "Can nay dang trong tam gia 8 ty."

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.PropertyDetailResponseAgent, "process_message", fake_process_message)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agents/property-detail-response/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Can nay gia bao nhieu?",
                "process_result": _build_process_result().model_dump(),
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "user_id": "user-1",
        "session_id": "session-1",
        "response": "Can nay dang trong tam gia 8 ty.",
        "extra_data": {},
        "state": {},
    }


def test_trigger_market_insight_query_plan_returns_structured_plan(monkeypatch):
    async def fake_understand_query(self, *, message: str, user_id: str, session_id: str):
        assert message == "So sánh giá căn hộ Quận 1 và Thủ Đức năm 2025"
        return MarketInsightQueryPlan(
            semantic_query="so sánh giá căn hộ Quận 1 và Thủ Đức năm 2025",
            analysis_goal="so sánh thị trường căn hộ",
            target_locations=["Quận 1", "Thủ Đức"],
            target_segments=["căn hộ"],
            target_periods=["năm 2025"],
            focus_metrics=["giá và mặt bằng giá"],
            alternate_queries=["căn hộ Quận 1 năm 2025", "căn hộ Thủ Đức năm 2025"],
            clarification_question=None,
        )

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.MarketInsightAgent, "understand_query", fake_understand_query)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agents/market-insight/query-plan",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "So sánh giá căn hộ Quận 1 và Thủ Đức năm 2025",
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "user_id": "user-1",
        "session_id": "session-1",
        "query_plan": {
            "semantic_query": "so sánh giá căn hộ Quận 1 và Thủ Đức năm 2025",
            "analysis_goal": "so sánh thị trường căn hộ",
            "target_locations": ["Quận 1", "Thủ Đức"],
            "target_segments": ["căn hộ"],
            "target_periods": ["năm 2025"],
            "focus_metrics": ["giá và mặt bằng giá"],
            "alternate_queries": ["căn hộ Quận 1 năm 2025", "căn hộ Thủ Đức năm 2025"],
            "clarification_question": None,
        },
        "extra_data": {},
        "state": {},
    }


def test_trigger_market_insight_query_result_returns_process_result(monkeypatch):
    async def fake_query_message(self, *, message: str, user_id: str, session_id: str):
        assert message == "So sánh giá căn hộ Quận 1 và Thủ Đức năm 2025"
        assert user_id == "user-1"
        assert session_id == "session-1"
        return _build_market_insight_process_result()

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.MarketInsightAgent, "query_message", fake_query_message)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agents/market-insight/query-result",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "So sánh giá căn hộ Quận 1 và Thủ Đức năm 2025",
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "user_id": "user-1",
        "session_id": "session-1",
        "process_result": {
            "semantic_resolution": {
                "semantic_query": "so sánh giá căn hộ Quận 1 và Thủ Đức năm 2025",
                "alternate_queries": ["căn hộ Quận 1 năm 2025", "căn hộ Thủ Đức năm 2025"],
                "clarification_question": None,
                "candidates": [
                    {
                        "id": 1,
                        "content": "Tiêu đề: Quận 1 Chủ đề: Giá căn hộ Nội dung: Mặt bằng giá tiếp tục ở mức cao.",
                        "title": "Quận 1",
                        "topic": "Giá căn hộ",
                        "body": "Mặt bằng giá tiếp tục ở mức cao.",
                        "semantic_score": 0.81,
                    }
                ],
            }
        },
        "extra_data": {},
        "state": {},
    }


def test_trigger_market_insight_response_agent_returns_text(monkeypatch):
    async def fake_process_message(
        self,
        *,
        message: str,
        process_result,
        user_id: str,
        session_id: str,
    ):
        assert message == "Tóm tắt nhanh giúp tôi"
        assert user_id == "user-1"
        assert session_id == "session-1"
        assert process_result == _build_market_insight_process_result().model_dump()
        return "Quận 1 giữ mặt bằng giá cao hơn, còn Thủ Đức có dư địa tốt hơn."

    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)
    monkeypatch.setattr(main.MarketInsightResponseAgent, "process_message", fake_process_message)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agents/market-insight-response/messages",
            json={
                "user_id": "user-1",
                "session_id": "session-1",
                "message": "Tóm tắt nhanh giúp tôi",
                "process_result": _build_market_insight_process_result().model_dump(),
            },
        )

    assert response.status_code == 200
    assert response.json() == {
        "user_id": "user-1",
        "session_id": "session-1",
        "response": "Quận 1 giữ mặt bằng giá cao hơn, còn Thủ Đức có dư địa tốt hơn.",
        "extra_data": {},
        "state": {},
    }


def test_trigger_general_conversation_agent_returns_400_for_invalid_payload(monkeypatch):
    monkeypatch.setattr(main, "initialize_agentops", lambda: None)
    monkeypatch.setattr(main, "shutdown_agentops", lambda: None)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/v1/agents/general-conversation/messages",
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
