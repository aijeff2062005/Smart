import logging

from src.agents.property_detail_agent import PropertyDetailAgent
from src.agents.property_detail_agent.property_detail_query import PropertyDetailAgent as PropertyDetailQueryAgent
from src.agents.structured_outputs.property_detail_agent import (
    PropertyDetailFilters,
    PropertyDetailQueryPlan,
)
from src.constants import FurnishingStatus, ListingType, PropertyDirection, PropertyType
from src.schemas import (
    PropertyDetailProcessResult,
    PropertyDetailSemanticCandidate,
    PropertyDetailSemanticResolution,
)
from src.services.property_detail_semantic_resolver import (
    OLD_VIETNAM_PROVINCE_NAMES,
    PropertyDetailMilvusQueryService,
    PropertyDetailSemanticResolverService,
)


class FakeEmbedder:
    def __init__(self):
        self.calls = []

    def embed(self, text):
        self.calls.append(text)
        return [0.1, 0.2, 0.3, 0.4]


class FakeMilvusUtils:
    def __init__(self, search_results, get_results=None):
        self.search_results = search_results
        self.get_results = get_results or []
        self.calls = []
        self.get_calls = []

    def search_vectors(self, **kwargs):
        self.calls.append(kwargs)
        return self.search_results

    def get_by_primary_key(self, **kwargs):
        self.get_calls.append(kwargs)
        return self.get_results


class FakePropertyDetailResponseAgent:
    def __init__(self):
        self.calls = []

    async def process_message(self, message, process_result, user_id=None, session_id=None):
        self.calls.append(
            {
                "message": message,
                "process_result": process_result,
                "user_id": user_id,
                "session_id": session_id,
            }
        )
        return "Đây là câu trả lời đã được tổng hợp."


def test_build_filter_expr_with_multiple_numeric_constraints():
    filters = PropertyDetailFilters(
        price_gte=7600000000,
        price_lte=8400000000,
        size_gte=60,
        floors_gte=1,
        rooms_lte=2,
        toilets_lte=2,
        listing_type=ListingType.SALE,
        property_type=PropertyType.APARTMENT_CONDO,
        property_direction=PropertyDirection.SOUTHEAST,
        furnishing_status=FurnishingStatus.FULLY_FURNISHED,
    )

    filter_expr = PropertyDetailMilvusQueryService.build_filter_expr(filters)

    assert (
        filter_expr
        == 'price >= 7600000000 and price <= 8400000000 and listing_type == "Mua bán" and size >= 60.0 and bedrooms <= 2 and floors >= 1 and bathrooms <= 2 and property_category == "Căn hộ/Chung cư" and property_direction == "Hướng Đông Nam" and furnishing_status == "Nội thất đầy đủ"'
    )


def test_build_filter_expr_with_address_text_match_constraints():
    filters = PropertyDetailFilters(
        province_name="Tp Hồ Chí Minh",
        district_name="Quận 7",
        ward_name="Phường Tân Phú",
    )

    filter_expr = PropertyDetailMilvusQueryService.build_filter_expr(filters)

    assert (
        filter_expr
        == "TEXT_MATCH(province_name, 'Hồ') and "
        "TEXT_MATCH(province_name, 'Chí') and "
        "TEXT_MATCH(province_name, 'Minh') and "
        "TEXT_MATCH(district_name, '7') and "
        "TEXT_MATCH(ward_name, 'Tân') and "
        "TEXT_MATCH(ward_name, 'Phú')"
    )


def test_build_filter_expr_ignores_address_administrative_prefixes():
    filters = PropertyDetailFilters(
        province_name="Tp. Hồ Chí Minh",
        district_name="TP.Thủ Đức",
        ward_name="P.An Khánh",
    )

    filter_expr = PropertyDetailMilvusQueryService.build_filter_expr(filters)

    assert (
        filter_expr
        == "TEXT_MATCH(province_name, 'Hồ') and "
        "TEXT_MATCH(province_name, 'Chí') and "
        "TEXT_MATCH(province_name, 'Minh') and "
        "((TEXT_MATCH(district_name, 'Thủ') and TEXT_MATCH(district_name, 'Đức')) or (TEXT_MATCH(district_name, '2')) or (TEXT_MATCH(district_name, '9'))) and "
        "TEXT_MATCH(ward_name, 'An') and "
        "TEXT_MATCH(ward_name, 'Khánh')"
    )


