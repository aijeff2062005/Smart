from src.agents.buyer_matching_agent.buyer_matching_query import BuyerMatchingAgent
from src.agents.structured_outputs.buyer_matching_agent import BuyerMatchingFilters, BuyerMatchingQueryPlan
from src.agents.structured_outputs.intent_routing_agent import InteractionMode
from src.constants import FurnishingStatus, ListingType, PropertyType
from src.schemas import PropertyDetailProcessResult, PropertyDetailSemanticCandidate, PropertyDetailSemanticResolution
from src.services import PropertyDetailSemanticResolverService
from src.services.property_detail_semantic_resolver import PropertyDetailMilvusQueryService
from src.utils.property_filter_normalization_utils import apply_contextual_filter_defaults


class _FakeResolverService:
    def __init__(self, result: PropertyDetailSemanticResolution):
        self.result = result
        self.calls = []

    def resolve(self, plan: BuyerMatchingQueryPlan) -> PropertyDetailSemanticResolution:
        self.calls.append(plan)
        return self.result


class _FakeEmbedder:
    def embed(self, _text):
        return [0.1, 0.2, 0.3, 0.4]


class _FakeMilvusUtils:
    def __init__(self, search_results):
        self.search_results = search_results
        self.calls = []

    def search_vectors(self, **kwargs):
        self.calls.append(kwargs)
        return self.search_results


def test_buyer_matching_query_plan_coerces_null_filters_to_empty_object():
    plan = BuyerMatchingQueryPlan.model_validate(
        {
            "semantic_query": "căn hộ gần trường dưới 3 tỷ",
            "filters": None,
            "clarification_question": None,
        }
    )

    assert plan.filters.model_dump() == {
        "price_gte": None,
        "price_lte": None,
        "listing_type": None,
        "size_gte": None,
        "size_lte": None,
        "rooms_gte": None,
        "rooms_lte": None,
        "floors_gte": None,
        "floors_lte": None,
        "toilets_gte": None,
        "toilets_lte": None,
        "property_type": None,
        "apartment_type": None,
        "house_type": None,
        "land_type": None,
        "commercial_type": None,
        "property_direction": None,
        "balcony_direction": None,
        "furnishing_status": None,
        "legal_information": None,
        "province_name": None,
        "district_name": None,
        "ward_name": None,
    }
    assert plan.reference_listing_id is None


def test_buyer_matching_filters_apply_sale_listing_type_from_buyer_context():
    plan = BuyerMatchingQueryPlan(
        semantic_query="nhà có không gian yên tĩnh và gần trường học",
        filters=BuyerMatchingFilters(price_lte=10000000000),
        clarification_question=None,
    )

    apply_contextual_filter_defaults(plan, state={"customer_info": {"purpose": "BUY"}})

    assert plan.filters.listing_type == ListingType.SALE


def test_buyer_matching_filters_infer_listing_type_from_precise_query_signals():
    sale_plan = BuyerMatchingQueryPlan(
        semantic_query="cần bán nhà quận 7",
        filters=BuyerMatchingFilters(),
        clarification_question=None,
    )
    rent_plan = BuyerMatchingQueryPlan(
        semantic_query="tìm thuê căn hộ quận 7",
        filters=BuyerMatchingFilters(),
        clarification_question=None,
    )

    apply_contextual_filter_defaults(sale_plan, query_text="can ban nha quan 7")
    apply_contextual_filter_defaults(rent_plan, query_text="tim thue can ho quan 7")

    assert sale_plan.filters.listing_type == ListingType.SALE
    assert rent_plan.filters.listing_type == ListingType.RENT


def test_buyer_matching_filters_do_not_infer_sale_from_ban_cong():
    plan = BuyerMatchingQueryPlan(
        semantic_query="căn hộ có ban công thoáng",
        filters=BuyerMatchingFilters(),
        clarification_question=None,
    )

    apply_contextual_filter_defaults(plan, query_text="Tìm căn hộ có ban công thoáng.")

    assert plan.filters.listing_type is None


def test_buyer_matching_filters_inherit_address_filter_expression():
    filters = BuyerMatchingFilters(
        listing_type=ListingType.SALE,
        province_name="Tp Hồ Chí Minh",
        district_name="Quận 7",
    )

    filter_expr = PropertyDetailMilvusQueryService.build_filter_expr(filters)

    assert (
        filter_expr
        == 'listing_type == "Mua bán" and '
        "TEXT_MATCH(province_name, 'Hồ') and "
        "TEXT_MATCH(province_name, 'Chí') and "
        "TEXT_MATCH(province_name, 'Minh') and "
        "TEXT_MATCH(district_name, '7')"
    )


def test_buyer_matching_filters_correct_colloquial_billion_budget_from_query_text():
    plan = BuyerMatchingQueryPlan(
        semantic_query="nhà có không gian yên tĩnh và gần trường học",
        filters=BuyerMatchingFilters(price_lte=1000000000),
        clarification_question=None,
    )

    apply_contextual_filter_defaults(
        plan,
        state={"customer_info": {"purpose": "BUY"}},
        query_text="Tìm căn nhà dưới 10 tỷ có không gian yên tĩnh và gần trường học.",
    )

    assert plan.filters.price_lte == 10000000000
    assert plan.filters.listing_type == ListingType.SALE


