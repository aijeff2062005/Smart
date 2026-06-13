import logging
import re
import unicodedata
from typing import Any

from src.agents.structured_outputs.property_detail_agent import (
    PropertyDetailFilters,
    PropertyDetailQueryPlan,
)
from src.configs.config import get_settings
from src.constants import FurnishingStatus
from src.schemas import (
    PropertyDetailSemanticCandidate,
    PropertyDetailSemanticResolution,
)
from src.utils.embedder_utils import Embedder
from src.utils.logging_utils import format_json_payload
from src.utils.milvus_utils import MilvusUtils

logger = logging.getLogger(__name__)

DEFAULT_SEARCH_PARAMS = {"metric_type": "COSINE", "params": {"ef": 64}}
BASE_SEARCH_OUTPUT_FIELDS = [
    "title",
    "property_category",
    "project_name",
    "province_name",
    "district_name",
    "ward_name",
    "street_number",
    "street_name",
    "full_address",
    "price",
    "listing_type",
    "size",
    "floors",
    "bedrooms",
    "bathrooms",
]
PROPERTY_DETAIL_EXTRA_OUTPUT_FIELDS = [
    "content",
    "legal_information",
    "attachments",
    "property_direction",
    "house_type",
    "apartment_type",
    "furnishing_status",
    "balcony_direction",
]
POI_CATEGORY_NAMES = (
    "food",
    "religious",
    "finance",
    "healthcare",
    "retail",
    "public_services",
    "police_station",
    "education",
    "entertainment",
    "leisure",
    "transport",
)
PROPERTY_DETAIL_SEARCH_OUTPUT_FIELDS = [
    *BASE_SEARCH_OUTPUT_FIELDS,
    *PROPERTY_DETAIL_EXTRA_OUTPUT_FIELDS,
    *[field for category in POI_CATEGORY_NAMES for field in (f"{category}_poi_count", f"{category}_poi")],
]
ADDRESS_ADMIN_PREFIXES_BY_FIELD = {
    "province_name": (
        r"tỉnh\s+",
        r"thành\s+phố\s+",
        r"tp\.\s*",
        r"tp\s+",
        r"t\.p\.\s*",
    ),
    "district_name": (
        r"quận\s+",
        r"huyện\s+",
        r"thị\s+xã\s+",
        r"thành\s+phố\s+",
        r"q\.\s*",
        r"q\s+",
        r"q(?=\d)",
        r"h\.\s*",
        r"h\s+",
        r"h(?=\d)",
        r"tx\.\s*",
        r"tx\s+",
        r"tp\.\s*",
        r"tp\s+",
        r"t\.p\.\s*",
    ),
    "ward_name": (
        r"phường\s+",
        r"xã\s+",
        r"thị\s+trấn\s+",
        r"p\.\s*",
        r"p\s+",
        r"p(?=\d)",
        r"x\.\s*",
        r"x\s+",
        r"tt\.\s*",
        r"tt\s+",
    ),
}
ADDRESS_ADMIN_PREFIX_RE_BY_FIELD = {
    field_name: re.compile(
        rf"^\s*(?:{'|'.join(prefixes)})",
        flags=re.IGNORECASE,
    )
    for field_name, prefixes in ADDRESS_ADMIN_PREFIXES_BY_FIELD.items()
}


def _strip_address_admin_prefix_value(field_name: str, value: str) -> str:
    prefix_re = ADDRESS_ADMIN_PREFIX_RE_BY_FIELD.get(field_name)
    if prefix_re is None:
        return value

    previous_value = value
    while True:
        stripped_value = prefix_re.sub("", previous_value, count=1)
        if stripped_value == previous_value:
            return stripped_value
        previous_value = stripped_value


