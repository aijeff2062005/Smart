from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class BaseApiRequest(BaseModel):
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
    message: str = Field(
        description="Latest user message that should be processed by the selected agent.",
        min_length=1,
        examples=["Cho toi xem thong tin can ho Midtown gia khoang 8 ty."],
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


class BaseApiResponse(BaseModel):
    extra_data: dict[str, Any] = Field(
        default_factory=dict,
        description="Additional response metadata reserved for temporary or future API enrichment.",
        examples=[{}],
    )
    state: dict[str, Any] = Field(
        default_factory=dict,
        description="Conversation or workflow state snapshot returned by the API. Currently defaults to an empty object.",
        examples=[{}],
    )