def test_buyer_matching_filters_derive_price_range_from_currency_expression():
    plan = BuyerMatchingQueryPlan(
        semantic_query="mua nhà Thủ Đức",
        filters=BuyerMatchingFilters(),
        clarification_question=None,
    )

    apply_contextual_filter_defaults(
        plan,
        query_text="Tìm nhà Thủ Đức khoảng 3 đến 5 tỷ.",
    )

    assert plan.filters.price_gte == 3000000000
    assert plan.filters.price_lte == 5000000000


def test_buyer_matching_filters_derive_lower_price_bound_from_currency_expression():
    plan = BuyerMatchingQueryPlan(
        semantic_query="mua căn hộ Quận 7",
        filters=BuyerMatchingFilters(),
        clarification_question=None,
    )

    apply_contextual_filter_defaults(
        plan,
        query_text="Tìm căn hộ Quận 7 trên 2.5 tỷ.",
    )

    assert plan.filters.price_gte == 2500000000
    assert plan.filters.price_lte is None


def test_buyer_matching_filters_do_not_treat_location_tren_as_lower_price_bound():
    plan = BuyerMatchingQueryPlan(
        semantic_query="căn hộ trên đường Nguyễn Văn Linh giá 5 tỷ",
        filters=BuyerMatchingFilters(),
        clarification_question=None,
    )

    apply_contextual_filter_defaults(
        plan,
        query_text="Tìm căn hộ ở trên đường Nguyễn Văn Linh giá 5 tỷ.",
    )

    assert plan.filters.price_gte is None
    assert plan.filters.price_lte is None


def test_buyer_matching_filters_derive_approximate_price_band_from_currency_expression():
    plan = BuyerMatchingQueryPlan(
        semantic_query="mua căn hộ Quận 7",
        filters=BuyerMatchingFilters(),
        clarification_question=None,
    )

    apply_contextual_filter_defaults(
        plan,
        query_text="Tìm căn hộ Quận 7 khoảng 10 tỷ.",
    )

    assert plan.filters.price_gte == 9000000000
    assert plan.filters.price_lte == 11000000000


def test_buyer_matching_filters_derive_approximate_price_band_from_estimate_wording():
    plan = BuyerMatchingQueryPlan(
        semantic_query="mua nhà Thủ Đức",
        filters=BuyerMatchingFilters(),
        clarification_question=None,
    )

    apply_contextual_filter_defaults(
        plan,
        query_text="Tìm nhà Thủ Đức ước chừng 8 tỷ.",
    )

    assert plan.filters.price_gte == 7200000000
    assert plan.filters.price_lte == 8800000000


def test_buyer_matching_filters_prefer_upper_bound_when_approximate_budget_is_capped():
    plan = BuyerMatchingQueryPlan(
        semantic_query="mua nhà Thủ Đức",
        filters=BuyerMatchingFilters(),
        clarification_question=None,
    )

    apply_contextual_filter_defaults(
        plan,
        query_text="Tìm nhà Thủ Đức khoảng 10 tỷ quay đầu.",
    )

    assert plan.filters.price_gte is None
    assert plan.filters.price_lte == 10000000000


def test_buyer_matching_query_plan_normalizes_reference_listing_id():
    plan = BuyerMatchingQueryPlan.model_validate(
        {
            "reference_listing_id": "101",
            "semantic_query": "căn số 1",
            "filters": {},
            "clarification_question": None,
        }
    )

    assert plan.reference_listing_id == "101"


def test_buyer_matching_query_result_uses_semantic_resolution_only():
    agent = BuyerMatchingAgent(enable_exact_caching=False, enable_tracing=False)
    semantic_resolution = PropertyDetailSemanticResolution(
        semantic_query="mua nhà khu vực Thủ Đức ngân sách 3 đến 5 tỷ",
        filters={
            "price_gte": 3000000000,
            "price_lte": 5000000000,
        },
        milvus_filter_expr="price >= 3000000000 and price <= 5000000000",
        clarification_question=None,
        candidates=[
            PropertyDetailSemanticCandidate(
                id=101,
                subject="Nhà phố Thủ Đức giá 4.2 tỷ",
                category_name="Nhà phố",
                project_name=None,
                region_name="Tp Hồ Chí Minh",
                area_name="Thủ Đức",
                ward_name=None,
                street_number=None,
                street_name=None,
                address="Thủ Đức, Tp Hồ Chí Minh",
                price=4200000000,
                size=64,
                floors=2,
                rooms=3,
                toilets=2,
                semantic_score=0.86,
            )
        ],
    )
    fake_resolver = _FakeResolverService(result=semantic_resolution)
    agent._resolver_service = fake_resolver
    plan = BuyerMatchingQueryPlan(
        semantic_query="mua nhà khu vực Thủ Đức ngân sách 3 đến 5 tỷ",
        filters=BuyerMatchingFilters(price_gte=3000000000, price_lte=5000000000),
        clarification_question=None,
    )

    process_result = agent._resolve_process_result(plan)

    assert isinstance(process_result, PropertyDetailProcessResult)
    assert len(fake_resolver.calls) == 1
    assert fake_resolver.calls[0].semantic_query == plan.semantic_query
    assert process_result.semantic_resolution == semantic_resolution
    assert process_result.semantic_resolution == semantic_resolution