def test_build_filter_expr_expands_common_province_aliases():
    filters = PropertyDetailFilters(
        province_name="TP.HCM",
        district_name="Q7",
        ward_name="P. Tân Phú",
    )

    filter_expr = PropertyDetailMilvusQueryService.build_filter_expr(filters)

    assert (
        filter_expr
        == "TEXT_MATCH(province_name, 'Hồ') and "
        "TEXT_MATCH(province_name, 'Chí') and "
        "TEXT_MATCH(province_name, 'Minh') and "
        "TEXT_MATCH(district_name, '7') and "
        "TEXT_MATCH(ward_name, 'Tân') and "
        "TEXT_MATCH(ward_name, 'Phú')"
    )


def test_old_vietnam_province_aliases_cover_63_legacy_provinces():
    assert len(OLD_VIETNAM_PROVINCE_NAMES) == 63

    cases = [
        ("Ba Ria Vung Tau", ["Bà", "Rịa", "Vũng", "Tàu"]),
        ("Dak Lak", ["Đắk", "Lắk"]),
        ("Thua Thien Hue", ["Thừa", "Thiên", "Huế"]),
        ("TP Can Tho", ["Cần", "Thơ"]),
    ]

    for province_name, expected_terms in cases:
        filter_expr = PropertyDetailMilvusQueryService.build_filter_expr(
            PropertyDetailFilters(province_name=province_name)
        )

        assert filter_expr == " and ".join(
            f"TEXT_MATCH(province_name, '{term}')" for term in expected_terms
        )


def test_property_detail_filters_normalize_empty_address_filters():
    filters = PropertyDetailFilters(
        province_name="  ",
        district_name="  Quận   7 ",
        ward_name=None,
    )

    assert filters.province_name is None
    assert filters.district_name == "Quận 7"
    assert filters.ward_name is None


def test_build_filter_expr_escapes_address_text_match_literals():
    filters = PropertyDetailFilters(district_name="Quận D'One")

    filter_expr = PropertyDetailMilvusQueryService.build_filter_expr(filters)

    assert filter_expr == "TEXT_MATCH(district_name, 'D\\'One')"


def test_build_filter_expr_expands_thu_duc_and_basic_finish_alias_groups():
    filters = PropertyDetailFilters(
        price_gte=30000000000,
        price_lte=50000000000,
        listing_type=ListingType.SALE,
        property_type=PropertyType.APARTMENT_CONDO,
        furnishing_status=FurnishingStatus.BASIC_FINISH,
        province_name="Tp Hồ Chí Minh",
        district_name="Thủ Đức",
    )

    filter_expr = PropertyDetailMilvusQueryService.build_filter_expr(filters)

    assert (
        filter_expr
        == 'price >= 30000000000 and price <= 50000000000 and listing_type == "Mua bán" and '
        'property_category == "Căn hộ/Chung cư" and '
        '(furnishing_status == "Hoàn thiện cơ bản" or furnishing_status == "Nội thất cơ bản") and '
        "TEXT_MATCH(province_name, 'Hồ') and TEXT_MATCH(province_name, 'Chí') and TEXT_MATCH(province_name, 'Minh') and "
        "((TEXT_MATCH(district_name, 'Thủ') and TEXT_MATCH(district_name, 'Đức')) or (TEXT_MATCH(district_name, '2')) or (TEXT_MATCH(district_name, '9')))"
    )


def test_build_filter_expr_keeps_quan_9_exact_without_broadening_to_thu_duc_group():
    filters = PropertyDetailFilters(district_name="Quận 9")

    filter_expr = PropertyDetailMilvusQueryService.build_filter_expr(filters)

    assert filter_expr == "TEXT_MATCH(district_name, '9')"


def test_build_filter_expr_keeps_non_basic_finish_as_exact_match():
    filters = PropertyDetailFilters(furnishing_status=FurnishingStatus.FULLY_FURNISHED)

    filter_expr = PropertyDetailMilvusQueryService.build_filter_expr(filters)

    assert filter_expr == 'furnishing_status == "Nội thất đầy đủ"'


