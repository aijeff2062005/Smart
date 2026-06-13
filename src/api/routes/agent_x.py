import contextlib
import json
import logging
from datetime import datetime
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from pydantic import ValidationError

from src.agents.agent_x import AgentX
from src.api.dependencies import get_agent_x_agent
from src.configs import get_settings
from src.schemas.webhook import (
    ChatbotQAGreetingRequest,
    ChatbotQATriggerRequest,
    ChatbotQATriggerResponse,
    ChatbotQAUpdateStateRequest,
    ChatbotQAWebSocketTriggerRequest,
    CompletedStreamingEvent,
    StreamingEvent,
    WebhookErrorResponse,
    WebSocketErrorEvent,
)
from src.utils.anonymous_access_utils import normalize_user_type
from src.utils.logging_utils import preview_text, summarize_payload_for_log, summarize_unit_responses

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/agent-x",
    tags=["AgentX"],
)
_settings = get_settings()


def _build_response_text(*, agent_response) -> str:
    if agent_response.final_response and agent_response.final_response.strip():
        return agent_response.final_response.strip()

    normalized_responses = [
        unit.assistant_response.strip()
        for unit in agent_response.unit_responses
        if unit.assistant_response and unit.assistant_response.strip()
    ]
    if not normalized_responses:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AgentX did not return a response.",
        )
    return "\n\n".join(normalized_responses)


async def _build_agent_x_state(
    *,
    agent: AgentX,
    user_id: str,
    session_id: str,
) -> dict[str, Any]:
    return await agent.get_response_state(user_id=user_id, session_id=session_id)


def _resolve_agent_x_for_websocket(websocket: WebSocket) -> AgentX | None:
    return getattr(websocket.app.state, "agent_x_agent", None)


def _resolve_websocket_session_identity(websocket: WebSocket) -> tuple[str | None, str | None]:
    query_params = websocket.query_params
    session_id = query_params.get("session_id") or query_params.get("sessionId") or query_params.get("session")
    user_id = query_params.get("user_id") or query_params.get("userId") or query_params.get("user")
    if session_id and user_id:
        return user_id, session_id
    return None, None


def _resolve_websocket_customer_info(websocket: WebSocket) -> dict[str, Any] | None:
    query_params = websocket.query_params
    info = {}
    for key in ("user_type", "userType"):
        if val := query_params.get(key):
            info["user_type"] = val
            break
    for key in ("name", "full_name"):
        if val := query_params.get(key):
            info[key] = val

    return info if info else None


def _extract_websocket_validation_detail(exc: ValidationError) -> str:
    for error in exc.errors():
        location = error.get("loc", ())
        if location == ("sale_profile",):
            return "sale_profile is not supported for websocket requests."
    return "Invalid request payload."


def _log_api_payload(
    *,
    direction: str,
    endpoint: str,
    user_id: str,
    session_id: str,
    payload: dict[str, Any],
) -> None:
    logger.debug(
        "API %s payload_summary | endpoint=%s | user_id=%s | session_id=%s | %s",
        direction,
        endpoint,
        user_id,
        session_id,
        summarize_payload_for_log(payload),
    )


def _resolve_qna_mode(*, customer_info: dict[str, Any] | None) -> bool:
    if not isinstance(customer_info, dict):
        return False
    return bool(customer_info.get("qna_mode", False))


def _resolve_user_type_state_update(*, customer_info: dict[str, Any] | None) -> str | None:
    if not isinstance(customer_info, dict):
        return None

    raw_value = customer_info.get("user_type")
    if raw_value is None:
        raw_value = customer_info.get("userType")
    if not isinstance(raw_value, str) or not raw_value.strip():
        return None
    return normalize_user_type(raw_value)


def _build_message_state_updates(*, customer_info: dict[str, Any] | None) -> dict[str, Any] | None:
    state_updates: dict[str, Any] = {}
    if _resolve_qna_mode(customer_info=customer_info):
        state_updates["qna_mode"] = True

    user_type = _resolve_user_type_state_update(customer_info=customer_info)
    if user_type is not None:
        state_updates["user_type"] = user_type

    return state_updates or None


