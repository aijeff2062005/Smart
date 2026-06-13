import logging
import sys
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from scalar_fastapi import get_scalar_api_reference

from src.agents.agent_x import AgentX
from src.agents.baselines.session_service import close_gg_adk_session_service
from src.agents.buyer_matching_agent import BuyerMatchingAgent, BuyerMatchingResponseAgent
from src.agents.chatbot_qa_agent import ChatbotQAAgent
from src.agents.customer_info_collector_agent import CustomerInfoCollectorAgent
from src.agents.domain_parallel_agent import DomainParallelAgent
from src.agents.general_conversation_agent import GeneralConversationAgent
from src.agents.intent_routing_agent import IntentRoutingAgent
from src.agents.leasing_supporter_agent import LeasingSupporterAgent
from src.agents.market_insight_agent import MarketInsightAgent, MarketInsightResponseAgent
from src.agents.out_of_scope_agent import OutOfScopeAgent
from src.agents.property_detail_agent import PropertyDetailAgent, PropertyDetailResponseAgent
from src.agents.renting_matching_agent import RentingMatchingAgent
from src.agents.response_composer_agent import ResponseComposerAgent
from src.agents.selling_supporter_agent import SellingSupporterAgent
from src.api.routes import agent_x_router, agents_router, username_moderation_router
from src.configs import (
    end_agentops_trace,
    initialize_agentops,
    reset_observability_context,
    set_observability_context,
    shutdown_agentops,
    start_agentops_trace,
)
from src.configs.commons import AgentOpsTag, TraceEndState
from src.databases import close_shared_data_clients, initialize_shared_data_clients
from src.schemas.webhook import WebhookErrorResponse

logger = logging.getLogger(__name__)

