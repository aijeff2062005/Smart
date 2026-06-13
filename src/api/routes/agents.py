import logging

from fastapi import APIRouter, Depends, HTTPException, status

from src.agents.buyer_matching_agent import BuyerMatchingAgent, BuyerMatchingResponseAgent
from src.agents.general_conversation_agent import GeneralConversationAgent
from src.agents.intent_routing_agent import IntentRoutingAgent
from src.agents.leasing_supporter_agent import LeasingSupporterAgent
from src.agents.market_insight_agent import MarketInsightAgent, MarketInsightResponseAgent
from src.agents.out_of_scope_agent import OutOfScopeAgent
from src.agents.property_detail_agent import PropertyDetailAgent, PropertyDetailResponseAgent
from src.agents.renting_matching_agent import RentingMatchingAgent, RentingMatchingResponseAgent
from src.agents.selling_supporter_agent import SellingSupporterAgent
from src.api.dependencies import (
    get_buyer_matching_agent,
    get_buyer_matching_response_agent,
    get_general_conversation_agent,
    get_intent_routing_agent,
    get_leasing_supporter_agent,
    get_market_insight_agent,
    get_market_insight_response_agent,
    get_out_of_scope_agent,
    get_property_detail_agent,
    get_property_detail_response_agent,
    get_renting_matching_agent,
    get_renting_matching_response_agent,
    get_selling_supporter_agent,
)
from src.schemas.agent_api import (
    AgentMessageRequest,
    BuyerMatchingProcessResultResponse,
    BuyerMatchingQueryPlanResponse,
    IntentRoutingAgentResponse,
    LeasingSupporterOutputResponse,
    MarketInsightProcessResultResponse,
    MarketInsightQueryPlanResponse,
    MarketInsightResponseAgentRequest,
    PropertyDetailProcessResultResponse,
    PropertyDetailQueryPlanResponse,
    PropertyDetailResponseAgentRequest,
    RentingMatchingProcessResultResponse,
    RentingMatchingQueryPlanResponse,
    SellingSupporterOutputResponse,
    TextAgentResponse,
)
from src.schemas.webhook import WebhookErrorResponse
from src.utils.logging_utils import (
    preview_text,
    summarize_mapping_keys,
    summarize_payload_for_log,
    summarize_process_result,
    summarize_query_plan,
    summarize_routing_units,
)

router = APIRouter(prefix="/api/v1/agents")
logger = logging.getLogger(__name__)


def _log_api_payload(
    *,
    direction: str,
    endpoint: str,
    user_id: str,
    session_id: str,
    payload: dict,
) -> None:
    logger.debug(
        "API %s payload_summary | endpoint=%s | user_id=%s | session_id=%s | %s",
        direction,
        endpoint,
        user_id,
        session_id,
        summarize_payload_for_log(payload),
    )


def _log_agent_api_request(endpoint: str, payload: AgentMessageRequest) -> None:
    logger.info(
        "API request | endpoint=%s | user_id=%s | session_id=%s | message=%s | customer_info_keys=%s | sale_profile_keys=%s",
        endpoint,
        payload.user_id,
        payload.session_id,
        preview_text(payload.message),
        summarize_mapping_keys(payload.customer_info),
        summarize_mapping_keys(payload.sale_profile),
    )
    _log_api_payload(
        direction="request",
        endpoint=endpoint,
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=payload.model_dump(mode="json"),
    )


def _log_response_agent_api_request(endpoint: str, payload: PropertyDetailResponseAgentRequest) -> None:
    logger.info(
        "API request | endpoint=%s | user_id=%s | session_id=%s | message=%s | process_result_keys=%s",
        endpoint,
        payload.user_id,
        payload.session_id,
        preview_text(payload.message),
        summarize_mapping_keys(payload.process_result),
    )
    _log_api_payload(
        direction="request",
        endpoint=endpoint,
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=payload.model_dump(mode="json"),
    )


def _build_text_response(*, response_text: str | None, unavailable_detail: str) -> str:
    if response_text is None or not response_text.strip():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=unavailable_detail,
        )
    return response_text.strip()