def test_transform_search_result_maps_legacy_and_new_field_names():
    result = {
        "id": "131490174",
        "distance": 0.91,
        "entity": {
            "title": "Căn hộ Midtown 8 tỷ",
            "property_category": "Căn hộ/Chung cư",
            "project_name": "Midtown",
            "province_name": "Tp Hồ Chí Minh",
            "district_name": "Quận 7",
            "street_number": "E2.02",
            "street_name": "Đường Số 16",
            "full_address": "Phú Mỹ Hưng, Quận 7",
            "price": 8000000000,
            "listing_type": "Mua bán",
            "size": 63,
            "floors": 2,
            "bedrooms": 1,
            "bathrooms": 1,
            "content": "Mô tả căn hộ",
            "legal_information": "Sổ hồng",
            "attachments": ["https://example.com/1.jpg"],
            "property_direction": "Đông Nam",
            "furnishing_status": "Full nội thất",
            "food_poi_count": 169,
            "food_poi": [{"name": "Quán Cỏ May", "distance_m": 284.8, "subcategory": "restaurant"}],
        },
    }

    candidate = PropertyDetailMilvusQueryService.transform_search_result(result)

    assert candidate.id == "131490174"
    assert candidate.subject == "Căn hộ Midtown 8 tỷ"
    assert candidate.category_name == "Căn hộ/Chung cư"
    assert candidate.listing_type == "Mua bán"
    assert candidate.region_name == "Tp Hồ Chí Minh"
    assert candidate.area_name == "Quận 7"
    assert candidate.rooms == 1
    assert candidate.toilets == 1
    assert candidate.body == "Mô tả căn hộ"
    assert candidate.property_legal_document == "Sổ hồng"
    assert candidate.images == ["https://example.com/1.jpg"]
    assert candidate.direction == "Đông Nam"
    assert candidate.furnishing_sell == "Full nội thất"
    assert candidate.nearby_amenities[0].category == "food"
    assert candidate.nearby_amenities[0].count == 169
    assert candidate.nearby_amenities[0].pois[0].name == "Quán Cỏ May"
    assert candidate.semantic_score == 0.91


def test_search_candidates_keeps_quan_9_basic_finish_candidate_for_thu_duc_basic_finish_filter():
    fake_milvus = FakeMilvusUtils(
        search_results=[
            [
                {
                    "id": 301,
                    "distance": 0.91,
                    "entity": {
                        "title": "Căn hộ gần Đỗ Xuân Hợp giá 38 tỷ",
                        "property_category": "Căn hộ/Chung cư",
                        "project_name": "The Global City",
                        "province_name": "Tp Hồ Chí Minh",
                        "district_name": "Quận 9",
                        "ward_name": "Phường Long Bình",
                        "full_address": "Đỗ Xuân Hợp, Quận 9, Tp Hồ Chí Minh",
                        "price": 38000000000,
                        "listing_type": "Mua bán",
                        "size": 118,
                        "floors": 1,
                        "bedrooms": 3,
                        "bathrooms": 2,
                        "furnishing_status": "Nội thất cơ bản",
                    },
                }
            ]
        ]
    )
    query_service = PropertyDetailMilvusQueryService(
        milvus=fake_milvus,
        semantic_score_threshold=0.5,
    )
    filters = PropertyDetailFilters(
        price_gte=30000000000,
        price_lte=50000000000,
        listing_type=ListingType.SALE,
        property_type=PropertyType.APARTMENT_CONDO,
        furnishing_status=FurnishingStatus.BASIC_FINISH,
        province_name="Tp Hồ Chí Minh",
        district_name="Thủ Đức",
    )

    filter_expr, candidates = query_service.search_candidates(
        query_vector=[0.1, 0.2, 0.3, 0.4],
        filters=filters,
    )

    assert len(candidates) == 1
    assert candidates[0].id == "301"
    assert candidates[0].area_name == "Quận 9"
    assert candidates[0].furnishing_sell == "Nội thất cơ bản"
    assert (
        'furnishing_status == "Hoàn thiện cơ bản" or furnishing_status == "Nội thất cơ bản"'
        in filter_expr
    )
    assert "TEXT_MATCH(district_name, '9')" in filter_expr