OLD_VIETNAM_PROVINCE_NAMES: tuple[str, ...] = (
    "An Giang",
    "Bà Rịa Vũng Tàu",
    "Bắc Giang",
    "Bắc Kạn",
    "Bạc Liêu",
    "Bắc Ninh",
    "Bến Tre",
    "Bình Định",
    "Bình Dương",
    "Bình Phước",
    "Bình Thuận",
    "Cà Mau",
    "Cần Thơ",
    "Cao Bằng",
    "Đà Nẵng",
    "Đắk Lắk",
    "Đắk Nông",
    "Điện Biên",
    "Đồng Nai",
    "Đồng Tháp",
    "Gia Lai",
    "Hà Giang",
    "Hà Nam",
    "Hà Nội",
    "Hà Tĩnh",
    "Hải Dương",
    "Hải Phòng",
    "Hậu Giang",
    "Hòa Bình",
    "Hưng Yên",
    "Khánh Hòa",
    "Kiên Giang",
    "Kon Tum",
    "Lai Châu",
    "Lâm Đồng",
    "Lạng Sơn",
    "Lào Cai",
    "Long An",
    "Nam Định",
    "Nghệ An",
    "Ninh Bình",
    "Ninh Thuận",
    "Phú Thọ",
    "Phú Yên",
    "Quảng Bình",
    "Quảng Nam",
    "Quảng Ngãi",
    "Quảng Ninh",
    "Quảng Trị",
    "Sóc Trăng",
    "Sơn La",
    "Tây Ninh",
    "Thái Bình",
    "Thái Nguyên",
    "Thanh Hóa",
    "Thừa Thiên Huế",
    "Tiền Giang",
    "Thành phố Hồ Chí Minh",
    "Trà Vinh",
    "Tuyên Quang",
    "Vĩnh Long",
    "Vĩnh Phúc",
    "Yên Bái",
)
PROVINCE_SPECIAL_ALIASES: dict[str, tuple[str, ...]] = {
    "Thành phố Hồ Chí Minh": (
        "Hồ Chí Minh",
        "HCM",
        "TPHCM",
        "TP HCM",
        "TP.HCM",
        "HCMC",
        "Sài Gòn",
        "Sai Gon",
        "SG",
    ),
    "Hà Nội": ("HN", "Ha Noi", "Hanoi"),
    "Đà Nẵng": ("Da Nang", "Danang"),
    "Bà Rịa Vũng Tàu": ("Bà Rịa - Vũng Tàu", "Ba Ria Vung Tau", "BRVT"),
    "Đắk Lắk": ("Đăk Lăk", "Dak Lak", "Dac Lac"),
    "Đắk Nông": ("Đăk Nông", "Dak Nong", "Dac Nong"),
    "Thừa Thiên Huế": ("Thừa Thiên - Huế", "Hue", "Huế"),
}


def _strip_vietnamese_diacritics(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value)
    without_marks = "".join(character for character in normalized if not unicodedata.combining(character))
    return without_marks.replace("Đ", "D").replace("đ", "d")


def _canonical_province_search_name(province_name: str) -> str:
    return _strip_address_admin_prefix_value("province_name", province_name)


def _normalize_alias_lookup_key(value: str) -> str:
    normalized = _strip_vietnamese_diacritics(value).casefold()
    return " ".join(normalized.split())


def _build_province_alias_replacements() -> tuple[tuple[re.Pattern[str], str], ...]:
    replacements: list[tuple[re.Pattern[str], str]] = []
    for province_name in OLD_VIETNAM_PROVINCE_NAMES:
        search_name = _canonical_province_search_name(province_name)
        aliases: set[str] = {
            province_name,
            search_name,
            _strip_vietnamese_diacritics(province_name),
            _strip_vietnamese_diacritics(search_name),
            *PROVINCE_SPECIAL_ALIASES.get(province_name, ()),
        }
        for alias in sorted(aliases, key=lambda value: len(value), reverse=True):
            alias_pattern = re.escape(alias.strip())
            alias_pattern = re.sub(r"(?:\\\s|\\-)+", lambda _: r"[\s.-]+", alias_pattern)
            replacements.append((re.compile(rf"^\s*{alias_pattern}\s*$", flags=re.IGNORECASE), search_name))
    return tuple(replacements)


ADDRESS_ALIAS_REPLACEMENTS_BY_FIELD = {
    "province_name": _build_province_alias_replacements(),
}
DISTRICT_ALIAS_GROUPS_BY_KEY: dict[str, tuple[str, ...]] = {
    "thu duc": ("Thủ Đức", "Quận 2", "Quận 9"),
}
FURNISHING_STATUS_EQUIVALENT_VALUES: dict[str, tuple[str, ...]] = {
    FurnishingStatus.BASIC_FINISH.value: (
        FurnishingStatus.BASIC_FINISH.value,
        "Nội thất cơ bản",
    ),
}


