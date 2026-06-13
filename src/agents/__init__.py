from typing import TYPE_CHECKING

from .baselines import AgentConfig, BaseAgent, BaseRuntime

if TYPE_CHECKING:
    from .agent_x import AgentX
    from .buyer_matching_agent import BuyerMatchingAgent, BuyerMatchingResponseAgent
    from .chatbot_qa_agent import ChatbotQAAgent
    from .context_compaction_agent import ContextCompactionAgent
    from .customer_info_collector_agent import CustomerInfoCollectorAgent
    from .domain_parallel_agent import DomainParallelAgent
    from .general_conversation_agent import GeneralConversationAgent
    from .intent_routing_agent import IntentRoutingAgent
    from .leasing_supporter_agent import (
        LeasingSupporterAgent,
        LeasingSupporterExtractorAgent,
        LeasingSupporterResponseAgent,
    )
    from .market_insight_agent import MarketInsightAgent, MarketInsightResponseAgent
    from .out_of_scope_agent import OutOfScopeAgent
    from .property_detail_agent import PropertyDetailAgent, PropertyDetailResponseAgent
    from .renting_matching_agent import RentingMatchingAgent, RentingMatchingResponseAgent
    from .response_composer_agent import ResponseComposerAgent
    from .selling_supporter_agent import (
        SellingSupporterAgent,
        SellingSupporterExtractorAgent,
        SellingSupporterResponseAgent,
    )

__all__ = [
    "AgentConfig",
    "AgentX",
    "BaseAgent",
    "BaseRuntime",
    "BuyerMatchingAgent",
    "BuyerMatchingResponseAgent",
    "ChatbotQAAgent",
    "ContextCompactionAgent",
    "CustomerInfoCollectorAgent",
    "DomainParallelAgent",
    "GeneralConversationAgent",
    "IntentRoutingAgent",
    "LeasingSupporterAgent",
    "LeasingSupporterExtractorAgent",
    "LeasingSupporterResponseAgent",
    "MarketInsightAgent",
    "MarketInsightResponseAgent",
    "OutOfScopeAgent",
    "PropertyDetailAgent",
    "PropertyDetailResponseAgent",
    "RentingMatchingAgent",
    "RentingMatchingResponseAgent",
    "ResponseComposerAgent",
    "SellingSupporterAgent",
    "SellingSupporterExtractorAgent",
    "SellingSupporterResponseAgent",
]


def __getattr__(name: str):
    if name == "AgentX":
        from .agent_x import AgentX

        return AgentX
    if name == "ChatbotQAAgent":
        from .chatbot_qa_agent import ChatbotQAAgent

        return ChatbotQAAgent
    if name == "ContextCompactionAgent":
        from .context_compaction_agent import ContextCompactionAgent

        return ContextCompactionAgent
    if name == "CustomerInfoCollectorAgent":
        from .customer_info_collector_agent import CustomerInfoCollectorAgent

        return CustomerInfoCollectorAgent
    if name == "BuyerMatchingAgent":
        from .buyer_matching_agent import BuyerMatchingAgent

        return BuyerMatchingAgent
    if name == "BuyerMatchingResponseAgent":
        from .buyer_matching_agent import BuyerMatchingResponseAgent

        return BuyerMatchingResponseAgent
    if name == "GeneralConversationAgent":
        from .general_conversation_agent import GeneralConversationAgent

        return GeneralConversationAgent
    if name == "DomainParallelAgent":
        from .domain_parallel_agent import DomainParallelAgent

        return DomainParallelAgent
    if name == "IntentRoutingAgent":
        from .intent_routing_agent import IntentRoutingAgent

        return IntentRoutingAgent
    if name == "LeasingSupporterAgent":
        from .leasing_supporter_agent import LeasingSupporterAgent

        return LeasingSupporterAgent
    if name == "LeasingSupporterExtractorAgent":
        from .leasing_supporter_agent import LeasingSupporterExtractorAgent

        return LeasingSupporterExtractorAgent
    if name == "LeasingSupporterResponseAgent":
        from .leasing_supporter_agent import LeasingSupporterResponseAgent

        return LeasingSupporterResponseAgent
    if name == "MarketInsightAgent":
        from .market_insight_agent import MarketInsightAgent

        return MarketInsightAgent
    if name == "MarketInsightResponseAgent":
        from .market_insight_agent import MarketInsightResponseAgent

        return MarketInsightResponseAgent
    if name == "OutOfScopeAgent":
        from .out_of_scope_agent import OutOfScopeAgent

        return OutOfScopeAgent
    if name == "PropertyDetailAgent":
        from .property_detail_agent import PropertyDetailAgent

        return PropertyDetailAgent
    if name == "PropertyDetailResponseAgent":
        from .property_detail_agent import PropertyDetailResponseAgent

        return PropertyDetailResponseAgent
    if name == "RentingMatchingAgent":
        from .renting_matching_agent import RentingMatchingAgent

        return RentingMatchingAgent
    if name == "RentingMatchingResponseAgent":
        from .renting_matching_agent import RentingMatchingResponseAgent

        return RentingMatchingResponseAgent
    if name == "SellingSupporterAgent":
        from .selling_supporter_agent import SellingSupporterAgent

        return SellingSupporterAgent
    if name == "SellingSupporterExtractorAgent":
        from .selling_supporter_agent import SellingSupporterExtractorAgent

        return SellingSupporterExtractorAgent
    if name == "SellingSupporterResponseAgent":
        from .selling_supporter_agent import SellingSupporterResponseAgent

        return SellingSupporterResponseAgent
    if name == "ResponseComposerAgent":
        from .response_composer_agent import ResponseComposerAgent

        return ResponseComposerAgent
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