def test_search_candidates_still_applies_semantic_score_threshold_after_filter_expansion():
    fake_milvus = FakeMilvusUtils(
        search_results=[
            [
                {
                    "id": 302,
                    "distance": 0.49,
                    "entity": {
                        "title": "Căn hộ gần Đỗ Xuân Hợp giá 38 tỷ",
                        "property_category": "Căn hộ/Chung cư",
                        "province_name": "Tp Hồ Chí Minh",
                        "district_name": "Quận 9",
                        "full_address": "Đỗ Xuân Hợp, Quận 9, Tp Hồ Chí Minh",
                        "price": 38000000000,
                        "listing_type": "Mua bán",
                        "furnishing_status": "Nội thất cơ bản",
                    },
                }
            ]
        ]
    )
    query_service = PropertyDetailMilvusQueryService(
        milvus=fake_milvus,
        semantic_score_threshold=0.5,
    )
    filters = PropertyDetailFilters(
        furnishing_status=FurnishingStatus.BASIC_FINISH,
        district_name="Thủ Đức",
    )

    _filter_expr, candidates = query_service.search_candidates(
        query_vector=[0.1, 0.2, 0.3, 0.4],
        filters=filters,
    )

    assert candidates == []


def test_resolve_process_result_returns_semantic_candidates_from_milvus_only():
    agent = PropertyDetailQueryAgent(enable_exact_caching=False, enable_tracing=False)
    fake_embedder = FakeEmbedder()
    fake_milvus = FakeMilvusUtils(
        search_results=[
            [
                {
                    "id": 131490174,
                    "distance": 0.91,
                    "entity": {
                        "title": "Căn hộ Midtown 8 tỷ",
                        "property_category": "Căn hộ/Chung cư",
                        "project_name": "Midtown",
                        "province_name": "Tp Hồ Chí Minh",
                        "district_name": "Quận 7",
                        "ward_name": "Phường Tân Phú",
                        "street_number": "E2.02",
                        "street_name": "Đường Số 16",
                        "full_address": "Phú Mỹ Hưng, Quận 7",
                        "price": 8000000000,
                        "size": 63,
                        "floors": 2,
                        "bedrooms": 1,
                        "bathrooms": 1,
                        "content": "Mô tả chi tiết căn Midtown",
                        "legal_information": "Sổ hồng",
                        "attachments": ["https://example.com/1.jpg"],
                    },
                }
            ]
        ]
    )
    agent._resolver_service = PropertyDetailSemanticResolverService(
        embedder=fake_embedder,
        query_service=PropertyDetailMilvusQueryService(milvus=fake_milvus),
    )
    plan = PropertyDetailQueryPlan(
        semantic_query="căn hộ Midtown Phú Mỹ Hưng 8 tỷ",
        filters=PropertyDetailFilters(
            price_gte=7600000000,
            price_lte=8400000000,
            floors_gte=2,
            toilets_gte=1,
        ),
        clarification_question=None,
    )

    process_result = agent._resolve_process_result(plan)

    assert process_result is not None
    resolution = process_result.semantic_resolution
    assert resolution.semantic_query == "căn hộ Midtown Phú Mỹ Hưng 8 tỷ"
    assert (
        resolution.milvus_filter_expr
        == "price >= 7600000000 and price <= 8400000000 and floors >= 2 and bathrooms >= 1"
    )
    assert resolution.clarification_question is None
    assert len(resolution.candidates) == 1
    assert resolution.candidates[0].id == "131490174"
    assert resolution.candidates[0].body == "Mô tả chi tiết căn Midtown"
    assert resolution.candidates[0].images == ["https://example.com/1.jpg"]
    assert fake_embedder.calls == ["căn hộ Midtown Phú Mỹ Hưng 8 tỷ"]
    assert fake_milvus.calls[0]["anns_field"] == "embedding"