async def _safe_websocket_send_json(
    websocket: WebSocket,
    payload: dict[str, Any],
) -> bool:
    try:
        await websocket.send_json(payload)
        return True
    except (RuntimeError, WebSocketDisconnect):
        return False


async def _send_websocket_error_and_close(
    websocket: WebSocket,
    *,
    detail: str,
    code: int,
    user_id: str | None = None,
    session_id: str | None = None,
) -> None:
    await _safe_websocket_send_json(
        websocket,
        WebSocketErrorEvent(
            detail=detail,
            code=code,
            user_id=user_id,
            session_id=session_id,
        ).model_dump(mode="json"),
    )
    try:
        await websocket.close(code=code)
    except RuntimeError:
        logger.info("WebSocket was already closed before close frame could be sent.")


@router.post(
    "/greeting",
    response_model=ChatbotQATriggerResponse,
    status_code=status.HTTP_200_OK,
    summary="Initialize session and get first contact greeting",
    responses={
        400: {"model": WebhookErrorResponse, "description": "Bad Request"},
        500: {"model": WebhookErrorResponse, "description": "Internal Server Error"},
        503: {"model": WebhookErrorResponse, "description": "Service Unavailable"},
    },
)
async def webhook_greeting(
    payload: ChatbotQAGreetingRequest,
    agent_x_agent: AgentX = Depends(get_agent_x_agent),
) -> ChatbotQATriggerResponse:
    _log_api_payload(
        direction="request",
        endpoint="agent_x_greeting",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=payload.model_dump(mode="json"),
    )
    logger.info(
        "API request | endpoint=agent_x_greeting | user_id=%s | session_id=%s",
        payload.user_id,
        payload.session_id,
    )
    greeting_message = None
    if _settings.agent_x_first_contact_greeting_enabled:
        try:
            greeting_decision = await agent_x_agent.resolve_first_contact_greeting(
                user_id=payload.user_id,
                session_id=payload.session_id,
                customer_info=payload.customer_info,
                local_timestamp=datetime.now(),
            )
            greeting_message = greeting_decision.message if greeting_decision.should_greet else None
        except Exception:
            logger.warning(
                "Greeting decision failed for HTTP request; continue without greeting | user_id=%s | session_id=%s",
                payload.user_id,
                payload.session_id,
                exc_info=True,
            )

    response_state = await _build_agent_x_state(
        agent=agent_x_agent,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    response_payload = ChatbotQATriggerResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=greeting_message or "",
        extra_data={},
        state=response_state,
    )
    _log_api_payload(
        direction="response",
        endpoint="agent_x_greeting",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/messages",
    response_model=ChatbotQATriggerResponse,
    status_code=status.HTTP_200_OK,
    summary="Trigger AgentX for a single chat turn",
    responses={
        400: {"model": WebhookErrorResponse, "description": "Bad Request"},
        500: {"model": WebhookErrorResponse, "description": "Internal Server Error"},
        503: {"model": WebhookErrorResponse, "description": "Service Unavailable"},
    },
)
async def trigger_agent_x(
    payload: ChatbotQATriggerRequest,
    agent_x_agent: AgentX = Depends(get_agent_x_agent),
) -> ChatbotQATriggerResponse:
    _log_api_payload(
        direction="request",
        endpoint="agent_x_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=payload.model_dump(mode="json"),
    )
    logger.info(
        "API request | endpoint=agent_x_messages | user_id=%s | session_id=%s | message=%s",
        payload.user_id,
        payload.session_id,
        preview_text(payload.message),
    )
    agent_response = await agent_x_agent.process_message(
        message=payload.message,
        user_id=payload.user_id,
        session_id=payload.session_id,
        state_updates=_build_message_state_updates(customer_info=payload.customer_info),
    )
    if agent_response is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AgentX is temporarily unavailable.",
        )

    response_text = _build_response_text(agent_response=agent_response)
    response_state = await _build_agent_x_state(
        agent=agent_x_agent,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    logger.info(
        "API response | endpoint=agent_x_messages | user_id=%s | session_id=%s | response=%s | unit_outputs=%s",
        payload.user_id,
        payload.session_id,
        preview_text(response_text),
        summarize_unit_responses(agent_response.unit_responses),
    )
    response_payload = ChatbotQATriggerResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=response_text,
        extra_data=agent_response.extra_data,
        state=response_state,
    )
    _log_api_payload(
        direction="response",
        endpoint="agent_x_messages",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/update_state",
    response_model=ChatbotQATriggerResponse,
    status_code=status.HTTP_200_OK,
    summary="Update session state and optionally continue agent flow",
    responses={
        400: {"model": WebhookErrorResponse, "description": "Bad Request"},
        500: {"model": WebhookErrorResponse, "description": "Internal Server Error"},
        503: {"model": WebhookErrorResponse, "description": "Service Unavailable"},
    },
)
async def webhook_update_state(
    payload: ChatbotQAUpdateStateRequest,
    agent_x_agent: AgentX = Depends(get_agent_x_agent),
) -> ChatbotQATriggerResponse:
    _log_api_payload(
        direction="request",
        endpoint="agent_x_update_state",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=payload.model_dump(mode="json"),
    )
    logger.info(
        "API request | endpoint=agent_x_update_state | user_id=%s | session_id=%s",
        payload.user_id,
        payload.session_id,
    )
    try:
        await agent_x_agent.update_state(
            user_id=payload.user_id,
            session_id=payload.session_id,
            state_delta=payload.update_state,
        )
    except Exception as e:
        logger.exception("Failed to update state via webhook")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update state.",
        ) from e

    # After updating state, run process_message with empty message to let agent continue
    agent_response = await agent_x_agent.process_message(
        message="",
        user_id=payload.user_id,
        session_id=payload.session_id,
    )

    response_text = ""
    if agent_response is not None:
        with contextlib.suppress(HTTPException):
            # Empty message may cause agent to return nothing
            response_text = _build_response_text(agent_response=agent_response)

    response_state = await _build_agent_x_state(
        agent=agent_x_agent,
        user_id=payload.user_id,
        session_id=payload.session_id,
    )
    response_payload = ChatbotQATriggerResponse(
        user_id=payload.user_id,
        session_id=payload.session_id,
        response=response_text,
        extra_data=agent_response.extra_data if agent_response else {},
        state=response_state,
    )
    _log_api_payload(
        direction="response",
        endpoint="agent_x_update_state",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload.model_dump(mode="json"),
    )
    return response_payload