def test_buyer_matching_builds_attachments_from_candidate_images():
    process_result = PropertyDetailProcessResult(
        semantic_resolution=PropertyDetailSemanticResolution(
            semantic_query="căn hộ phù hợp",
            filters={},
            milvus_filter_expr=None,
            clarification_question=None,
            candidates=[
                PropertyDetailSemanticCandidate(
                    id="101",
                    subject="Căn hộ phù hợp",
                    images=[
                        "https://example.com/buyer-1.jpg",
                        "https://example.com/buyer-2.jpg",
                    ],
                    semantic_score=0.82,
                )
            ],
        )
    )

    attachments = BuyerMatchingAgent._build_process_result_attachments(process_result)

    assert attachments == [
        {
            "url": "https://example.com/buyer-1.jpg",
            "size": 0,
            "file_name": "buyer-1.jpg",
            "file_type": "JPG",
        },
        {
            "url": "https://example.com/buyer-2.jpg",
            "size": 0,
            "file_name": "buyer-2.jpg",
            "file_type": "JPG",
        },
    ]


def test_buyer_matching_query_result_keeps_quan_9_basic_finish_candidate_for_thu_duc_budget_case():
    agent = BuyerMatchingAgent(enable_exact_caching=False, enable_tracing=False)
    fake_milvus = _FakeMilvusUtils(
        search_results=[
            [
                {
                    "id": 301,
                    "distance": 0.86,
                    "entity": {
                        "title": "Căn hộ gần Đỗ Xuân Hợp giá 38 tỷ",
                        "property_category": "Căn hộ/Chung cư",
                        "project_name": "The Global City",
                        "province_name": "Tp Hồ Chí Minh",
                        "district_name": "Quận 9",
                        "ward_name": "Phường Long Bình",
                        "street_name": "Đỗ Xuân Hợp",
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
    agent._resolver_service = PropertyDetailSemanticResolverService(
        embedder=_FakeEmbedder(),
        query_service=PropertyDetailMilvusQueryService(
            milvus=fake_milvus,
            candidate_limit=5,
            semantic_score_threshold=0.5,
        ),
    )
    plan = BuyerMatchingQueryPlan(
        semantic_query="căn hộ gần Đỗ Xuân Hợp để an cư lâu dài",
        filters=BuyerMatchingFilters(
            price_gte=30000000000,
            price_lte=50000000000,
            listing_type=ListingType.SALE,
            property_type=PropertyType.APARTMENT_CONDO,
            furnishing_status=FurnishingStatus.BASIC_FINISH,
            province_name="Tp Hồ Chí Minh",
            district_name="Thủ Đức",
        ),
        clarification_question=None,
    )

    process_result = agent._resolve_process_result(plan)

    assert len(process_result.semantic_resolution.candidates) == 1
    assert process_result.semantic_resolution.candidates[0].id == "301"
    assert process_result.semantic_resolution.candidates[0].area_name == "Quận 9"
    assert (
        process_result.semantic_resolution.milvus_filter_expr
        == 'price >= 30000000000 and price <= 50000000000 and listing_type == "Mua bán" and '
        'property_category == "Căn hộ/Chung cư" and '
        '(furnishing_status == "Hoàn thiện cơ bản" or furnishing_status == "Nội thất cơ bản") and '
        "TEXT_MATCH(province_name, 'Hồ') and TEXT_MATCH(province_name, 'Chí') and TEXT_MATCH(province_name, 'Minh') and "
        "((TEXT_MATCH(district_name, 'Thủ') and TEXT_MATCH(district_name, 'Đức')) or (TEXT_MATCH(district_name, '2')) or (TEXT_MATCH(district_name, '9')))"
    )
    assert fake_milvus.calls[0]["filter_expr"] == process_result.semantic_resolution.milvus_filter_expr


def test_buyer_matching_direct_answer_reuses_exact_reference_candidate():
    class _FailingResolver:
        def resolve(self, _plan):
            raise AssertionError("semantic resolver should not be called for direct-answer exact reference reuse")

    agent = BuyerMatchingAgent(enable_exact_caching=False, enable_tracing=False)
    agent._resolver_service = _FailingResolver()
    plan = BuyerMatchingQueryPlan(
        reference_listing_id=101,
        semantic_query="căn số 1 có hợp gia đình trẻ không",
        filters=BuyerMatchingFilters(),
        clarification_question="Bạn muốn căn nào?",
    )

    process_result = agent._resolve_process_result(
        plan,
        interaction_mode=InteractionMode.DIRECT_ANSWER,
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