def test_property_detail_resolver_logs_milvus_query_plan(caplog):
    fake_embedder = FakeEmbedder()
    fake_milvus = FakeMilvusUtils(search_results=[[]])
    resolver = PropertyDetailSemanticResolverService(
        embedder=fake_embedder,
        query_service=PropertyDetailMilvusQueryService(milvus=fake_milvus),
    )
    plan = PropertyDetailQueryPlan(
        semantic_query="căn hộ Midtown Phú Mỹ Hưng 8 tỷ",
        filters=PropertyDetailFilters(
            price_gte=7600000000,
            price_lte=8400000000,
            rooms_gte=2,
        ),
        clarification_question=None,
    )

    with caplog.at_level(logging.INFO, logger="src.services.property_detail_semantic_resolver"):
        resolver.resolve(plan)

    assert "Milvus query plan | domain=property_detail" in caplog.text
    assert '"embedding_text": "căn hộ Midtown Phú Mỹ Hưng 8 tỷ"' in caplog.text
    assert '"filter_expr": "price >= 7600000000 and price <= 8400000000 and bedrooms >= 2"' in caplog.text
    assert '"collection":' in caplog.text
    assert '"anns_field": "embedding"' in caplog.text
    assert '"candidate_limit":' in caplog.text
    assert '"semantic_score_threshold":' in caplog.text
    assert '"search_params": {' in caplog.text
    assert '"output_fields": [' in caplog.text
    assert '"query_plan": {' not in caplog.text
    assert '"semantic_query": "căn hộ Midtown Phú Mỹ Hưng 8 tỷ"' not in caplog.text
    assert '"price_gte": 7600000000' not in caplog.text
    assert '"price_lte": 8400000000' not in caplog.text
    assert '"rooms_gte": 2' not in caplog.text
    assert '"rooms_lte": null' not in caplog.text
    assert "Milvus query result | domain=property_detail" in caplog.text


def test_process_result_to_response_context_prunes_internal_fields():
    process_result = PropertyDetailProcessResult(
        semantic_resolution=PropertyDetailSemanticResolution(
            semantic_query="  căn hộ Midtown  ",
            filters={"price_gte": 7600000000, "price_lte": None},
            milvus_filter_expr="",
            clarification_question=None,
            candidates=[
                PropertyDetailSemanticCandidate(
                    id=131490174,
                    subject="  Căn hộ Midtown 8 tỷ  ",
                    category_name="  Căn hộ/Chung cư ",
                    project_name=" ",
                    region_name="Tp Hồ Chí Minh",
                    area_name="Quận 7",
                    ward_name="",
                    street_number=None,
                    street_name="Đường Số 16",
                    address="",
                    price=8000000000,
                    size=63,
                    floors=2,
                    rooms=1,
                    toilets=1,
                    semantic_score=0.91,
                    images=["https://example.com/1.jpg", "", " "],
                )
            ],
        )
    )

    internal_context = process_result.to_internal_context()
    response_context = process_result.to_response_context()

    assert internal_context["semantic_resolution"]["candidates"][0]["id"] == "131490174"
    assert "id" not in response_context["semantic_resolution"]["key_facts"][0]
    assert response_context["semantic_resolution"]["key_facts"][0]["subject"] == "Căn hộ Midtown 8 tỷ"
    assert response_context["semantic_resolution"]["key_facts"][0]["images"] == ["https://example.com/1.jpg"]


def test_debug_payload_uses_semantic_candidates():
    process_result = PropertyDetailProcessResult(
        semantic_resolution=PropertyDetailSemanticResolution(
            semantic_query="x",
            filters={},
            milvus_filter_expr=None,
            clarification_question=None,
            candidates=[
                PropertyDetailSemanticCandidate(
                    id=101,
                    subject="Nhà phố",
                    semantic_score=0.8,
                    nearby_amenities=[
                        {
                            "category": "food",
                            "label": "Ăn uống",
                            "count": 10,
                            "pois": [{"name": "Quán A", "distance_m": 120}],
                        }
                    ],
                )
            ],
        )
    )

    debug_payload = PropertyDetailAgent._build_debug_payload({"semantic_query": "x"}, process_result)

    assert debug_payload["semantic_candidates"]["records"][0]["nearby_amenities_count"] == 1
    assert debug_payload["semantic_candidates"]["records"][0]["nearby_amenities_preview"][0]["closest_poi"] == "Quán A"


