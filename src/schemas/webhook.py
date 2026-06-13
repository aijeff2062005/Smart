from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from src.schemas.common import BaseApiRequest, BaseApiResponse


class WebhookErrorResponse(BaseApiResponse):
    detail: str = Field(
        description="Human-readable error message for the failed webhook request.",
        examples=["Invalid request payload."],
    )


class ChatbotQAGreetingRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        min_length=1,
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        min_length=1,
        examples=["session-456"],
    )
    customer_info: dict[str, Any] | None = Field(
        default=None,
        description="Optional customer information provided by the caller for future personalization or routing.",
        examples=[{"name": "Nguyen Van A", "budget": 8000000000}],
    )
    sale_profile: dict[str, Any] | None = Field(
        default=None,
        description="Optional sales profile metadata provided by the caller.",
        examples=[{"sale_id": "sale-123", "team": "HCM"}],
    )


class ChatbotQAUpdateStateRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        min_length=1,
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        min_length=1,
        examples=["session-456"],
    )
    update_state: dict[str, Any] = Field(
        default_factory=dict,
        description="State updates to apply to the session.",
        examples=[{"qna_mode": True, "sale_blocked": True}],
    )


class ChatbotQATriggerRequest(BaseApiRequest):
    pass


class ChatbotQATriggerResponse(BaseApiResponse):
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    response: str = Field(
        description="Plain-text response returned by the AgentX flow for the submitted message.",
        examples=["Căn Midtown phù hợp nhất hiện có giá khoảng 8 tỷ và nằm tại Quận 7."],
    )


class ChatbotQAWebSocketTriggerRequest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    event: Literal["message"] = Field(
        default="message",
        description="Optional client event type accepted for websocket request envelopes.",
    )
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        min_length=1,
        examples=["user-123"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        min_length=1,
        examples=["session-456"],
    )
    data: str = Field(
        description="Latest user message that should be processed by the AgentX flow.",
        min_length=1,
        examples=["Cho tôi xem thông tin căn hộ Midtown giá khoảng 8 tỷ."],
    )
    customer_info: dict[str, Any] | None = Field(
        default=None,
        description="Optional customer information provided by the caller for future personalization or routing.",
        examples=[{"name": "Nguyen Van A", "budget": 8000000000}],
    )


class StreamingEvent(BaseModel):
    event: Literal["message"] = Field(
        default="message",
        description="WebSocket event type for streamed assistant text.",
    )
    event_id: str = Field(
        description="Stable identifier shared by all chunks emitted for the same assistant turn.",
        examples=["0f49af60-d72c-40c0-87ab-efe31eb10c62"],
    )
    data: str = Field(
        description="Incremental text chunk emitted by the AgentX flow.",
        examples=["Xin chào"],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    status: Literal["streaming"] = Field(
        default="streaming",
        description="Marker indicating the assistant turn is still being streamed.",
    )
    author: Literal["AgentX"] = Field(
        default="AgentX",
        description="Author label for the assistant that produced the event.",
    )
    created_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="UTC ISO-8601 timestamp when the event payload was created.",
        examples=["2026-03-31T08:15:30.123456+00:00"],
    )


class CompletedStreamingEvent(BaseApiResponse):
    event: Literal["message"] = Field(
        default="message",
        description="WebSocket event type for streamed assistant text.",
    )
    event_id: str = Field(
        description="Stable identifier shared by all chunks emitted for the same assistant turn.",
        examples=["0f49af60-d72c-40c0-87ab-efe31eb10c62"],
    )
    data: str = Field(
        description="Full final response emitted by the AgentX flow.",
        examples=["Xin chào anh/chị."],
    )
    session_id: str = Field(
        description="Conversation session identifier from the caller system.",
        examples=["session-456"],
    )
    user_id: str = Field(
        description="Stable user identifier from the caller system.",
        examples=["user-123"],
    )
    status: Literal["completed"] = Field(
        default="completed",
        description="Marker indicating the assistant turn has finished streaming.",
    )
    author: Literal["AgentX"] = Field(
        default="AgentX",
        description="Author label for the assistant that produced the event.",
    )
    created_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="UTC ISO-8601 timestamp when the event payload was created.",
        examples=["2026-03-31T08:15:31.654321+00:00"],
    )


class WebSocketErrorEvent(BaseModel):
    event: Literal["error"] = Field(
        default="error",
        description="WebSocket event type for request or runtime errors.",
    )
    detail: str = Field(
        description="Human-readable error message for the failed WebSocket request.",
        examples=["Invalid request payload."],
    )
    code: int = Field(
        description="WebSocket close code associated with the failure.",
        examples=[1008],
    )
    status: Literal["error"] = Field(
        default="error",
        description="Marker indicating the websocket request failed.",
    )
    session_id: str | None = Field(
        default=None,
        description="Conversation session identifier when it could be resolved from the request.",
        examples=["session-456"],
    )
    user_id: str | None = Field(
        default=None,
        description="Stable user identifier when it could be resolved from the request.",
        examples=["user-123"],
    )
    created_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="UTC ISO-8601 timestamp when the error payload was created.",
        examples=["2026-03-31T08:15:30.123456+00:00"],
    )
