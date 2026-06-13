from src.configs.config import get_settings
from src.constants import (
    CUSTOMER_INFO_COLLECTOR_AGENT_APP_NAME,
    CUSTOMER_INFO_COLLECTOR_MODEL_NAME,
    INTENT_ROUTING_AGENT_APP_NAME,
    INTENT_ROUTING_MODEL_NAME,
)
from src.services import BASE_SEARCH_OUTPUT_FIELDS
from src.services.market_insight_semantic_resolver import MarketInsightMilvusQueryService
from src.services.property_detail_semantic_resolver import PropertyDetailMilvusQueryService


def test_agent_constant_names_follow_snake_case_app_and_model_pairs():
    assert CUSTOMER_INFO_COLLECTOR_MODEL_NAME == "customer_info_collector_agent"
    assert CUSTOMER_INFO_COLLECTOR_AGENT_APP_NAME == CUSTOMER_INFO_COLLECTOR_MODEL_NAME
    assert INTENT_ROUTING_AGENT_APP_NAME == INTENT_ROUTING_MODEL_NAME


def test_property_detail_semantic_query_service_defaults_come_from_settings(monkeypatch):
    monkeypatch.setenv("RAG_PROPERTY_RESOLUTION_COLLECTION", "property_resolution_test")
    monkeypatch.setenv("RAG_PROPERTY_DETAIL_CANDIDATE_LIMIT", "7")
    monkeypatch.setenv("RAG_PROPERTY_DETAIL_SEMANTIC_SCORE_THRESHOLD", "0.77")
    get_settings.cache_clear()

    query_service = PropertyDetailMilvusQueryService(milvus=object())

    assert query_service.collection_name == "property_resolution_test"
    assert query_service.candidate_limit == 7
    assert query_service.semantic_score_threshold == 0.77

    get_settings.cache_clear()


def test_buyer_matching_semantic_query_service_uses_settings(monkeypatch):
    monkeypatch.setenv("RAG_BUYER_MATCHING_CANDIDATE_LIMIT", "6")
    monkeypatch.setenv("RAG_BUYER_MATCHING_SEMANTIC_SCORE_THRESHOLD", "0.55")
    get_settings.cache_clear()
    settings = get_settings()

    query_service = PropertyDetailMilvusQueryService(
        milvus=object(),
        candidate_limit=settings.rag_buyer_matching_candidate_limit,
        semantic_score_threshold=settings.rag_buyer_matching_semantic_score_threshold,
        output_fields=BASE_SEARCH_OUTPUT_FIELDS,
    )

    assert query_service.candidate_limit == 6
    assert query_service.semantic_score_threshold == 0.55

    get_settings.cache_clear()


def test_market_insight_semantic_query_service_defaults_come_from_settings(monkeypatch):
    monkeypatch.setenv("RAG_MARKET_INSIGHT_COLLECTION", "market_insight_test")
    monkeypatch.setenv("RAG_MARKET_INSIGHT_CANDIDATE_LIMIT", "8")
    monkeypatch.setenv("RAG_MARKET_INSIGHT_SEMANTIC_SCORE_THRESHOLD", "0.66")
    monkeypatch.setenv("RAG_MARKET_INSIGHT_FALLBACK_CANDIDATE_COUNT", "4")
    get_settings.cache_clear()

    query_service = MarketInsightMilvusQueryService(milvus=object())

    assert query_service.collection_name == "market_insight_test"
    assert query_service.candidate_limit == 8
    assert query_service.semantic_score_threshold == 0.66
    assert query_service.fallback_candidate_count == 4

    get_settings.cache_clear()