if sys.platform.startswith("win"):
    import asyncio

    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manage the application lifecycle.
    - Startup: Initialize agents and store them in app.state (global instance)
    - Shutdown: Clean up resources
    """
    logger.info("Application startup - Initializing agents...")

    try:
        initialize_agentops()
        initialize_shared_data_clients()
        app.state.intent_routing_agent = IntentRoutingAgent()
        app.state.general_conversation_agent = GeneralConversationAgent()
        app.state.buyer_matching_agent = BuyerMatchingAgent()
        app.state.buyer_matching_response_agent = BuyerMatchingResponseAgent()
        app.state.market_insight_agent = MarketInsightAgent()
        app.state.market_insight_response_agent = MarketInsightResponseAgent()
        app.state.out_of_scope_agent = OutOfScopeAgent()
        app.state.property_detail_agent = PropertyDetailAgent()
        app.state.property_detail_response_agent = PropertyDetailResponseAgent()
        app.state.selling_supporter_agent = SellingSupporterAgent()
        app.state.leasing_supporter_agent = LeasingSupporterAgent()
        app.state.renting_matching_agent = RentingMatchingAgent()
        app.state.response_composer_agent = ResponseComposerAgent()
        app.state.domain_parallel_agent = DomainParallelAgent(
            buyer_matching_agent=app.state.buyer_matching_agent,
            property_detail_agent=app.state.property_detail_agent,
            market_insight_agent=app.state.market_insight_agent,
            selling_supporter_agent=app.state.selling_supporter_agent,
            leasing_supporter_agent=app.state.leasing_supporter_agent,
            renting_matching_agent=app.state.renting_matching_agent,
            general_conversation_agent=app.state.general_conversation_agent,
            out_of_scope_agent=app.state.out_of_scope_agent,
        )
        app.state.chatbot_qa_subagent = ChatbotQAAgent(
            intent_routing_agent=app.state.intent_routing_agent,
            domain_parallel_agent=app.state.domain_parallel_agent,
        )
        app.state.customer_info_collector_agent = CustomerInfoCollectorAgent()
        app.state.agent_x_agent = AgentX(
            chatbot_qa_agent=app.state.chatbot_qa_subagent,
            customer_info_collector_agent=app.state.customer_info_collector_agent,
            response_composer_agent=app.state.response_composer_agent,
        )
        app.state.chatbot_qa_agent = app.state.agent_x_agent

    except Exception as e:
        logger.error(f"Failed to initialize agents: {e!s}", exc_info=True)
        raise

    logger.info("Application startup complete")
    yield

    logger.info("Application shutdown - Cleaning up resources...")

    shutdown_agentops()
    close_shared_data_clients()
    for attribute_name in (
        "intent_routing_agent",
        "general_conversation_agent",
        "buyer_matching_agent",
        "buyer_matching_response_agent",
        "market_insight_agent",
        "market_insight_response_agent",
        "out_of_scope_agent",
        "property_detail_agent",
        "property_detail_response_agent",
        "selling_supporter_agent",
        "renting_matching_agent",
        "leasing_supporter_agent",
        "response_composer_agent",
        "domain_parallel_agent",
        "chatbot_qa_subagent",
        "customer_info_collector_agent",
        "agent_x_agent",
        "chatbot_qa_agent",
    ):
        if hasattr(app.state, attribute_name):
            delattr(app.state, attribute_name)

    await close_gg_adk_session_service()
    logger.info("Application shutdown complete")


app = FastAPI(
    title="AgentX API",
    version="1.0.0",
    description="API service for the AgentX orchestration flow",
    lifespan=lifespan,
)
app.include_router(agent_x_router)
app.include_router(agents_router)
app.include_router(username_moderation_router)


_AGENTOPS_EXCLUDED_PATH_PREFIXES = frozenset(
    {
        "/docs",
        "/redoc",
        "/openapi.json",
        "/scalar",
        "/favicon.ico",
    }
)


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(
    _request: Request,
    _exc: RequestValidationError,
) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=WebhookErrorResponse(detail="Invalid request payload.").model_dump(),
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(
    _request: Request,
    exc: HTTPException,
) -> JSONResponse:
    detail = exc.detail if isinstance(exc.detail, str) else "Request failed."
    return JSONResponse(
        status_code=exc.status_code,
        content=WebhookErrorResponse(detail=detail).model_dump(),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    _request: Request,
    exc: Exception,
) -> JSONResponse:
    logger.exception("Unhandled exception while processing request.", exc_info=exc)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=WebhookErrorResponse(detail="Internal server error.").model_dump(),
    )


@app.middleware("http")
async def agentops_trace_middleware(request: Request, call_next) -> Response:
    """
    Middleware that wraps each HTTP request in an AgentOps trace.

    Creates a trace on request entry and ends it with the appropriate
    state based on the response status code.
    """
    if request.url.path in _AGENTOPS_EXCLUDED_PATH_PREFIXES:
        return await call_next(request)

    request_id = request.headers.get("x-request-id") or str(uuid4())
    trace_name = f"{request.method} {request.url.path}"
    trace_tags = [AgentOpsTag.HTTP_REQUEST, request.method.lower()]
    trace_context = start_agentops_trace(name=trace_name, tags=trace_tags)
    context_token = set_observability_context(
        request_id=request_id,
        trace_name=trace_name,
        http_method=request.method,
        http_path=request.url.path,
    )

    try:
        response = await call_next(request)
        response.headers["x-request-id"] = request_id
        end_state = TraceEndState.SUCCESS if response.status_code < 400 else TraceEndState.FAILURE
        end_agentops_trace(trace_context, end_state=end_state)
        return response
    except Exception as exc:
        end_agentops_trace(
            trace_context,
            end_state=TraceEndState.FAILURE,
            end_state_reason=str(exc),
        )
        raise
    finally:
        reset_observability_context(context_token)


@app.get("/scalar", include_in_schema=False)
async def scalar_html():
    return get_scalar_api_reference(
        openapi_url=app.openapi_url,
        title=app.title,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
