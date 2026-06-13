from fastapi import HTTPException, Request, status

from src.agents.agent_x import AgentX
from src.agents.buyer_matching_agent import BuyerMatchingAgent, BuyerMatchingResponseAgent
from src.agents.general_conversation_agent import GeneralConversationAgent
from src.agents.intent_routing_agent import IntentRoutingAgent
from src.agents.leasing_supporter_agent import LeasingSupporterAgent
from src.agents.market_insight_agent import MarketInsightAgent, MarketInsightResponseAgent
from src.agents.out_of_scope_agent import OutOfScopeAgent
from src.agents.property_detail_agent import PropertyDetailAgent, PropertyDetailResponseAgent
from src.agents.renting_matching_agent import RentingMatchingAgent, RentingMatchingResponseAgent
from src.agents.selling_supporter_agent import SellingSupporterAgent


def _get_state_agent(request: Request, attribute_name: str, service_name: str):
    agent = getattr(request.app.state, attribute_name, None)
    if agent is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"{service_name} service is not available.",
        )
    return agent


def get_agent_x_agent(request: Request) -> AgentX:
    return _get_state_agent(request, "agent_x_agent", "AgentX")


def get_intent_routing_agent(request: Request) -> IntentRoutingAgent:
    return _get_state_agent(request, "intent_routing_agent", "IntentRoutingAgent")


def get_general_conversation_agent(request: Request) -> GeneralConversationAgent:
    return _get_state_agent(request, "general_conversation_agent", "GeneralConversationAgent")


def get_buyer_matching_agent(request: Request) -> BuyerMatchingAgent:
    return _get_state_agent(request, "buyer_matching_agent", "BuyerMatchingAgent")


def get_buyer_matching_response_agent(request: Request) -> BuyerMatchingResponseAgent:
    return _get_state_agent(request, "buyer_matching_response_agent", "BuyerMatchingResponseAgent")


def get_renting_matching_agent(request: Request) -> RentingMatchingAgent:
    return _get_state_agent(request, "renting_matching_agent", "RentingMatchingAgent")


def get_renting_matching_response_agent(request: Request) -> RentingMatchingResponseAgent:
    return _get_state_agent(request, "renting_matching_response_agent", "RentingMatchingResponseAgent")


def get_market_insight_agent(request: Request) -> MarketInsightAgent:
    return _get_state_agent(request, "market_insight_agent", "MarketInsightAgent")


def get_market_insight_response_agent(request: Request) -> MarketInsightResponseAgent:
    return _get_state_agent(request, "market_insight_response_agent", "MarketInsightResponseAgent")


def get_out_of_scope_agent(request: Request) -> OutOfScopeAgent:
    return _get_state_agent(request, "out_of_scope_agent", "OutOfScopeAgent")


def get_property_detail_agent(request: Request) -> PropertyDetailAgent:
    return _get_state_agent(request, "property_detail_agent", "PropertyDetailAgent")


def get_property_detail_response_agent(request: Request) -> PropertyDetailResponseAgent:
    return _get_state_agent(request, "property_detail_response_agent", "PropertyDetailResponseAgent")


def get_selling_supporter_agent(request: Request) -> SellingSupporterAgent:
    return _get_state_agent(request, "selling_supporter_agent", "SellingSupporterAgent")


def get_leasing_supporter_agent(request: Request) -> LeasingSupporterAgent:
    return _get_state_agent(request, "leasing_supporter_agent", "LeasingSupporterAgent")