class PropertyDetailMilvusQueryService:
    """Service responsible for translating structured filters into Milvus search requests."""

    def __init__(
        self,
        milvus: MilvusUtils | None = None,
        collection_name: str | None = None,
        candidate_limit: int | None = None,
        semantic_score_threshold: float | None = None,
        output_fields: list[str] | None = None,
        search_params: dict[str, Any] | None = None,
    ):
        settings = get_settings()
        self.milvus = milvus or MilvusUtils()
        self.collection_name = collection_name or settings.rag_property_resolution_collection
        self.candidate_limit = candidate_limit or settings.rag_property_detail_candidate_limit
        self.semantic_score_threshold = (
            semantic_score_threshold
            if semantic_score_threshold is not None
            else settings.rag_property_detail_semantic_score_threshold
        )
        self.output_fields = output_fields or BASE_SEARCH_OUTPUT_FIELDS
        self.search_params = search_params or DEFAULT_SEARCH_PARAMS

    @staticmethod
    def _int_literal(value: int | float | None) -> str | None:
        if value is None:
            return None
        return str(int(value))

    @staticmethod
    def _escape_text_match_literal(value: str) -> str:
        return value.replace("\\", "\\\\").replace("'", "\\'")

    @staticmethod
    def _strip_address_admin_prefix(field_name: str, value: str) -> str:
        return _strip_address_admin_prefix_value(field_name, value)

    @staticmethod
    def _normalize_address_alias(field_name: str, value: str) -> str:
        for pattern, replacement in ADDRESS_ALIAS_REPLACEMENTS_BY_FIELD.get(field_name, ()):
            if pattern.search(value):
                return replacement
        return value

    @staticmethod
    def _build_text_match_clauses(field_name: str, value: str | None) -> list[str]:
        if value is None:
            return []

        searchable_value = PropertyDetailMilvusQueryService._normalize_address_alias(field_name, str(value))
        searchable_value = PropertyDetailMilvusQueryService._strip_address_admin_prefix(
            field_name,
            searchable_value,
        )
        searchable_value = PropertyDetailMilvusQueryService._normalize_address_alias(field_name, searchable_value)
        terms = [term.strip(".,;:()[]{}") for term in searchable_value.split()]
        terms = [term for term in terms if term]
        return [
            f"TEXT_MATCH({field_name}, '{PropertyDetailMilvusQueryService._escape_text_match_literal(term)}')"
            for term in terms
        ]

    @staticmethod
    def _build_text_match_group_clause(field_name: str, values: tuple[str, ...]) -> str | None:
        branches: list[str] = []
        for raw_value in values:
            text_match_clauses = PropertyDetailMilvusQueryService._build_text_match_clauses(field_name, raw_value)
            if not text_match_clauses:
                continue
            branches.append(f"({' and '.join(text_match_clauses)})")
        if not branches:
            return None
        return f"({' or '.join(branches)})"

    @staticmethod
    def _build_furnishing_status_clause(filters: PropertyDetailFilters) -> str | None:
        if filters.furnishing_status is None:
            return None

        equivalent_values = FURNISHING_STATUS_EQUIVALENT_VALUES.get(filters.furnishing_status.value)
        if equivalent_values is None:
            return f'furnishing_status == "{filters.furnishing_status.value}"'

        equivalents = " or ".join(f'furnishing_status == "{value}"' for value in equivalent_values)
        return f"({equivalents})"

    @staticmethod
    def _build_address_clauses(field_name: str, value: str | None) -> list[str]:
        if value is None:
            return []

        searchable_value = PropertyDetailMilvusQueryService._normalize_address_alias(field_name, str(value))
        searchable_value = PropertyDetailMilvusQueryService._strip_address_admin_prefix(
            field_name,
            searchable_value,
        )
        searchable_value = PropertyDetailMilvusQueryService._normalize_address_alias(field_name, searchable_value)

        if field_name == "district_name":
            alias_group = DISTRICT_ALIAS_GROUPS_BY_KEY.get(_normalize_alias_lookup_key(searchable_value))
            if alias_group is not None:
                group_clause = PropertyDetailMilvusQueryService._build_text_match_group_clause(field_name, alias_group)
                return [group_clause] if group_clause is not None else []

        text_match_clauses = PropertyDetailMilvusQueryService._build_text_match_clauses(field_name, searchable_value)
        if not text_match_clauses:
            return []
        return [" and ".join(text_match_clauses)]

    @staticmethod
    def build_filter_expr(filters: PropertyDetailFilters) -> str | None:
        clauses: list[str] = []

        if filters.price_gte is not None:
            clauses.append(f"price >= {PropertyDetailMilvusQueryService._int_literal(filters.price_gte)}")
        if filters.price_lte is not None:
            clauses.append(f"price <= {PropertyDetailMilvusQueryService._int_literal(filters.price_lte)}")
        if filters.listing_type is not None:
            clauses.append(f'listing_type == "{filters.listing_type.value}"')
        if filters.size_gte is not None:
            clauses.append(f"size >= {filters.size_gte}")
        if filters.size_lte is not None:
            clauses.append(f"size <= {filters.size_lte}")
        if filters.rooms_gte is not None:
            clauses.append(f"bedrooms >= {filters.rooms_gte}")
        if filters.rooms_lte is not None:
            clauses.append(f"bedrooms <= {filters.rooms_lte}")
        if filters.floors_gte is not None:
            clauses.append(f"floors >= {filters.floors_gte}")
        if filters.floors_lte is not None:
            clauses.append(f"floors <= {filters.floors_lte}")
        if filters.toilets_gte is not None:
            clauses.append(f"bathrooms >= {filters.toilets_gte}")
        if filters.toilets_lte is not None:
            clauses.append(f"bathrooms <= {filters.toilets_lte}")
        if filters.property_type is not None:
            clauses.append(f'property_category == "{filters.property_type.value}"')
        if filters.apartment_type is not None:
            clauses.append(f'apartment_type == "{filters.apartment_type.value}"')
        if filters.house_type is not None:
            clauses.append(f'house_type == "{filters.house_type.value}"')
        if filters.land_type is not None:
            clauses.append(f'land_type == "{filters.land_type.value}"')
        if filters.commercial_type is not None:
            clauses.append(f'commercial_type == "{filters.commercial_type.value}"')
        if filters.property_direction is not None:
            clauses.append(f'property_direction == "{filters.property_direction.value}"')
        if filters.balcony_direction is not None:
            clauses.append(f'balcony_direction == "{filters.balcony_direction.value}"')
        furnishing_clause = PropertyDetailMilvusQueryService._build_furnishing_status_clause(filters)
        if furnishing_clause is not None:
            clauses.append(furnishing_clause)
        if filters.legal_information is not None:
            clauses.append(f'legal_information == "{filters.legal_information.value}"')
        clauses.extend(PropertyDetailMilvusQueryService._build_address_clauses("province_name", filters.province_name))
        clauses.extend(PropertyDetailMilvusQueryService._build_address_clauses("district_name", filters.district_name))
        clauses.extend(PropertyDetailMilvusQueryService._build_address_clauses("ward_name", filters.ward_name))

        if not clauses:
            return None
        return " and ".join(clauses)

    @staticmethod
    def transform_search_result(result: dict[str, Any]) -> PropertyDetailSemanticCandidate:
        entity = result.get("entity", {})
        raw_id = result.get("id")
        listing_id = str(raw_id).strip() if raw_id is not None else ""
        if not listing_id:
            listing_id = str(entity.get("listing_id", "")).strip()
        if not listing_id:
            listing_id = str(entity.get("id", "")).strip()
        if not listing_id:
            listing_id = "missing_listing_id"
        nearby_amenities = []
        for category in POI_CATEGORY_NAMES:
            count = entity.get(f"{category}_poi_count")
            poi_list = entity.get(f"{category}_poi")
            nearby_amenities.append(
                {
                    "category": category,
                    "label": category.replace("_", " ").title(),
                    "count": int(count) if count not in (None, "") else None,
                    "pois": poi_list if isinstance(poi_list, list) else [],
                }
            )
        return PropertyDetailSemanticCandidate(
            id=listing_id,
            subject=str(entity.get("title") or ""),
            category_name=entity.get("property_category") or None,
            project_name=entity.get("project_name") or None,
            region_name=entity.get("province_name") or None,
            area_name=entity.get("district_name") or None,
            ward_name=entity.get("ward_name") or None,
            street_number=entity.get("street_number") or None,
            street_name=entity.get("street_name") or None,
            address=entity.get("full_address") or None,
            price=float(entity["price"]) if entity.get("price") not in (None, "") else None,
            listing_type=entity.get("listing_type") or None,
            size=float(entity["size"]) if entity.get("size") not in (None, "") else None,
            floors=int(entity["floors"]) if entity.get("floors") not in (None, "") else None,
            rooms=int(entity["bedrooms"]) if entity.get("bedrooms") not in (None, "") else None,
            toilets=int(entity["bathrooms"]) if entity.get("bathrooms") not in (None, "") else None,
            body=entity.get("content") or None,
            property_legal_document=entity.get("legal_information") or None,
            images=entity.get("attachments") if isinstance(entity.get("attachments"), list) else [],
            direction=entity.get("property_direction") or None,
            house_type=entity.get("house_type") or None,
            apartment_type=entity.get("apartment_type") or None,
            furnishing_sell=entity.get("furnishing_status") or None,
            balconydirection=entity.get("balcony_direction") or None,
            nearby_amenities=nearby_amenities,
            semantic_score=float(result.get("distance", result.get("score", 0.0))),
        )

    def search_candidates(
        self,
        query_vector: list[float],
        filters: PropertyDetailFilters,
    ) -> tuple[str | None, list[PropertyDetailSemanticCandidate]]:
        filter_expr = self.build_filter_expr(filters)
        search_results = self.milvus.search_vectors(
            collection_name=self.collection_name,
            query_vectors=[query_vector],
            limit=self.candidate_limit,
            output_fields=self.output_fields,
            filter_expr=filter_expr or "",
            search_params=self.search_params,
            anns_field="embedding",
        )
        candidates = [self.transform_search_result(result) for result in search_results[0]] if search_results else []
        candidates = [
            candidate for candidate in candidates if candidate.semantic_score >= self.semantic_score_threshold
        ]
        return filter_expr, candidates

    def get_candidate_by_listing_id(
        self,
        listing_id: str,
        *,
        semantic_score: float | None = None,
    ) -> PropertyDetailSemanticCandidate | None:
        normalized_listing_id = str(listing_id).strip()
        if not normalized_listing_id:
            return None

        records = self.milvus.get_by_primary_key(
            collection_name=self.collection_name,
            ids=[normalized_listing_id],
            output_fields=self.output_fields,
        )
        if not records:
            return None

        record = records[0]
        if isinstance(record.get("entity"), dict):
            result = dict(record)
        else:
            result = {
                "id": record.get("id", normalized_listing_id),
                "entity": record,
            }
        result["distance"] = semantic_score if semantic_score is not None else result.get("distance", 1.0)
        return self.transform_search_result(result)


