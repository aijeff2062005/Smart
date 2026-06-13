from typing import Any

from pydantic import BaseModel, Field, field_validator

from src.agents.structured_outputs.property_detail_agent import PropertyDetailFilters


class BuyerMatchingFilters(PropertyDetailFilters):
    """Numeric, categorical, and canonical address filters for buyer-matching retrieval."""


class BuyerMatchingQueryPlan(BaseModel):
    reference_listing_id: str | None = Field(
        default=None,
        description="Internal listing reference id resolved from prior shortlist/context when available.",
        examples=["4e31f763-6a49-4bd2-af20-9f0a21d74597"],
    )
    semantic_query: str = Field(
        description="A concise Vietnamese semantic query optimized for buyer-matching property retrieval.",
        examples=[
            "căn hộ yên tĩnh gần trường học",
            "căn hộ đường Nguyễn Văn Hưởng",
            "mua nhà để ở",
        ],
    )
    filters: BuyerMatchingFilters = Field(
        description="Numeric, categorical, and canonical address constraints that translate into Milvus filters.",
    )
    clarification_question: str | None = Field(
        default=None,
        description=(
            "A short Vietnamese follow-up question when the current matching request is still too broad or ambiguous."
        ),
        examples=["Anh/chị muốn ưu tiên khu vực nào hoặc loại hình nhà nào để mình gợi ý sát hơn?"],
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
                    "semantic_query": "căn hộ cho gia đình gần trường học",
                    "filters": {
                        "price_gte": None,
                        "price_lte": 3000000000,
                        "listing_type": "Mua bán",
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
                        "district_name": None,
                        "ward_name": None,
                    },
                    "clarification_question": None,
                },
                {
                    "reference_listing_id": "4e31f763-6a49-4bd2-af20-9f0a21d74597",
                    "semantic_query": "mua nhà để ở",
                    "filters": {
                        "price_gte": None,
                        "price_lte": 10000000000,
                        "listing_type": "Mua bán",
                        "size_gte": None,
                        "size_lte": None,
                        "rooms_gte": None,
                        "rooms_lte": None,
                        "floors_gte": None,
                        "floors_lte": None,
                        "toilets_gte": None,
                        "toilets_lte": None,
                        "property_type": "Nhà ở",
                        "apartment_type": None,
                        "house_type": "Nhà phố liền kề",
                        "land_type": None,
                        "commercial_type": None,
                        "property_direction": None,
                        "balcony_direction": None,
                        "furnishing_status": None,
                        "legal_information": "Đã có sổ",
                        "province_name": "Tp Hồ Chí Minh",
                        "district_name": "Quận 7",
                        "ward_name": None,
                    },
                    "clarification_question": None,
                },
                {
                    "reference_listing_id": None,
                    "semantic_query": "căn hộ đường Nguyễn Văn Hưởng",
                    "filters": {
                        "price_gte": 3000000000,
                        "price_lte": 5000000000,
                        "listing_type": "Mua bán",
                        "size_gte": None,
                        "size_lte": None,
                        "rooms_gte": None,
                        "rooms_lte": None,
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
                        "furnishing_status": None,
                        "legal_information": None,
                        "province_name": None,
                        "district_name": "Thủ Đức",
                        "ward_name": "Phường An Khánh",
                    },
                    "clarification_question": None,
                },
                {
                    "reference_listing_id": None,
                    "semantic_query": "",
                    "filters": {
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
                    },
                    "clarification_question": (
                        "Anh/chị muốn ưu tiên khu vực nào hoặc loại hình nhà nào để mình gợi ý sát hơn?"
                    ),
                },
            ]
        }
    }


__all__ = [
    "BuyerMatchingFilters",
    "BuyerMatchingQueryPlan",
]
