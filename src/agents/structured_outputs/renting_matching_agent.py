from typing import Any

from pydantic import BaseModel, Field, field_validator

from src.agents.structured_outputs.property_detail_agent import PropertyDetailFilters


class RentingMatchingFilters(PropertyDetailFilters):
    """Numeric, categorical, and canonical address filters for tenant-side rental matching retrieval."""


class RentingMatchingQueryPlan(BaseModel):
    reference_listing_id: str | None = Field(
        default=None,
        description="Internal listing reference id resolved from prior rental shortlist/context when available.",
        examples=["4e31f763-6a49-4bd2-af20-9f0a21d74597"],
    )
    semantic_query: str = Field(
        description="A concise Vietnamese semantic query optimized for tenant-side rental property retrieval.",
        examples=[
            "căn hộ full nội thất gần trường học",
            "thuê căn hộ đường Nguyễn Văn Hưởng",
            "nhà thuê cho gia đình",
        ],
    )
    filters: RentingMatchingFilters = Field(
        description="Numeric, categorical, and canonical address constraints that translate into Milvus filters.",
    )
    clarification_question: str | None = Field(
        default=None,
        description="A short Vietnamese follow-up question when the current rental matching request is too broad.",
        examples=["Anh/chị muốn thuê khu vực nào và ngân sách mỗi tháng khoảng bao nhiêu để em lọc sát hơn?"],
    )

    @field_validator("filters", mode="before")
    @classmethod
    def _normalize_filters_object(cls, value: Any) -> Any:
        if value is None:
            return {}
        return value

    @field_validator("reference_listing_id", mode="before")
    @classmethod
    def _normalize_reference_listing_id(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return str(value).strip() or None

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "reference_listing_id": None,
                    "semantic_query": "căn hộ full nội thất cho gia đình",
                    "filters": {
                        "price_gte": None,
                        "price_lte": 25000000,
                        "listing_type": "Cho thuê",
                        "size_gte": None,
                        "size_lte": None,
                        "rooms_gte": 2,
                        "rooms_lte": 2,
                        "floors_gte": None,
                        "floors_lte": None,
                        "toilets_gte": None,
                        "toilets_lte": None,
                        "property_type": "Căn hộ/Chung cư",
                        "apartment_type": None,
                        "house_type": None,
                        "land_type": None,
                        "commercial_type": None,
                        "property_direction": None,
                        "balcony_direction": None,
                        "furnishing_status": "Nội thất đầy đủ",
                        "legal_information": None,
                        "province_name": None,
                        "district_name": "Thủ Đức",
                        "ward_name": None,
                    },
                    "clarification_question": None,
                },
                {
                    "reference_listing_id": None,
                    "semantic_query": "",
                    "filters": {
                        "price_gte": None,
                        "price_lte": None,
                        "listing_type": "Cho thuê",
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
                    },
                    "clarification_question": "Anh/chị muốn thuê khu vực nào và ngân sách mỗi tháng khoảng bao nhiêu?",
                },
            ]
        }
    }


__all__ = [
    "RentingMatchingFilters",
    "RentingMatchingQueryPlan",
]
