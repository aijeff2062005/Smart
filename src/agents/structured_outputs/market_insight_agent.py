from typing import Any

from pydantic import BaseModel, Field, field_validator


def _normalize_text(value: Any) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split()).strip()
    return text or None


def _normalize_text_list(value: Any) -> list[str]:
    if value is None:
        return []
    raw_items = [value] if isinstance(value, str) else list(value)

    normalized: list[str] = []
    seen: set[str] = set()
    for item in raw_items:
        text = _normalize_text(item)
        if not text:
            continue
        lowered = text.lower()
        if lowered in seen:
            continue
        seen.add(lowered)
        normalized.append(text)
    return normalized


class MarketInsightQueryPlan(BaseModel):
    semantic_query: str = Field(
        description="A concise Vietnamese semantic query optimized for market-insight retrieval.",
        examples=["so sánh giá căn hộ Quận 1 và Thủ Đức năm 2025", "thị trường căn hộ Quận 7 năm nay"],
    )
    analysis_goal: str | None = Field(
        default=None,
        description="Normalized Vietnamese label describing the analytical intent, such as comparison, price trend, supply outlook, rental demand, or investment potential.",
        examples=["so sánh thị trường căn hộ", "đánh giá xu hướng giá", "đánh giá tiềm năng đầu tư"],
    )
    target_locations: list[str] = Field(
        default_factory=list,
        description="Ordered list of key locations explicitly relevant to the user's question.",
        examples=[["Quận 1", "Thủ Đức"]],
        max_length=8,
    )
    target_segments: list[str] = Field(
        default_factory=list,
        description="Relevant market segments such as căn hộ, văn phòng, bán lẻ, công nghiệp, biệt thự, or nhà phố.",
        examples=[["căn hộ"]],
        max_length=6,
    )
    target_periods: list[str] = Field(
        default_factory=list,
        description="Relevant periods such as quarter, year, or a short time range explicitly needed for the question.",
        examples=[["năm 2025"], ["quý 1 năm 2025", "quý 2 năm 2025"]],
        max_length=8,
    )
    focus_metrics: list[str] = Field(
        default_factory=list,
        description="Key market metrics the user cares about, such as giá, nguồn cung, hấp thụ, tỷ lệ trống, nhu cầu, dự án, tiện ích, or triển vọng.",
        examples=[["giá và mặt bằng giá"], ["nguồn cung", "tỷ lệ trống"]],
        max_length=8,
    )
    alternate_queries: list[str] = Field(
        default_factory=list,
        description="Short alternate Vietnamese retrieval queries for comparison, synonym expansion, or time/segment refinement.",
        examples=[["căn hộ Quận 1 năm 2025", "căn hộ Thủ Đức năm 2025", "giá căn hộ Thành phố Hồ Chí Minh năm 2025"]],
        max_length=5,
    )
    clarification_question: str | None = Field(
        default=None,
        description="A short Vietnamese follow-up question when the request is still too broad, underspecified, or outside the current market-insight data coverage.",
        examples=["Bạn muốn xem khu vực nào ở TP.HCM hoặc phân khúc nào như căn hộ, văn phòng hay bán lẻ?"],
    )

    @field_validator("semantic_query", "analysis_goal", "clarification_question", mode="before")
    @classmethod
    def _normalize_text_fields(cls, value: Any) -> Any:
        return _normalize_text(value)

    @field_validator(
        "target_locations",
        "target_segments",
        "target_periods",
        "focus_metrics",
        "alternate_queries",
        mode="before",
    )
    @classmethod
    def _normalize_list_fields(cls, value: Any) -> list[str]:
        return _normalize_text_list(value)

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "semantic_query": "so sánh giá căn hộ Quận 1 và Thủ Đức năm 2025",
                    "analysis_goal": "so sánh thị trường căn hộ",
                    "target_locations": ["Quận 1", "Thủ Đức"],
                    "target_segments": ["căn hộ"],
                    "target_periods": ["năm 2025"],
                    "focus_metrics": ["giá và mặt bằng giá"],
                    "alternate_queries": [
                        "căn hộ Quận 1 năm 2025",
                        "căn hộ Thủ Đức năm 2025",
                        "giá căn hộ Thành phố Hồ Chí Minh năm 2025",
                    ],
                    "clarification_question": None,
                },
                {
                    "semantic_query": "thị trường căn hộ Quận 7 năm nay",
                    "analysis_goal": "đánh giá thị trường căn hộ",
                    "target_locations": ["Quận 7"],
                    "target_segments": ["căn hộ"],
                    "target_periods": ["năm nay"],
                    "focus_metrics": ["giá và thị trường"],
                    "alternate_queries": ["giá căn hộ Quận 7 năm nay", "căn hộ Quận 7 hiện tại"],
                    "clarification_question": None,
                },
                {
                    "semantic_query": "",
                    "analysis_goal": None,
                    "target_locations": [],
                    "target_segments": [],
                    "target_periods": [],
                    "focus_metrics": [],
                    "alternate_queries": [],
                    "clarification_question": "Bạn muốn xem khu vực nào ở TP.HCM hoặc phân khúc nào như căn hộ, văn phòng hay bán lẻ?",
                },
            ]
        }
    }


__all__ = [
    "MarketInsightQueryPlan",
]
