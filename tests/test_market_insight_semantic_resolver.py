import logging

from src.agents.structured_outputs.market_insight_agent import MarketInsightQueryPlan
from src.services.market_insight_semantic_resolver import (
    MarketInsightSemanticResolverService,
    build_structured_search_text,
    normalize_query_text,
)


class FakeMarketInsightEmbedder:
    def __init__(self):
        self.calls = []

    def embed_batch(self, texts):
        self.calls.append(texts)
        return [[0.1, 0.2, 0.3] for _ in texts]


class FakeMarketInsightQueryService:
    collection_name = "market_insight"
    candidate_limit = 5
    semantic_score_threshold = 0.7

    def __init__(self):
        self.calls = []
        self.search_params = {"metric_type": "COSINE", "params": {"ef": 64}}

    def search_candidates(self, query_vectors):
        self.calls.append(query_vectors)
        return []


def test_normalize_query_text_expands_common_abbreviations() -> None:
    normalized = normalize_query_text("gia can ho HCMC Q1 2025 khu CBD")
    assert "Thành phố Hồ Chí Minh" in normalized
    assert "quý 1 năm 2025" in normalized
    assert "khu trung tâm" in normalized


def test_normalize_query_text_expands_common_hcm_aliases() -> None:
    normalized = normalize_query_text("so sanh TPHCM, TP HCM, TP.HCM va Sai Gon")

    assert normalized.count("Thành phố Hồ Chí Minh") == 4


def test_build_structured_search_text_uses_structured_fields() -> None:
    text = build_structured_search_text(
        query="so sánh giá căn hộ Quận 1 và Thủ Đức năm 2025",
        analysis_goal="so sánh thị trường căn hộ",
        target_locations=["Quận 1", "Thủ Đức"],
        target_segments=["căn hộ"],
        target_periods=["năm 2025"],
        focus_metrics=["giá và mặt bằng giá"],
    )
    assert "Mục tiêu: so sánh thị trường căn hộ" in text
    assert "Truy vấn chính: so sánh giá căn hộ Quận 1 và Thủ Đức năm 2025" in text
    assert "Khu vực: Quận 1; Thủ Đức" in text
    assert "Phân khúc: căn hộ" in text
    assert "Thời gian: năm 2025" in text
    assert "Chỉ số quan tâm: giá và mặt bằng giá" in text


def test_build_search_texts_uses_plan_structure_instead_of_regex_inference() -> None:
    plan = MarketInsightQueryPlan(
        semantic_query="so sánh giá căn hộ Quận 1 và Thủ Đức năm 2025",
        analysis_goal="so sánh thị trường căn hộ",
        target_locations=["Quận 1", "Thủ Đức"],
        target_segments=["căn hộ"],
        target_periods=["năm 2025"],
        focus_metrics=["giá và mặt bằng giá"],
        alternate_queries=[
            "căn hộ Quận 1 năm 2025",
            "căn hộ Thủ Đức năm 2025",
            "giá căn hộ Thành phố Hồ Chí Minh năm 2025",
        ],
        clarification_question=None,
    )
    search_texts = MarketInsightSemanticResolverService.build_search_texts(plan)
    assert len(search_texts) == 4
    assert all("Mục tiêu: so sánh thị trường căn hộ" in text for text in search_texts)
    assert all("Phân khúc: căn hộ" in text for text in search_texts)
    assert all("Thời gian: năm 2025" in text for text in search_texts)
    assert any("Khu vực: Quận 1; Thủ Đức" in text for text in search_texts)


def test_query_plan_normalizes_structured_fields() -> None:
    plan = MarketInsightQueryPlan(
        semantic_query="  giá căn hộ Q1 2025  ",
        analysis_goal="  đánh giá xu hướng giá  ",
        target_locations=[" Quận 1 ", "Quận 1", " Thủ Đức "],
        target_segments=[" căn hộ ", "căn hộ"],
        target_periods=[" năm 2025 ", "năm 2025"],
        focus_metrics=[" giá và mặt bằng giá ", "giá và mặt bằng giá"],
        alternate_queries=[" căn hộ Quận 1 năm 2025 ", "căn hộ Quận 1 năm 2025"],
        clarification_question="  Bạn muốn xem thêm quý nào?  ",
    )
    assert plan.analysis_goal == "đánh giá xu hướng giá"
    assert plan.target_locations == ["Quận 1", "Thủ Đức"]
    assert plan.target_segments == ["căn hộ"]
    assert plan.target_periods == ["năm 2025"]
    assert plan.focus_metrics == ["giá và mặt bằng giá"]
    assert plan.alternate_queries == ["căn hộ Quận 1 năm 2025"]
    assert plan.clarification_question == "Bạn muốn xem thêm quý nào?"


def test_market_insight_resolver_logs_milvus_query_plan(caplog) -> None:
    embedder = FakeMarketInsightEmbedder()
    query_service = FakeMarketInsightQueryService()
    resolver = MarketInsightSemanticResolverService(
        embedder=embedder,
        query_service=query_service,
    )
    plan = MarketInsightQueryPlan(
        semantic_query="giá căn hộ Q1 2025",
        analysis_goal="đánh giá xu hướng giá",
        target_locations=["Quận 1"],
        target_segments=["căn hộ"],
        target_periods=["năm 2025"],
        focus_metrics=["giá bán"],
        alternate_queries=["giá căn hộ Quận 1 năm 2025"],
        clarification_question=None,
    )

    with caplog.at_level(logging.INFO, logger="src.services.market_insight_semantic_resolver"):
        resolver.resolve(plan)

    assert "Milvus query plan | domain=market_insight" in caplog.text
    assert '"embedding_texts": [' in caplog.text
    assert "Mục tiêu: đánh giá xu hướng giá" in caplog.text
    assert "Truy vấn chính: giá căn hộ quý 1 năm 2025" in caplog.text
    assert '"filter_expr": ""' in caplog.text
    assert '"collection": "market_insight"' in caplog.text
    assert '"anns_field": "embedding"' in caplog.text
    assert '"candidate_limit": 5' in caplog.text
    assert '"semantic_score_threshold": 0.7' in caplog.text
    assert '"search_params": {' in caplog.text
    assert '"query_plan": {' not in caplog.text
    assert '"semantic_query": "giá căn hộ Q1 2025"' not in caplog.text
    assert '"analysis_goal": "đánh giá xu hướng giá"' not in caplog.text
    assert "Milvus query result | domain=market_insight" in caplog.text
