import logging
from typing import Any

from src.agents.structured_outputs.property_detail_agent import PropertyDetailQueryPlan
from src.schemas import PropertyDetailProcessResult, PropertyDetailSemanticResolution
from src.schemas.property_detail import PropertyDetailSemanticCandidate
from src.services.property_detail_semantic_resolver import (
    PropertyDetailMilvusQueryService,
    PropertyDetailSemanticResolverService,
)

logger = logging.getLogger(__name__)

RESOLUTION_MODE_EXACT_REFERENCE = "exact_reference_match"
RESOLUTION_MODE_SEMANTIC_RESOLVER = "semantic_resolver"
RESOLUTION_MODE_FALLBACK = "fallback"


class PropertyQueryProcessResolver:
    def __init__(
        self,
        resolver_service: PropertyDetailSemanticResolverService,
        *,
        fallback_semantic_query: str,
        default_clarification_message: str,
        error_log_message: str,
    ):
        self.resolver_service = resolver_service
        self.fallback_semantic_query = fallback_semantic_query
        self.default_clarification_message = default_clarification_message
        self.error_log_message = error_log_message

    def _resolve_semantic_query(self, value: str | None) -> str:
        if value and value.strip():
            return value.strip()
        return self.fallback_semantic_query

    def build_fallback_process_result(self, plan: Any) -> PropertyDetailProcessResult:
        resolution = PropertyDetailSemanticResolution(
            semantic_query=self._resolve_semantic_query(getattr(plan, "semantic_query", None)),
            filters=plan.filters.model_dump(mode="json"),
            milvus_filter_expr=self.resolver_service.query_service.build_filter_expr(plan.filters),
            clarification_question=(
                getattr(plan, "clarification_question", None) or self.default_clarification_message
            ),
            candidates=[],
        )
        return PropertyDetailProcessResult(semantic_resolution=resolution)

    def resolve_exact_process_result(
        self,
        plan: Any,
        *,
        candidate_payload: dict[str, Any] | None,
    ) -> PropertyDetailProcessResult | None:
        if getattr(plan, "reference_listing_id", None) is None or not isinstance(candidate_payload, dict):
            return None

        candidate = PropertyDetailSemanticCandidate.model_validate(candidate_payload)
        if candidate.id != plan.reference_listing_id:
            return None

        hydrated_candidate = None
        query_service = getattr(self.resolver_service, "query_service", None)
        if query_service is not None and hasattr(query_service, "get_candidate_by_listing_id"):
            try:
                hydrated_candidate = query_service.get_candidate_by_listing_id(
                    plan.reference_listing_id,
                    semantic_score=candidate.semantic_score,
                )
            except Exception:
                logger.exception("Failed to hydrate exact reference candidate; using memory candidate payload.")

        resolved_candidate = hydrated_candidate or candidate

        return PropertyDetailProcessResult(
            semantic_resolution=PropertyDetailSemanticResolution(
                semantic_query=(getattr(plan, "semantic_query", "") or "").strip(),
                filters=plan.filters.model_dump(mode="json"),
                milvus_filter_expr=PropertyDetailMilvusQueryService.build_filter_expr(plan.filters),
                clarification_question=None,
                candidates=[resolved_candidate],
            )
        )

    @staticmethod
    def _to_resolver_plan(plan: Any) -> PropertyDetailQueryPlan:
        return PropertyDetailQueryPlan(
            reference_listing_id=getattr(plan, "reference_listing_id", None),
            semantic_query=getattr(plan, "semantic_query", ""),
            filters=plan.filters,
            clarification_question=getattr(plan, "clarification_question", None),
        )

    def resolve(
        self,
        plan: Any,
        *,
        allow_exact_reference: bool = True,
        candidate_payload: dict[str, Any] | None = None,
    ) -> tuple[PropertyDetailProcessResult, str]:
        if allow_exact_reference:
            exact_process_result = self.resolve_exact_process_result(plan, candidate_payload=candidate_payload)
            if exact_process_result is not None:
                return exact_process_result, RESOLUTION_MODE_EXACT_REFERENCE

        try:
            semantic_resolution = self.resolver_service.resolve(self._to_resolver_plan(plan))
            return (
                PropertyDetailProcessResult(semantic_resolution=semantic_resolution),
                RESOLUTION_MODE_SEMANTIC_RESOLVER,
            )
        except Exception:
            logger.exception(self.error_log_message)
            return self.build_fallback_process_result(plan), RESOLUTION_MODE_FALLBACK