@router.post(
    "/update_blocked_conversation",
    status_code=status.HTTP_200_OK,
    summary="Update block status for a session without triggering agent",
    responses={
        400: {"model": WebhookErrorResponse, "description": "Bad Request"},
        500: {"model": WebhookErrorResponse, "description": "Internal Server Error"},
        503: {"model": WebhookErrorResponse, "description": "Service Unavailable"},
    },
)
async def webhook_update_blocked_conversation(
    payload: ChatbotQAUpdateStateRequest,
    agent_x_agent: AgentX = Depends(get_agent_x_agent),
) -> dict[str, Any]:
    _log_api_payload(
        direction="request",
        endpoint="agent_x_update_blocked_conversation",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=payload.model_dump(mode="json"),
    )
    logger.info(
        "API request | endpoint=agent_x_update_blocked_conversation | user_id=%s | session_id=%s",
        payload.user_id,
        payload.session_id,
    )
    try:
        response_state = await agent_x_agent.update_state(
            user_id=payload.user_id,
            session_id=payload.session_id,
            state_delta=payload.update_state,
        )
    except Exception as e:
        logger.exception("Failed to update blocked conversation state via webhook")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update state.",
        ) from e

    response_payload = {
        "status": "success",
        "user_id": payload.user_id,
        "session_id": payload.session_id,
        "state": response_state,
    }
    _log_api_payload(
        direction="response",
        endpoint="agent_x_update_blocked_conversation",
        user_id=payload.user_id,
        session_id=payload.session_id,
        payload=response_payload,
    )
    return response_payload


