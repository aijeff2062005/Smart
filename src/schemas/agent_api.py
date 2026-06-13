from typing import Any

from pydantic import Field

from src.agents.structured_outputs.buyer_matching_agent import BuyerMatchingQueryPlan
from src.agents.structured_outputs.intent_routing_agent import IntentRoutingOutput
from src.agents.structured_outputs.leasing_supporter_agent import LeasingSupporterOutput
from src.agents.structured_outputs.market_insight_agent import MarketInsightQueryPlan
from src.agents.structured_outputs.property_detail_agent import PropertyDetailQueryPlan
from src.agents.structured_outputs.renting_matching_agent import RentingMatchingQueryPlan
from src.agents.structured_outputs.selling_supporter_agent import SellingSupporterOutput
from src.schemas.common import BaseApiRequest, BaseApiResponse
from src.schemas.market_insight import MarketInsightProcessResult
from src.schemas.property_detail import PropertyDetailProcessResult


class AgentMessageRequest(BaseApiRequest):
    pass


class TextAgentResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    response: str = Field(
        description="Plain-text response returned by the selected agent.",
        examples=["Mình hiểu rồi. Bạn muốn mình kiểm tra thêm giá hay diện tích của căn này?"],
    )


class IntentRoutingAgentResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    routing: IntentRoutingOutput = Field(
        description="Structured routing decision for the submitted message.",
    )


class BuyerMatchingQueryPlanResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    query_plan: BuyerMatchingQueryPlan = Field(
        description="Structured understanding result produced by BuyerMatchingAgent.",
    )


class BuyerMatchingProcessResultResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    process_result: PropertyDetailProcessResult = Field(
        description="Structured buyer-matching retrieval result including semantic candidate facts.",
    )


class RentingMatchingQueryPlanResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    query_plan: RentingMatchingQueryPlan = Field(
        description="Structured understanding result produced by RentingMatchingAgent.",
    )


class RentingMatchingProcessResultResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    process_result: PropertyDetailProcessResult = Field(
        description="Structured renting-matching retrieval result including semantic candidate facts.",
    )


class PropertyDetailQueryPlanResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    query_plan: PropertyDetailQueryPlan = Field(
        description="Structured understanding result produced by PropertyDetailAgent.",
    )


class MarketInsightQueryPlanResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    query_plan: MarketInsightQueryPlan = Field(
        description="Structured understanding result produced by MarketInsightAgent.",
    )


class PropertyDetailProcessResultResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    process_result: PropertyDetailProcessResult = Field(
        description="Structured property-detail retrieval result including semantic candidate facts.",
    )


class MarketInsightProcessResultResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    process_result: MarketInsightProcessResult = Field(
        description="Structured market-insight retrieval result including semantic snippets used for final answering.",
    )


class SellingSupporterOutputResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    output: SellingSupporterOutput = Field(
        description="Structured seller-side intake output produced by SellingSupporterAgent.",
    )


class LeasingSupporterOutputResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    output: LeasingSupporterOutput = Field(
        description="Structured landlord-side lease intake output produced by LeasingSupporterAgent.",
    )


class PropertyDetailResponseAgentRequest(BaseApiRequest):
    message: str = Field(
        description="Latest user message that should be answered using the provided property-detail context.",
        min_length=1,
        examples=["Căn này có mấy phòng ngủ và giá bao nhiêu?"],
    )
    process_result: dict[str, Any] = Field(
        description=(
            "Precomputed property-detail response context. Pass the `process_result` object returned by "
            "the property-detail query-result endpoint directly into this field."
        ),
        examples=[
            {
                "semantic_resolution": {
                    "clarification_question": None,
                    "key_facts": [
                        {
                            "subject": "ban can ho Midtown Phu My Hung",
                            "project_name": "Midtown",
                            "area_name": "Quan 7",
                            "price": 8000000000,
                            "rooms": 2,
                        }
                    ],
                }
            },
            {},
        ],
    )


class MarketInsightResponseAgentRequest(BaseApiRequest):
    message: str = Field(
        description="Latest user message that should be answered using the provided market-insight context.",
        min_length=1,
        examples=["So sánh giá căn hộ Quận 1 và Thủ Đức năm 2025."],
    )
    process_result: dict[str, Any] = Field(
        description=(
            "Precomputed market-insight response context. Pass the `process_result` object returned by "
            "the market-insight query-result endpoint directly into this field."
        ),
        examples=[
            {
                "semantic_resolution": {
                    "semantic_query": "so sánh giá căn hộ Quận 1 và Thủ Đức năm 2025",
                    "alternate_queries": ["căn hộ Quận 1 năm 2025"],
                    "clarification_question": None,
                    "candidates": [
                        {
                            "id": 1,
                            "content": "Tiêu đề: Quận 1\nChủ đề: Giá căn hộ\nNội dung: ...",
                            "title": "Quận 1",
                            "topic": "Giá căn hộ",
                            "body": "Mặt bằng giá tiếp tục ở mức cao.",
                            "semantic_score": 0.81,
                        }
                    ],
                }
            },
            {},
        ],
    )
