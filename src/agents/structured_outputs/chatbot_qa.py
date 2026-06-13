from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.agents.structured_outputs.intent_routing_agent import IntentRoutingUnit, PrimaryIntent

_AGENT_NAMES_BY_INTENT = {
    PrimaryIntent.BUYER_MATCHING: "BuyerMatchingAgent",
    PrimaryIntent.RENTING_MATCHING: "RentingMatchingAgent",
    PrimaryIntent.PROPERTY_DETAIL: "PropertyDetailAgent",
    PrimaryIntent.MARKET_INSIGHT: "MarketInsightAgent",
    PrimaryIntent.SELLING_SUPPORTER: "SellingSupporterAgent",
    PrimaryIntent.LEASING_SUPPORTER: "LeasingSupporterAgent",
    PrimaryIntent.GENERAL_CONVERSATION: "GeneralConversationAgent",
    PrimaryIntent.OUT_OF_SCOPE: "OutOfScopeAgent",
}


def resolve_chatbot_unit_agent_name(primary_intent: PrimaryIntent) -> str:
    return _AGENT_NAMES_BY_INTENT[primary_intent]


class ChatbotQAUnitResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    unit_index: int = Field(
        description="Zero-based index of the routing unit in the original routing output.",
    )
    routing_unit: IntentRoutingUnit = Field(
        description="Routing metadata for this execution unit.",
    )
    assistant_response: str = Field(
        description="Plain-text response returned by the downstream agent for this unit.",
    )

    @property
    def agent_name(self) -> str:
        return resolve_chatbot_unit_agent_name(self.routing_unit.primary_intent)

    def to_routing_summary(self) -> dict[str, str | int]:
        return {
            "unit_index": self.unit_index,
            "agent_name": self.agent_name,
            "primary_intent": self.routing_unit.primary_intent.value,
            "interaction_mode": self.routing_unit.interaction_mode.value,
            "normalized_user_query": self.routing_unit.normalized_user_query,
            "reasoning_brief": self.routing_unit.reasoning_brief,
        }


class ChatbotQAResponse(BaseModel):
    extra_data: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional structured metadata that should be returned to API clients.",
    )
    unit_responses: list[ChatbotQAUnitResponse] = Field(
        description=(
            "Ordered downstream responses, one per routing unit. Empty when the turn intentionally skips "
            "the QA/domain branch and is answered from composer-only guidance."
        ),
    )
    final_response: str | None = Field(
        default=None,
        description="Final response returned to the user after optional cross-unit composition.",
    )