COMMON_ERROR_RESPONSES = {
    400: {"model": WebhookErrorResponse, "description": "Bad Request"},
    500: {"model": WebhookErrorResponse, "description": "Internal Server Error"},
    503: {"model": WebhookErrorResponse, "description": "Service Unavailable"},
}


@router.post(
    "/intent-routing/messages",
    response_model=IntentRoutingAgentResponse,
    status_code=status.HTTP_200_OK,
    tags=["IntentRoutingAgent"],
    summary="Run the intent router on a single user message",
    description=(
        "Use this endpoint when product or QA wants to inspect the raw routing decision before the chatbot QA flow "
        "dispatches downstream agents. The response contains the ordered routing units exactly as the "
        "IntentRoutingAgent produced them."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_intent_routing_agent(
    payload: AgentMessageRequest,
    agent: IntentRoutingAgent = Depends(get_intent_routing_agent),
) -> IntentRoutingAgentResponse:
    _log_agent_api_request("intent_routing_messages", payload)
    routing_output = await agent.process_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    if routing_output is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="IntentRoutingAgent is temporarily unavailable.",
        )

    logger.info(
        "API response | endpoint=intent_routing_messages | user_id=%s | session_id=%s | routing=%s",
        payload.user_id,
        payload.session_id,
        summarize_routing_units(routing_output),
    )
    response_payload = IntentRoutingAgentResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        routing=routing_output,
    )
    _log_api_payload(
        direction="response",
        endpoint="intent_routing_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/general-conversation/messages",
    response_model=TextAgentResponse,
    status_code=status.HTTP_200_OK,
    tags=["GeneralConversationAgent"],
    summary="Run the general-conversation agent",
    description=(
        "Use this endpoint to test greetings, thanks, and other lightweight non-business messages directly "
        "without going through the chatbot QA orchestration."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_general_conversation_agent(
    payload: AgentMessageRequest,
    agent: GeneralConversationAgent = Depends(get_general_conversation_agent),
) -> TextAgentResponse:
    _log_agent_api_request("general_conversation_messages", payload)
    response_text = await agent.process_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    response_body = _build_text_response(
        response_text=response_text,
        unavailable_detail="GeneralConversationAgent is temporarily unavailable.",
    )
    logger.info(
        "API response | endpoint=general_conversation_messages | user_id=%s | session_id=%s | response=%s",
        payload.user_id,
        payload.session_id,
        preview_text(response_body),
    )
    response_payload = TextAgentResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=response_body,
    )
    _log_api_payload(
        direction="response",
        endpoint="general_conversation_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/out-of-scope/messages",
    response_model=TextAgentResponse,
    status_code=status.HTTP_200_OK,
    tags=["OutOfScopeAgent"],
    summary="Run the out-of-scope fallback agent",
    description=(
        "Use this endpoint to test how unsupported requests are declined and redirected back to supported "
        "real-estate topics."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_out_of_scope_agent(
    payload: AgentMessageRequest,
    agent: OutOfScopeAgent = Depends(get_out_of_scope_agent),
) -> TextAgentResponse:
    _log_agent_api_request("out_of_scope_messages", payload)
    response_text = await agent.process_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    response_body = _build_text_response(
        response_text=response_text,
        unavailable_detail="OutOfScopeAgent is temporarily unavailable.",
    )
    logger.info(
        "API response | endpoint=out_of_scope_messages | user_id=%s | session_id=%s | response=%s",
        payload.user_id,
        payload.session_id,
        preview_text(response_body),
    )
    response_payload = TextAgentResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=response_body,
    )
    _log_api_payload(
        direction="response",
        endpoint="out_of_scope_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/buyer-matching/query-plan",
    response_model=BuyerMatchingQueryPlanResponse,
    status_code=status.HTTP_200_OK,
    tags=["BuyerMatchingAgent"],
    summary="Run only the buyer-matching understanding step",
    description=(
        "Use this endpoint when you want to inspect the raw semantic query plan inferred from a broad "
        "property-matching request before retrieval happens."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_buyer_matching_query_plan(
    payload: AgentMessageRequest,
    agent: BuyerMatchingAgent = Depends(get_buyer_matching_agent),
) -> BuyerMatchingQueryPlanResponse:
    _log_agent_api_request("buyer_matching_query_plan", payload)
    query_plan = await agent.understand_query(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    if query_plan is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="BuyerMatchingAgent understanding step is temporarily unavailable.",
        )

    logger.info(
        "API response | endpoint=buyer_matching_query_plan | user_id=%s | session_id=%s | query_plan=%s",
        payload.user_id,
        payload.session_id,
        summarize_query_plan(query_plan),
    )
    response_payload = BuyerMatchingQueryPlanResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        query_plan=query_plan,
    )
    _log_api_payload(
        direction="response",
        endpoint="buyer_matching_query_plan",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/buyer-matching/query-result",
    response_model=BuyerMatchingProcessResultResponse,
    status_code=status.HTTP_200_OK,
    tags=["BuyerMatchingAgent"],
    summary="Run buyer-matching retrieval and enrichment",
    description=(
        "Use this endpoint to inspect the structured shortlist result, including semantic candidates and "
        "additional PostgreSQL data, before the final user-facing recommendation is generated."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_buyer_matching_query_result(
    payload: AgentMessageRequest,
    agent: BuyerMatchingAgent = Depends(get_buyer_matching_agent),
) -> BuyerMatchingProcessResultResponse:
    _log_agent_api_request("buyer_matching_query_result", payload)
    process_result = await agent.query_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    if process_result is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="BuyerMatchingAgent query pipeline is temporarily unavailable.",
        )

    logger.info(
        "API response | endpoint=buyer_matching_query_result | user_id=%s | session_id=%s | process_result=%s",
        payload.user_id,
        payload.session_id,
        summarize_process_result(process_result),
    )
    response_payload = BuyerMatchingProcessResultResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        process_result=process_result,
    )
    _log_api_payload(
        direction="response",
        endpoint="buyer_matching_query_result",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/buyer-matching/messages",
    response_model=TextAgentResponse,
    status_code=status.HTTP_200_OK,
    tags=["BuyerMatchingAgent"],
    summary="Run the full buyer-matching flow and return a final answer",
    description=(
        "Use this endpoint to test the end-to-end BuyerMatchingAgent flow: understanding, retrieval, "
        "enrichment, and final natural-language recommendation generation."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_buyer_matching_agent(
    payload: AgentMessageRequest,
    agent: BuyerMatchingAgent = Depends(get_buyer_matching_agent),
) -> TextAgentResponse:
    _log_agent_api_request("buyer_matching_messages", payload)
    response_text = await agent.process_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    response_body = _build_text_response(
        response_text=response_text,
        unavailable_detail="BuyerMatchingAgent is temporarily unavailable.",
    )
    logger.info(
        "API response | endpoint=buyer_matching_messages | user_id=%s | session_id=%s | response=%s",
        payload.user_id,
        payload.session_id,
        preview_text(response_body),
    )
    response_payload = TextAgentResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=response_body,
    )
    _log_api_payload(
        direction="response",
        endpoint="buyer_matching_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/buyer-matching-response/messages",
    response_model=TextAgentResponse,
    status_code=status.HTTP_200_OK,
    tags=["BuyerMatchingResponseAgent"],
    summary="Turn a precomputed buyer-matching result into a final answer",
    description=(
        "Use this endpoint when product or QA wants to test only the buyer-matching response-writing step. "
        "The caller must provide a `process_result` payload captured from the buyer-matching query-result endpoint."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_buyer_matching_response_agent(
    payload: PropertyDetailResponseAgentRequest,
    agent: BuyerMatchingResponseAgent = Depends(get_buyer_matching_response_agent),
) -> TextAgentResponse:
    _log_response_agent_api_request("buyer_matching_response_messages", payload)
    response_text = await agent.process_message(
        message=payload.message,
        process_result=payload.process_result,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    response_body = _build_text_response(
        response_text=response_text,
        unavailable_detail="BuyerMatchingResponseAgent is temporarily unavailable.",
    )
    logger.info(
        "API response | endpoint=buyer_matching_response_messages | user_id=%s | session_id=%s | response=%s",
        payload.user_id,
        payload.session_id,
        preview_text(response_body),
    )
    response_payload = TextAgentResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=response_body,
    )
    _log_api_payload(
        direction="response",
        endpoint="buyer_matching_response_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/renting-matching/query-plan",
    response_model=RentingMatchingQueryPlanResponse,
    status_code=status.HTTP_200_OK,
    tags=["RentingMatchingAgent"],
    summary="Run only the renting-matching understanding step",
    description=(
        "Use this endpoint when you want to inspect the raw semantic query plan inferred from a tenant-side "
        "rental matching request before retrieval happens."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_renting_matching_query_plan(
    payload: AgentMessageRequest,
    agent: RentingMatchingAgent = Depends(get_renting_matching_agent),
) -> RentingMatchingQueryPlanResponse:
    _log_agent_api_request("renting_matching_query_plan", payload)
    query_plan = await agent.understand_query(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    if query_plan is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="RentingMatchingAgent understanding step is temporarily unavailable.",
        )

    logger.info(
        "API response | endpoint=renting_matching_query_plan | user_id=%s | session_id=%s | query_plan=%s",
        payload.user_id,
        payload.session_id,
        summarize_query_plan(query_plan),
    )
    response_payload = RentingMatchingQueryPlanResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        query_plan=query_plan,
    )
    _log_api_payload(
        direction="response",
        endpoint="renting_matching_query_plan",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/renting-matching/query-result",
    response_model=RentingMatchingProcessResultResponse,
    status_code=status.HTTP_200_OK,
    tags=["RentingMatchingAgent"],
    summary="Run renting-matching retrieval and enrichment",
    description=(
        "Use this endpoint to inspect the structured rental shortlist result, including semantic candidates and "
        "additional PostgreSQL data, before the final user-facing recommendation is generated."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_renting_matching_query_result(
    payload: AgentMessageRequest,
    agent: RentingMatchingAgent = Depends(get_renting_matching_agent),
) -> RentingMatchingProcessResultResponse:
    _log_agent_api_request("renting_matching_query_result", payload)
    process_result = await agent.query_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    if process_result is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="RentingMatchingAgent query pipeline is temporarily unavailable.",
        )

    logger.info(
        "API response | endpoint=renting_matching_query_result | user_id=%s | session_id=%s | process_result=%s",
        payload.user_id,
        payload.session_id,
        summarize_process_result(process_result),
    )
    response_payload = RentingMatchingProcessResultResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        process_result=process_result,
    )
    _log_api_payload(
        direction="response",
        endpoint="renting_matching_query_result",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/renting-matching/messages",
    response_model=TextAgentResponse,
    status_code=status.HTTP_200_OK,
    tags=["RentingMatchingAgent"],
    summary="Run the full renting-matching flow and return a final answer",
    description=(
        "Use this endpoint to test the end-to-end RentingMatchingAgent flow: understanding, retrieval, "
        "enrichment, and final natural-language rental recommendation generation."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_renting_matching_agent(
    payload: AgentMessageRequest,
    agent: RentingMatchingAgent = Depends(get_renting_matching_agent),
) -> TextAgentResponse:
    _log_agent_api_request("renting_matching_messages", payload)
    response_text = await agent.process_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    response_body = _build_text_response(
        response_text=response_text,
        unavailable_detail="RentingMatchingAgent is temporarily unavailable.",
    )
    logger.info(
        "API response | endpoint=renting_matching_messages | user_id=%s | session_id=%s | response=%s",
        payload.user_id,
        payload.session_id,
        preview_text(response_body),
    )
    response_payload = TextAgentResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=response_body,
    )
    _log_api_payload(
        direction="response",
        endpoint="renting_matching_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/renting-matching-response/messages",
    response_model=TextAgentResponse,
    status_code=status.HTTP_200_OK,
    tags=["RentingMatchingResponseAgent"],
    summary="Turn a precomputed renting-matching result into a final answer",
    description=(
        "Use this endpoint when product or QA wants to test only the renting-matching response-writing step. "
        "The caller must provide a `process_result` payload captured from the renting-matching query-result endpoint."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_renting_matching_response_agent(
    payload: PropertyDetailResponseAgentRequest,
    agent: RentingMatchingResponseAgent = Depends(get_renting_matching_response_agent),
) -> TextAgentResponse:
    _log_response_agent_api_request("renting_matching_response_messages", payload)
    response_text = await agent.process_message(
        message=payload.message,
        process_result=payload.process_result,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    response_body = _build_text_response(
        response_text=response_text,
        unavailable_detail="RentingMatchingResponseAgent is temporarily unavailable.",
    )
    logger.info(
        "API response | endpoint=renting_matching_response_messages | user_id=%s | session_id=%s | response=%s",
        payload.user_id,
        payload.session_id,
        preview_text(response_body),
    )
    response_payload = TextAgentResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=response_body,
    )
    _log_api_payload(
        direction="response",
        endpoint="renting_matching_response_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/market-insight/query-plan",
    response_model=MarketInsightQueryPlanResponse,
    status_code=status.HTTP_200_OK,
    tags=["MarketInsightAgent"],
    summary="Run only the market-insight understanding step",
    description=(
        "Use this endpoint when you want to inspect the structured market-insight query plan before "
        "semantic retrieval happens."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_market_insight_query_plan(
    payload: AgentMessageRequest,
    agent: MarketInsightAgent = Depends(get_market_insight_agent),
) -> MarketInsightQueryPlanResponse:
    _log_agent_api_request("market_insight_query_plan", payload)
    query_plan = await agent.understand_query(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    if query_plan is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MarketInsightAgent understanding step is temporarily unavailable.",
        )

    logger.info(
        "API response | endpoint=market_insight_query_plan | user_id=%s | session_id=%s | query_plan=%s",
        payload.user_id,
        payload.session_id,
        summarize_query_plan(query_plan),
    )
    response_payload = MarketInsightQueryPlanResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        query_plan=query_plan,
    )
    _log_api_payload(
        direction="response",
        endpoint="market_insight_query_plan",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/market-insight/query-result",
    response_model=MarketInsightProcessResultResponse,
    status_code=status.HTTP_200_OK,
    tags=["MarketInsightAgent"],
    summary="Run market-insight retrieval",
    description=(
        "Use this endpoint to inspect the structured semantic retrieval result from the market-insight "
        "vector collection before final answer generation."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_market_insight_query_result(
    payload: AgentMessageRequest,
    agent: MarketInsightAgent = Depends(get_market_insight_agent),
) -> MarketInsightProcessResultResponse:
    _log_agent_api_request("market_insight_query_result", payload)
    process_result = await agent.query_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    if process_result is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MarketInsightAgent query pipeline is temporarily unavailable.",
        )

    logger.info(
        "API response | endpoint=market_insight_query_result | user_id=%s | session_id=%s | process_result=%s",
        payload.user_id,
        payload.session_id,
        summarize_process_result(process_result),
    )
    response_payload = MarketInsightProcessResultResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        process_result=process_result,
    )
    _log_api_payload(
        direction="response",
        endpoint="market_insight_query_result",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/market-insight/messages",
    response_model=TextAgentResponse,
    status_code=status.HTTP_200_OK,
    tags=["MarketInsightAgent"],
    summary="Run the full market-insight flow and return a final answer",
    description=(
        "Use this endpoint to test the end-to-end MarketInsightAgent flow: understanding, semantic "
        "retrieval, and final market-insight answer generation."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_market_insight_agent(
    payload: AgentMessageRequest,
    agent: MarketInsightAgent = Depends(get_market_insight_agent),
) -> TextAgentResponse:
    _log_agent_api_request("market_insight_messages", payload)
    response_text = await agent.process_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    response_body = _build_text_response(
        response_text=response_text,
        unavailable_detail="MarketInsightAgent is temporarily unavailable.",
    )
    logger.info(
        "API response | endpoint=market_insight_messages | user_id=%s | session_id=%s | response=%s",
        payload.user_id,
        payload.session_id,
        preview_text(response_body),
    )
    response_payload = TextAgentResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=response_body,
    )
    _log_api_payload(
        direction="response",
        endpoint="market_insight_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/market-insight-response/messages",
    response_model=TextAgentResponse,
    status_code=status.HTTP_200_OK,
    tags=["MarketInsightResponseAgent"],
    summary="Turn a precomputed market-insight result into a final answer",
    description=(
        "Use this endpoint when product or QA wants to test only the market-insight response-writing step. "
        "The caller must provide a `process_result` payload captured from the market-insight query-result endpoint."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_market_insight_response_agent(
    payload: MarketInsightResponseAgentRequest,
    agent: MarketInsightResponseAgent = Depends(get_market_insight_response_agent),
) -> TextAgentResponse:
    _log_response_agent_api_request("market_insight_response_messages", payload)
    response_text = await agent.process_message(
        message=payload.message,
        process_result=payload.process_result,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    response_body = _build_text_response(
        response_text=response_text,
        unavailable_detail="MarketInsightResponseAgent is temporarily unavailable.",
    )
    logger.info(
        "API response | endpoint=market_insight_response_messages | user_id=%s | session_id=%s | response=%s",
        payload.user_id,
        payload.session_id,
        preview_text(response_body),
    )
    response_payload = TextAgentResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=response_body,
    )
    _log_api_payload(
        direction="response",
        endpoint="market_insight_response_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/property-detail/query-plan",
    response_model=PropertyDetailQueryPlanResponse,
    status_code=status.HTTP_200_OK,
    tags=["PropertyDetailAgent"],
    summary="Run only the property-detail understanding step",
    description=(
        "Use this endpoint when you want to inspect the raw semantic query plan inferred from the user "
        "message before retrieval happens."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_property_detail_query_plan(
    payload: AgentMessageRequest,
    agent: PropertyDetailAgent = Depends(get_property_detail_agent),
) -> PropertyDetailQueryPlanResponse:
    _log_agent_api_request("property_detail_query_plan", payload)
    query_plan = await agent.understand_query(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    if query_plan is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PropertyDetailAgent understanding step is temporarily unavailable.",
        )

    logger.info(
        "API response | endpoint=property_detail_query_plan | user_id=%s | session_id=%s | query_plan=%s",
        payload.user_id,
        payload.session_id,
        summarize_query_plan(query_plan),
    )
    response_payload = PropertyDetailQueryPlanResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        query_plan=query_plan,
    )
    _log_api_payload(
        direction="response",
        endpoint="property_detail_query_plan",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/property-detail/query-result",
    response_model=PropertyDetailProcessResultResponse,
    status_code=status.HTTP_200_OK,
    tags=["PropertyDetailAgent"],
    summary="Run property-detail retrieval and enrichment",
    description=(
        "Use this endpoint to inspect the structured retrieval result, including semantic candidates and "
        "additional PostgreSQL data, before the final user-facing answer is generated."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_property_detail_query_result(
    payload: AgentMessageRequest,
    agent: PropertyDetailAgent = Depends(get_property_detail_agent),
) -> PropertyDetailProcessResultResponse:
    _log_agent_api_request("property_detail_query_result", payload)
    process_result = await agent.query_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    if process_result is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="PropertyDetailAgent query pipeline is temporarily unavailable.",
        )

    logger.info(
        "API response | endpoint=property_detail_query_result | user_id=%s | session_id=%s | process_result=%s",
        payload.user_id,
        payload.session_id,
        summarize_process_result(process_result),
    )
    response_payload = PropertyDetailProcessResultResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        process_result=process_result,
    )
    _log_api_payload(
        direction="response",
        endpoint="property_detail_query_result",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/property-detail/messages",
    response_model=TextAgentResponse,
    status_code=status.HTTP_200_OK,
    tags=["PropertyDetailAgent"],
    summary="Run the full property-detail flow and return a final answer",
    description=(
        "Use this endpoint to test the end-to-end PropertyDetailAgent flow: understanding, retrieval, "
        "enrichment, and final natural-language response generation."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_property_detail_agent(
    payload: AgentMessageRequest,
    agent: PropertyDetailAgent = Depends(get_property_detail_agent),
) -> TextAgentResponse:
    _log_agent_api_request("property_detail_messages", payload)
    response_text = await agent.process_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    response_body = _build_text_response(
        response_text=response_text,
        unavailable_detail="PropertyDetailAgent is temporarily unavailable.",
    )
    logger.info(
        "API response | endpoint=property_detail_messages | user_id=%s | session_id=%s | response=%s",
        payload.user_id,
        payload.session_id,
        preview_text(response_body),
    )
    response_payload = TextAgentResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=response_body,
    )
    _log_api_payload(
        direction="response",
        endpoint="property_detail_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/property-detail-response/messages",
    response_model=TextAgentResponse,
    status_code=status.HTTP_200_OK,
    tags=["PropertyDetailResponseAgent"],
    summary="Turn a precomputed property result into a final answer",
    description=(
        "Use this endpoint when product or QA wants to test only the response-writing step. "
        "The caller must provide a `process_result` payload captured from the property-detail query-result endpoint."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_property_detail_response_agent(
    payload: PropertyDetailResponseAgentRequest,
    agent: PropertyDetailResponseAgent = Depends(get_property_detail_response_agent),
) -> TextAgentResponse:
    _log_response_agent_api_request("property_detail_response_messages", payload)
    response_text = await agent.process_message(
        message=payload.message,
        process_result=payload.process_result,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    response_body = _build_text_response(
        response_text=response_text,
        unavailable_detail="PropertyDetailResponseAgent is temporarily unavailable.",
    )
    logger.info(
        "API response | endpoint=property_detail_response_messages | user_id=%s | session_id=%s | response=%s",
        payload.user_id,
        payload.session_id,
        preview_text(response_body),
    )
    response_payload = TextAgentResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=response_body,
    )
    _log_api_payload(
        direction="response",
        endpoint="property_detail_response_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/selling-supporter/messages",
    response_model=SellingSupporterOutputResponse,
    status_code=status.HTTP_200_OK,
    tags=["SellingSupporterAgent"],
    summary="Run seller-side supporter intake and return structured output",
    description=(
        "Use this endpoint to collect structured property information from an owner/seller who wants "
        "to sell a property."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_selling_supporter_agent(
    payload: AgentMessageRequest,
    agent: SellingSupporterAgent = Depends(get_selling_supporter_agent),
) -> SellingSupporterOutputResponse:
    _log_agent_api_request("selling_supporter_messages", payload)
    output_payload = await agent.process_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    if output_payload is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="SellingSupporterAgent is temporarily unavailable.",
        )

    response_payload = SellingSupporterOutputResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        output=output_payload,
    )
    _log_api_payload(
        direction="response",
        endpoint="selling_supporter_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/leasing-supporter/messages",
    response_model=LeasingSupporterOutputResponse,
    status_code=status.HTTP_200_OK,
    tags=["LeasingSupporterAgent"],
    summary="Run landlord-side leasing supporter intake and return structured output",
    description=(
        "Use this endpoint to collect structured property information from an owner/landlord who wants "
        "to lease out a property."
    ),
    responses=COMMON_ERROR_RESPONSES,
)
async def trigger_leasing_supporter_agent(
    payload: AgentMessageRequest,
    agent: LeasingSupporterAgent = Depends(get_leasing_supporter_agent),
) -> LeasingSupporterOutputResponse:
    _log_agent_api_request("leasing_supporter_messages", payload)
    output_payload = await agent.process_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    if output_payload is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LeasingSupporterAgent is temporarily unavailable.",
        )

    response_payload = LeasingSupporterOutputResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        output=output_payload,
    )
    _log_api_payload(
        direction="response",
        endpoint="leasing_supporter_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload
