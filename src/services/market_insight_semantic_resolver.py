import logging
import re
from typing import Any

from src.agents.structured_outputs.market_insight_agent import MarketInsightQueryPlan
from src.configs.config import get_settings
from src.schemas.market_insight import (
    MarketInsightProcessResult,
    MarketInsightSemanticCandidate,
    MarketInsightSemanticResolution,
    _parse_structured_content,
)
from src.utils.embedder_utils import Embedder
from src.utils.logging_utils import format_json_payload
from src.utils.milvus_utils import MilvusUtils

logger = logging.getLogger(__name__)

DEFAULT_SEARCH_PARAMS = {"metric_type": "COSINE", "params": {"ef": 64}}
SEARCH_OUTPUT_FIELDS = ["content"]
QUERY_SUBSTITUTIONS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bTP\.?\s*\.?\s*HCM\b", flags=re.I), "Thành phố Hồ Chí Minh"),
    (re.compile(r"\bTPHCM\b", flags=re.I), "Thành phố Hồ Chí Minh"),
    (re.compile(r"\bHCMC\b", flags=re.I), "Thành phố Hồ Chí Minh"),
    (re.compile(r"\bS(?:À|A)I\s+G(?:Ò|O)N\b", flags=re.I), "Thành phố Hồ Chí Minh"),
    (re.compile(r"\bQ([1-4])\s+(\d{4})\b", flags=re.I), r"quý \1 năm \2"),
    (re.compile(r"\bQ([1-4])\b", flags=re.I), r"quý \1"),
    (re.compile(r"\bCBD\b", flags=re.I), "khu trung tâm"),
]


def normalize_whitespace(value: str) -> str:
    return " ".join(value.split()).strip()


def normalize_query_text(query: str) -> str:
    normalized = normalize_whitespace(query)
    for pattern, replacement in QUERY_SUBSTITUTIONS:
        normalized = pattern.sub(replacement, normalized)
    normalized = re.sub(r"\bquý ([1-4]) năm (\d{4})\b", r"quý \1 năm \2", normalized)
    return normalize_whitespace(normalized)


def build_structured_search_text(
    *,
    query: str,
    analysis_goal: str | None = None,
    target_locations: list[str] | None = None,
    target_segments: list[str] | None = None,
    target_periods: list[str] | None = None,
    focus_metrics: list[str] | None = None,
) -> str:
    normalized_query = normalize_query_text(query)
    lines = [
        f"Mục tiêu: {normalize_query_text(analysis_goal) if analysis_goal else 'tra cứu market insight'}",
        f"Truy vấn chính: {normalized_query}",
    ]

    locations = [normalize_query_text(item) for item in (target_locations or []) if normalize_query_text(item)]
    if locations:
        lines.append(f"Khu vực: {'; '.join(locations)}")

    segments = [normalize_query_text(item) for item in (target_segments or []) if normalize_query_text(item)]
    if segments:
        lines.append(f"Phân khúc: {'; '.join(segments)}")

    periods = [normalize_query_text(item) for item in (target_periods or []) if normalize_query_text(item)]
    if periods:
        lines.append(f"Thời gian: {'; '.join(periods)}")

    metrics = [normalize_query_text(item) for item in (focus_metrics or []) if normalize_query_text(item)]
    if metrics:
        lines.append(f"Chỉ số quan tâm: {'; '.join(metrics)}")

    return "\n".join(lines)