def test_property_detail_query_exact_reference_reuses_prior_candidate():
    class _FailingResolver:
        def resolve(self, _plan):
            raise AssertionError("semantic resolver should not be called for exact reference reuse")

    agent = PropertyDetailQueryAgent(enable_exact_caching=False, enable_tracing=False)
    agent._resolver_service = _FailingResolver()
    plan = PropertyDetailQueryPlan(
        reference_listing_id=101,
        semantic_query="căn số 1 có pháp lý gì",
        filters=PropertyDetailFilters(),
        clarification_question="Bạn muốn căn nào?",
    )

    process_result = agent._resolve_process_result(
        plan,
        candidate_payload={
            "id": 101,
            "subject": "Nhà phố Thủ Đức giá 4.2 tỷ",
            "category_name": "Nhà phố",
            "region_name": "Tp Hồ Chí Minh",
            "area_name": "Thủ Đức",
            "address": "Thủ Đức, Tp Hồ Chí Minh",
            "price": 4200000000,
            "size": 64,
            "floors": 2,
            "rooms": 3,
            "toilets": 2,
            "semantic_score": 0.86,
        },
    )

    assert process_result.semantic_resolution.clarification_question is None
    assert [candidate.id for candidate in process_result.semantic_resolution.candidates] == ["101"]


def test_property_detail_query_exact_reference_hydrates_full_candidate_fields():
    agent = PropertyDetailQueryAgent(enable_exact_caching=False, enable_tracing=False)
    fake_milvus = FakeMilvusUtils(
        search_results=[],
        get_results=[
            {
                "id": "101",
                "title": "Nhà phố Thủ Đức giá 4.2 tỷ",
                "property_category": "Nhà phố",
                "province_name": "Tp Hồ Chí Minh",
                "district_name": "Thủ Đức",
                "full_address": "Thủ Đức, Tp Hồ Chí Minh",
                "price": 4200000000,
                "size": 64,
                "floors": 2,
                "bedrooms": 3,
                "bathrooms": 2,
                "content": "Mô tả chi tiết từ Milvus",
                "legal_information": "Sổ hồng riêng",
                "attachments": ["https://example.com/full.jpg"],
                "property_direction": "Đông Nam",
                "furnishing_status": "Nội thất cơ bản",
                "food_poi_count": 2,
                "food_poi": [{"name": "Quán A", "distance_m": 100}],
            }
        ],
    )
    agent._resolver_service = PropertyDetailSemanticResolverService(
        embedder=FakeEmbedder(),
        query_service=PropertyDetailMilvusQueryService(
            milvus=fake_milvus,
            output_fields=["content", "attachments", "legal_information", "food_poi_count", "food_poi"],
        ),
    )
    plan = PropertyDetailQueryPlan(
        reference_listing_id=101,
        semantic_query="căn số 1 có pháp lý gì",
        filters=PropertyDetailFilters(),
        clarification_question=None,
    )

    process_result = agent._resolve_process_result(
        plan,
        candidate_payload={
            "id": 101,
            "subject": "Nhà phố Thủ Đức giá 4.2 tỷ",
            "category_name": "Nhà phố",
            "region_name": "Tp Hồ Chí Minh",
            "area_name": "Thủ Đức",
            "price": 4200000000,
            "size": 64,
            "floors": 2,
            "rooms": 3,
            "toilets": 2,
            "semantic_score": 0.86,
        },
    )

    candidate = process_result.semantic_resolution.candidates[0]
    assert candidate.id == "101"
    assert candidate.body == "Mô tả chi tiết từ Milvus"
    assert candidate.property_legal_document == "Sổ hồng riêng"
    assert candidate.images == ["https://example.com/full.jpg"]
    assert candidate.direction == "Đông Nam"
    assert candidate.furnishing_sell == "Nội thất cơ bản"
    assert candidate.nearby_amenities[0].count == 2
    assert candidate.semantic_score == 0.86
    assert fake_milvus.get_calls[0]["ids"] == ["101"]


def test_property_detail_filters_normalize_price_float_literals_and_range_order():
    filters = PropertyDetailFilters(
        price_gte=6000000000.0,
        price_lte=5000000000.0,
    )

    assert filters.price_gte == 5000000000
    assert filters.price_lte == 6000000000
    assert PropertyDetailMilvusQueryService.build_filter_expr(filters) == "price >= 5000000000 and price <= 6000000000"