class PropertyDetailSemanticResolverService:
    """Service that resolves a property-detail query plan into semantic candidates from Milvus."""

    def __init__(
        self,
        embedder: Embedder | None = None,
        query_service: PropertyDetailMilvusQueryService | None = None,
    ):
        self.embedder = embedder or Embedder()
        self.query_service = query_service or PropertyDetailMilvusQueryService()

    def build_empty_resolution(self, plan: PropertyDetailQueryPlan) -> PropertyDetailSemanticResolution:
        return PropertyDetailSemanticResolution(
            semantic_query=plan.semantic_query,
            filters=plan.filters.model_dump(mode="json"),
            milvus_filter_expr=self.query_service.build_filter_expr(plan.filters),
            clarification_question=plan.clarification_question,
            candidates=[],
        )

    def resolve(self, plan: PropertyDetailQueryPlan) -> PropertyDetailSemanticResolution:
        if plan.clarification_question:
            return self.build_empty_resolution(plan)

        semantic_query = plan.semantic_query.strip()
        if not semantic_query:
            return self.build_empty_resolution(plan)

        filter_expr = self.query_service.build_filter_expr(plan.filters)
        milvus_query_plan = {
            "embedding_text": semantic_query,
            "collection": self.query_service.collection_name,
            "anns_field": "embedding",
            "filter_expr": filter_expr or "",
            "search_params": self.query_service.search_params,
            "candidate_limit": self.query_service.candidate_limit,
            "semantic_score_threshold": self.query_service.semantic_score_threshold,
            "output_fields": self.query_service.output_fields,
        }
        logger.info(
            "Milvus query plan | domain=property_detail | payload=%s",
            format_json_payload(milvus_query_plan),
        )

        query_vector = self.embedder.embed(semantic_query)
        filter_expr, candidates = self.query_service.search_candidates(
            query_vector=query_vector,
            filters=plan.filters,
        )
        logger.info(
            "Milvus query result | domain=property_detail | collection=%s | candidate_count=%s | "
            "semantic_score_threshold=%s",
            self.query_service.collection_name,
            len(candidates),
            self.query_service.semantic_score_threshold,
        )

        return PropertyDetailSemanticResolution(
            semantic_query=semantic_query,
            filters=plan.filters.model_dump(mode="json"),
            milvus_filter_expr=filter_expr,
            clarification_question=plan.clarification_question,
            candidates=candidates,
        )