class MarketInsightMilvusQueryService:
    """Translate market-insight queries into Milvus vector search requests."""

    def __init__(
        self,
        milvus: MilvusUtils | None = None,
        collection_name: str | None = None,
        candidate_limit: int | None = None,
        semantic_score_threshold: float | None = None,
        fallback_candidate_count: int | None = None,
        search_params: dict[str, Any] | None = None,
    ):
        settings = get_settings()
        self.milvus = milvus or MilvusUtils()
        self.collection_name = collection_name or settings.rag_market_insight_collection
        self.candidate_limit = candidate_limit or settings.rag_market_insight_candidate_limit
        self.semantic_score_threshold = (
            semantic_score_threshold
            if semantic_score_threshold is not None
            else settings.rag_market_insight_semantic_score_threshold
        )
        self.fallback_candidate_count = fallback_candidate_count or settings.rag_market_insight_fallback_candidate_count
        self.search_params = search_params or DEFAULT_SEARCH_PARAMS

    @staticmethod
    def transform_search_result(result: dict[str, Any]) -> MarketInsightSemanticCandidate:
        entity = result.get("entity", {})
        content = str(entity.get("content", "")).strip()
        title, topic, body = _parse_structured_content(content)
        return MarketInsightSemanticCandidate(
            id=int(result["id"]),
            content=content,
            title=title,
            topic=topic,
            body=body,
            semantic_score=float(result.get("distance", result.get("score", 0.0))),
        )

    def search_candidates(self, query_vectors: list[list[float]]) -> list[MarketInsightSemanticCandidate]:
        search_results = self.milvus.search_vectors(
            collection_name=self.collection_name,
            query_vectors=query_vectors,
            limit=self.candidate_limit,
            output_fields=SEARCH_OUTPUT_FIELDS,
            filter_expr="",
            search_params=self.search_params,
            anns_field="embedding",
        )

        aggregated: dict[int, MarketInsightSemanticCandidate] = {}
        for result_group in search_results:
            for result in result_group:
                candidate = self.transform_search_result(result)
                previous = aggregated.get(candidate.id)
                if previous is None or candidate.semantic_score > previous.semantic_score:
                    aggregated[candidate.id] = candidate

        ranked = sorted(
            aggregated.values(),
            key=lambda candidate: candidate.semantic_score,
            reverse=True,
        )
        filtered = [candidate for candidate in ranked if candidate.semantic_score >= self.semantic_score_threshold]
        if filtered:
            return filtered[: self.candidate_limit]
        return ranked[: min(self.candidate_limit, self.fallback_candidate_count)]


class MarketInsightSemanticResolverService:
    """Resolve a market-insight query plan into semantic market snippets from Milvus."""

    def __init__(
        self,
        embedder: Embedder | None = None,
        query_service: MarketInsightMilvusQueryService | None = None,
    ):
        self.embedder = embedder or Embedder()
        self.query_service = query_service or MarketInsightMilvusQueryService()

    def build_empty_resolution(self, plan: MarketInsightQueryPlan) -> MarketInsightSemanticResolution:
        return MarketInsightSemanticResolution(
            semantic_query=plan.semantic_query,
            alternate_queries=plan.alternate_queries,
            clarification_question=plan.clarification_question,
            candidates=[],
        )

    @staticmethod
    def build_search_texts(plan: MarketInsightQueryPlan) -> list[str]:
        queries: list[str] = []
        seen: set[str] = set()
        for query in [plan.semantic_query, *plan.alternate_queries]:
            cleaned = normalize_query_text(query)
            if not cleaned:
                continue
            lowered = cleaned.lower()
            if lowered in seen:
                continue
            seen.add(lowered)
            queries.append(
                build_structured_search_text(
                    query=cleaned,
                    analysis_goal=plan.analysis_goal,
                    target_locations=plan.target_locations,
                    target_segments=plan.target_segments,
                    target_periods=plan.target_periods,
                    focus_metrics=plan.focus_metrics,
                )
            )
        return queries

    def resolve(self, plan: MarketInsightQueryPlan) -> MarketInsightProcessResult:
        if plan.clarification_question:
            return MarketInsightProcessResult(
                semantic_resolution=self.build_empty_resolution(plan),
            )

        queries = self.build_search_texts(plan)

        if not queries:
            return MarketInsightProcessResult(
                semantic_resolution=self.build_empty_resolution(plan),
            )

        milvus_query_plan = {
            "embedding_texts": queries,
            "collection": self.query_service.collection_name,
            "anns_field": "embedding",
            "filter_expr": "",
            "search_params": self.query_service.search_params,
            "candidate_limit": self.query_service.candidate_limit,
            "semantic_score_threshold": self.query_service.semantic_score_threshold,
        }
        logger.info(
            "Milvus query plan | domain=market_insight | payload=%s",
            format_json_payload(milvus_query_plan),
        )

        query_vectors = self.embedder.embed_batch(queries)
        usable_vectors = [vector for vector in query_vectors if vector]
        if not usable_vectors:
            logger.warning("Market insight embedding generation returned no usable vectors.")
            return MarketInsightProcessResult(
                semantic_resolution=self.build_empty_resolution(plan),
            )

        candidates = self.query_service.search_candidates(usable_vectors)
        logger.info(
            "Milvus query result | domain=market_insight | collection=%s | query_count=%s | usable_vector_count=%s | "
            "candidate_count=%s | semantic_score_threshold=%s",
            self.query_service.collection_name,
            len(queries),
            len(usable_vectors),
            len(candidates),
            self.query_service.semantic_score_threshold,
        )
        return MarketInsightProcessResult(
            semantic_resolution=MarketInsightSemanticResolution(
                semantic_query=normalize_query_text(plan.semantic_query),
                alternate_queries=[
                    normalize_query_text(query) for query in plan.alternate_queries if normalize_query_text(query)
                ],
                clarification_question=plan.clarification_question,
                candidates=candidates,
            )
        )