@router.websocket("/messages/ws")
async def stream_agent_x(websocket: WebSocket) -> None:
    await websocket.accept()
    agent_x_agent = _resolve_agent_x_for_websocket(websocket)
    if agent_x_agent is None:
        await _send_websocket_error_and_close(
            websocket,
            detail="AgentX service is not available.",
            code=status.WS_1013_TRY_AGAIN_LATER,
        )
        return

    initial_user_id: str | None = None
    initial_session_id: str | None = None
    sent_initial_greeting = False
    if _settings.agent_x_first_contact_greeting_enabled and _settings.agent_x_greeting_on_connect_enabled:
        initial_user_id, initial_session_id = _resolve_websocket_session_identity(websocket)
        if initial_user_id and initial_session_id:
            try:
                greeting_decision = await agent_x_agent.resolve_first_contact_greeting(
                    user_id=initial_user_id,
                    session_id=initial_session_id,
                    customer_info=_resolve_websocket_customer_info(websocket),
                    local_timestamp=datetime.now(),
                )
                initial_greeting = greeting_decision.message if greeting_decision.should_greet else None
                if initial_greeting:
                    await _safe_websocket_send_json(
                        websocket,
                        StreamingEvent(
                            event_id=str(uuid4()),
                            data=initial_greeting,
                            session_id=initial_session_id,
                            user_id=initial_user_id,
                        ).model_dump(mode="json"),
                    )
                    sent_initial_greeting = True
            except Exception:
                logger.warning(
                    "Greeting decision failed on websocket connect; continue without greeting | user_id=%s | session_id=%s",
                    initial_user_id,
                    initial_session_id,
                    exc_info=True,
                )

    while True:
        payload: ChatbotQAWebSocketTriggerRequest | None = None
        payload_data: dict | None = None
        last_event_status: str | None = None

        try:
            raw_payload = await websocket.receive_text()
            try:
                payload_data = json.loads(raw_payload)
                payload = ChatbotQAWebSocketTriggerRequest.model_validate(payload_data)
            except json.JSONDecodeError:
                await _send_websocket_error_and_close(
                    websocket,
                    detail="Invalid request payload.",
                    code=status.WS_1008_POLICY_VIOLATION,
                )
                return
            except ValidationError as exc:
                await _send_websocket_error_and_close(
                    websocket,
                    detail=_extract_websocket_validation_detail(exc),
                    code=status.WS_1008_POLICY_VIOLATION,
                    user_id=payload_data.get("user_id") if isinstance(payload_data, dict) else None,
                    session_id=payload_data.get("session_id") if isinstance(payload_data, dict) else None,
                )
                return

            logger.info(
                "API request | endpoint=agent_x_messages_ws | user_id=%s | session_id=%s | message=%s",
                payload.user_id,
                payload.session_id,
                preview_text(payload.data),
            )
            _log_api_payload(
                direction="request",
                endpoint="agent_x_messages_ws",
                user_id=payload.user_id,
                session_id=payload.session_id,
                payload=payload.model_dump(mode="json"),
            )
            event_id = str(uuid4())
            greeting_message = None
            greeting_reason = None
            if _settings.agent_x_first_contact_greeting_enabled:
                should_send_message_greeting = not (
                    sent_initial_greeting
                    and payload.user_id == initial_user_id
                    and payload.session_id == initial_session_id
                )
                if should_send_message_greeting:
                    try:
                        greeting_decision = await agent_x_agent.resolve_first_contact_greeting(
                            user_id=payload.user_id,
                            session_id=payload.session_id,
                            customer_info=payload.customer_info,
                            local_timestamp=datetime.now(),
                        )
                        greeting_message = greeting_decision.message if greeting_decision.should_greet else None
                        greeting_reason = greeting_decision.reason
                    except Exception:
                        logger.warning(
                            "Greeting decision failed for websocket message; continue without greeting | user_id=%s | session_id=%s",
                            payload.user_id,
                            payload.session_id,
                            exc_info=True,
                        )
            if greeting_message:
                sent = await _safe_websocket_send_json(
                    websocket,
                    StreamingEvent(
                        event_id=event_id,
                        data=greeting_message,
                        session_id=payload.session_id,
                        user_id=payload.user_id,
                    ).model_dump(mode="json"),
                )
                if not sent:
                    raise WebSocketDisconnect(code=status.WS_1000_NORMAL_CLOSURE)
            if greeting_reason == "new_session" and greeting_message:
                response_state = await _build_agent_x_state(
                    agent=agent_x_agent,
                    user_id=payload.user_id,
                    session_id=payload.session_id,
                )
                completion_event = CompletedStreamingEvent(
                    event_id=event_id,
                    data=greeting_message,
                    session_id=payload.session_id,
                    user_id=payload.user_id,
                    extra_data={},
                    state=response_state,
                )
                sent = await _safe_websocket_send_json(
                    websocket,
                    completion_event.model_dump(mode="json"),
                )
                if not sent:
                    raise WebSocketDisconnect(code=status.WS_1000_NORMAL_CLOSURE)
                last_event_status = "completed"
                _log_api_payload(
                    direction="response",
                    endpoint="agent_x_messages_ws",
                    user_id=payload.user_id,
                    session_id=payload.session_id,
                    payload=completion_event.model_dump(mode="json"),
                )
                continue

            async def emit_streaming_event(delta_text: str) -> None:
                nonlocal last_event_status
                if not delta_text:
                    return

                sent = await _safe_websocket_send_json(
                    websocket,
                    StreamingEvent(
                        event_id=event_id,
                        data=delta_text,
                        session_id=payload.session_id,
                        user_id=payload.user_id,
                    ).model_dump(mode="json"),
                )
                if not sent:
                    raise WebSocketDisconnect(code=status.WS_1000_NORMAL_CLOSURE)
                last_event_status = "streaming"

            agent_response = await agent_x_agent.stream_message(
                message=payload.data,
                on_text_delta=emit_streaming_event,
                user_id=payload.user_id,
                session_id=payload.session_id,
                state_updates=_build_message_state_updates(customer_info=payload.customer_info),
            )
            if agent_response is None:
                await _send_websocket_error_and_close(
                    websocket,
                    detail="AgentX is temporarily unavailable.",
                    code=status.WS_1013_TRY_AGAIN_LATER,
                    user_id=payload.user_id,
                    session_id=payload.session_id,
                )
                return

            response_text = _build_response_text(agent_response=agent_response)
            response_state = await _build_agent_x_state(
                agent=agent_x_agent,
                user_id=payload.user_id,
                session_id=payload.session_id,
            )

            completion_event = CompletedStreamingEvent(
                event_id=event_id,
                data=response_text,
                session_id=payload.session_id,
                user_id=payload.user_id,
                extra_data=agent_response.extra_data,
                state=response_state,
            )
            sent = await _safe_websocket_send_json(
                websocket,
                completion_event.model_dump(mode="json"),
            )
            if not sent:
                raise WebSocketDisconnect(code=status.WS_1000_NORMAL_CLOSURE)
            last_event_status = "completed"
            logger.info(
                "API response | endpoint=agent_x_messages_ws | user_id=%s | session_id=%s | response=%s | unit_outputs=%s",
                payload.user_id,
                payload.session_id,
                preview_text(response_text),
                summarize_unit_responses(agent_response.unit_responses),
            )
            _log_api_payload(
                direction="response",
                endpoint="agent_x_messages_ws",
                user_id=payload.user_id,
                session_id=payload.session_id,
                payload=completion_event.model_dump(mode="json"),
            )
        except WebSocketDisconnect:
            logger.info(
                "WebSocket disconnected by client | user_id=%s | session_id=%s | last_event_status=%s",
                payload.user_id if payload is not None else None,
                payload.session_id if payload is not None else None,
                last_event_status,
            )
            return
        except HTTPException as exc:
            close_code = (
                status.WS_1013_TRY_AGAIN_LATER
                if exc.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR
                else status.WS_1008_POLICY_VIOLATION
            )
            await _send_websocket_error_and_close(
                websocket,
                detail=exc.detail if isinstance(exc.detail, str) else "Request failed.",
                code=close_code,
                user_id=payload.user_id if payload is not None else None,
                session_id=payload.session_id if payload is not None else None,
            )
            return
        except Exception:
            logger.exception("Unhandled exception while streaming AgentX websocket response.")
            try:
                await _send_websocket_error_and_close(
                    websocket,
                    detail="Internal server error.",
                    code=status.WS_1011_INTERNAL_ERROR,
                    user_id=payload.user_id if payload is not None else None,
                    session_id=payload.session_id if payload is not None else None,
                )
            except RuntimeError:
                logger.info("WebSocket was already closed before internal error event could be sent.")
            return
