from typing import TYPE_CHECKING, Any

__all__ = [
    "ChatbotQAResponse",
    "ChatbotQAUnitResponse",
    "IntentRoutingOutput",
    "IntentRoutingUnit",
    "InteractionMode",
    "LeasingSupporterInfo",
    "LeasingSupporterOutput",
    "MarketInsightQueryPlan",
    "PrimaryIntent",
    "PropertyDetailFilters",
    "PropertyDetailQueryPlan",
    "PropertyDetailSemanticCandidate",
    "PropertyDetailSemanticResolution",
    "RentingMatchingFilters",
    "RentingMatchingQueryPlan",
    "SellingSupporterInfo",
    "SellingSupporterOutput",
]


if TYPE_CHECKING:
    from .chatbot_qa import ChatbotQAResponse, ChatbotQAUnitResponse
    from .intent_routing_agent import IntentRoutingOutput, IntentRoutingUnit, InteractionMode, PrimaryIntent
    from .leasing_supporter_agent import LeasingSupporterInfo, LeasingSupporterOutput
    from .market_insight_agent import MarketInsightQueryPlan
    from .property_detail_agent import (
        PropertyDetailFilters,
        PropertyDetailQueryPlan,
        PropertyDetailSemanticCandidate,
        PropertyDetailSemanticResolution,
    )
    from .renting_matching_agent import RentingMatchingFilters, RentingMatchingQueryPlan
    from .selling_supporter_agent import SellingSupporterInfo, SellingSupporterOutput


def __getattr__(name: str) -> Any:
    if name in {"ChatbotQAResponse", "ChatbotQAUnitResponse"}:
        from .chatbot_qa import ChatbotQAResponse, ChatbotQAUnitResponse

        return {"ChatbotQAResponse": ChatbotQAResponse, "ChatbotQAUnitResponse": ChatbotQAUnitResponse}[name]
    if name in {"InteractionMode", "IntentRoutingOutput", "IntentRoutingUnit", "PrimaryIntent"}:
        from .intent_routing_agent import IntentRoutingOutput, IntentRoutingUnit, InteractionMode, PrimaryIntent

        return {
            "InteractionMode": InteractionMode,
            "IntentRoutingOutput": IntentRoutingOutput,
            "IntentRoutingUnit": IntentRoutingUnit,
            "PrimaryIntent": PrimaryIntent,
        }[name]
    if name in {
        "MarketInsightQueryPlan",
    }:
        from .market_insight_agent import MarketInsightQueryPlan

        return {
            "MarketInsightQueryPlan": MarketInsightQueryPlan,
        }[name]
    if name in {
        "PropertyDetailFilters",
        "PropertyDetailQueryPlan",
        "PropertyDetailSemanticCandidate",
        "PropertyDetailSemanticResolution",
    }:
        from .property_detail_agent import (
            PropertyDetailFilters,
            PropertyDetailQueryPlan,
            PropertyDetailSemanticCandidate,
            PropertyDetailSemanticResolution,
        )

        return {
            "PropertyDetailFilters": PropertyDetailFilters,
            "PropertyDetailQueryPlan": PropertyDetailQueryPlan,
            "PropertyDetailSemanticCandidate": PropertyDetailSemanticCandidate,
            "PropertyDetailSemanticResolution": PropertyDetailSemanticResolution,
        }[name]
    if name in {
        "RentingMatchingFilters",
        "RentingMatchingQueryPlan",
    }:
        from .renting_matching_agent import RentingMatchingFilters, RentingMatchingQueryPlan

        return {
            "RentingMatchingFilters": RentingMatchingFilters,
            "RentingMatchingQueryPlan": RentingMatchingQueryPlan,
        }[name]
    if name in {
        "LeasingSupporterInfo",
        "LeasingSupporterOutput",
    }:
        from .leasing_supporter_agent import LeasingSupporterInfo, LeasingSupporterOutput

        return {
            "LeasingSupporterInfo": LeasingSupporterInfo,
            "LeasingSupporterOutput": LeasingSupporterOutput,
        }[name]
    if name in {
        "SellingSupporterInfo",
        "SellingSupporterOutput",
    }:
        from .selling_supporter_agent import SellingSupporterInfo, SellingSupporterOutput

        return {
            "SellingSupporterInfo": SellingSupporterInfo,
            "SellingSupporterOutput": SellingSupporterOutput,
        }[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
