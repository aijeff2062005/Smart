from typing import Any, ClassVar

from pydantic import BaseModel, Field, field_validator


def _clean_string(value: Any) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split()).strip()
    return text or None


def _prune_empty(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned = {key: _prune_empty(item) for key, item in value.items()}
        return {key: item for key, item in cleaned.items() if item not in (None, "", [], {}, ())}
    if isinstance(value, list):
        cleaned_list = [_prune_empty(item) for item in value]
        return [item for item in cleaned_list if item not in (None, "", [], {}, ())]
    return value


def _parse_structured_content(content: str | None) -> tuple[str | None, str | None, str | None]:
    if not content:
        return None, None, None

    title = None
    topic = None
    body_parts: list[str] = []

    for line in content.splitlines():
        cleaned = _clean_string(line)
        if not cleaned:
            continue
        if cleaned.startswith("Tiêu đề:"):
            title = _clean_string(cleaned.removeprefix("Tiêu đề:"))
        elif cleaned.startswith("Chủ đề:"):
            topic = _clean_string(cleaned.removeprefix("Chủ đề:"))
        elif cleaned.startswith("Nội dung:"):
            body_parts.append(cleaned.removeprefix("Nội dung:").strip())
        else:
            body_parts.append(cleaned)

    body = _clean_string(" ".join(body_parts))
    return title, topic, body


class MarketInsightCleanModel(BaseModel):
    RESPONSE_EXCLUDE_FIELDS: ClassVar[set[str]] = set()

    def model_dump_clean(self, **kwargs: Any) -> dict[str, Any]:
        data = self.model_dump(mode="json", exclude_none=True, **kwargs)
        return _prune_empty(data)


class MarketInsightSemanticCandidate(MarketInsightCleanModel):
    RESPONSE_EXCLUDE_FIELDS: ClassVar[set[str]] = {"content", "semantic_score"}

    id: int = Field(
        description="Milvus primary key of the matched market-insight chunk.",
        examples=[465293076937753789],
    )
    content: str = Field(
        description="Raw market-insight content stored in Milvus.",
    )
    title: str | None = Field(
        default=None,
        description="Parsed title line from the stored market-insight content.",
    )
    topic: str | None = Field(
        default=None,
        description="Parsed topic line from the stored market-insight content.",
    )
    body: str | None = Field(
        default=None,
        description="Parsed body text from the stored market-insight content.",
    )
    semantic_score: float = Field(
        description="Similarity score returned from Milvus search.",
        examples=[0.81],
    )

    @field_validator("content", "title", "topic", "body", mode="before")
    @classmethod
    def _normalize_text_fields(cls, value: Any) -> Any:
        return _clean_string(value)

    def to_response_payload(self) -> dict[str, Any]:
        return self.model_dump_clean(exclude=self.RESPONSE_EXCLUDE_FIELDS)


class MarketInsightSemanticResolution(MarketInsightCleanModel):
    semantic_query: str = Field(
        description="Primary semantic query used for market-insight retrieval.",
    )
    alternate_queries: list[str] = Field(
        default_factory=list,
        description="Additional query variants used to improve market-insight retrieval coverage.",
    )
    clarification_question: str | None = Field(
        default=None,
        description="Follow-up question when the request is still too ambiguous or unsupported by current market-insight coverage.",
    )
    candidates: list[MarketInsightSemanticCandidate] = Field(
        default_factory=list,
        description="Top semantic market-insight snippets returned from Milvus.",
    )

    @field_validator("semantic_query", "clarification_question", mode="before")
    @classmethod
    def _normalize_resolution_text_fields(cls, value: Any) -> Any:
        return _clean_string(value)

    @field_validator("alternate_queries", mode="before")
    @classmethod
    def _normalize_alternate_queries(cls, value: Any) -> list[str]:
        if value is None:
            return []
        return [_clean_string(item) for item in value if _clean_string(item)]

    def to_response_payload(self) -> dict[str, Any]:
        return _prune_empty(
            {
                "clarification_question": self.clarification_question,
                "semantic_query": self.semantic_query,
                "alternate_queries": self.alternate_queries,
                "insights": [candidate.to_response_payload() for candidate in self.candidates],
            }
        )


class MarketInsightProcessResult(MarketInsightCleanModel):
    semantic_resolution: MarketInsightSemanticResolution = Field(
        description="Semantic resolution result from Milvus for the market-insight flow.",
    )

    def to_response_context(self) -> dict[str, Any]:
        return _prune_empty(
            {
                "semantic_resolution": self.semantic_resolution.to_response_payload(),
            }
        )


__all__ = [
    "MarketInsightProcessResult",
    "MarketInsightSemanticCandidate",
    "MarketInsightSemanticResolution",
    "_parse_structured_content",
]
