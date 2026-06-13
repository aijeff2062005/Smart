from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from src.constants import (
    ApartmentType,
    CommercialType,
    FurnishingStatus,
    HouseType,
    LandType,
    LegalInformation,
    ListingType,
    PropertyDirection,
    PropertyType,
)
from src.schemas.property_detail import PropertyDetailSemanticCandidate, PropertyDetailSemanticResolution


class PropertyDetailFilters(BaseModel):
    price_gte: int | None = Field(
        default=None,
        description="Lower-bound price filter inferred from the user request, in VND.",
        examples=[7600000000],
    )
    price_lte: int | None = Field(
        default=None,
        description="Upper-bound price filter inferred from the user request, in VND.",
        examples=[8400000000],
    )
    listing_type: ListingType | None = Field(
        default=None,
        description="Listing transaction type filter, used to separate sale listings from rental listings.",
        examples=[ListingType.SALE.value],
    )
    size_gte: float | None = Field(
        default=None,
        description="Lower-bound area filter inferred from the user request, in square meters.",
        examples=[60],
    )
    size_lte: float | None = Field(
        default=None,
        description="Upper-bound area filter inferred from the user request, in square meters.",
        examples=[75],
    )
    rooms_gte: int | None = Field(
        default=None,
        description="Lower-bound bedroom-count filter inferred from the user request.",
        examples=[2],
    )
    rooms_lte: int | None = Field(
        default=None,
        description="Upper-bound bedroom-count filter inferred from the user request.",
        examples=[2],
    )
    floors_gte: int | None = Field(
        default=None,
        description="Lower-bound floor-count filter inferred from the user request.",
        examples=[1],
    )
    floors_lte: int | None = Field(
        default=None,
        description="Upper-bound floor-count filter inferred from the user request.",
        examples=[1],
    )
    toilets_gte: int | None = Field(
        default=None,
        description="Lower-bound toilet-count filter inferred from the user request.",
        examples=[2],
    )
    toilets_lte: int | None = Field(
        default=None,
        description="Upper-bound toilet-count filter inferred from the user request.",
        examples=[2],
    )
    property_type: PropertyType | None = Field(
        default=None,
        description="Canonical property type filter.",
        examples=[PropertyType.APARTMENT_CONDO.value],
    )
    apartment_type: ApartmentType | None = Field(
        default=None,
        description="Apartment subtype filter.",
        examples=[ApartmentType.DUPLEX.value],
    )
    house_type: HouseType | None = Field(
        default=None,
        description="House subtype filter.",
        examples=[HouseType.VILLA.value],
    )
    land_type: LandType | None = Field(
        default=None,
        description="Land subtype filter.",
        examples=[LandType.RESIDENTIAL_LAND.value],
    )
    commercial_type: CommercialType | None = Field(
        default=None,
        description="Commercial subtype filter.",
        examples=[CommercialType.SHOPHOUSE.value],
    )
    property_direction: PropertyDirection | None = Field(
        default=None,
        description="Main property direction filter.",
        examples=[PropertyDirection.SOUTHEAST.value],
    )
    balcony_direction: PropertyDirection | None = Field(
        default=None,
        description="Balcony direction filter.",
        examples=[PropertyDirection.EAST.value],
    )
    furnishing_status: FurnishingStatus | None = Field(
        default=None,
        description="Furnishing level filter.",
        examples=[FurnishingStatus.FULLY_FURNISHED.value],
    )
    legal_information: LegalInformation | None = Field(
        default=None,
        description="Legal-document status filter.",
        examples=[LegalInformation.SEPARATE_PINK_BOOK.value],
    )
    province_name: str | None = Field(
        default=None,
        description="Canonical province/city name filter, such as 'Tp Hồ Chí Minh'.",
        examples=["Tp Hồ Chí Minh"],
    )
    district_name: str | None = Field(
        default=None,
        description="Canonical district/city-level area name filter, such as 'Quận 7' or 'Thủ Đức'.",
        examples=["Quận 7"],
    )
    ward_name: str | None = Field(
        default=None,
        description="Canonical ward/commune name filter, such as 'Phường Tân Phú'.",
        examples=["Phường Tân Phú"],
    )

    @field_validator("price_gte", "price_lte", mode="before")
    @classmethod
    def _normalize_int64_price_filters(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return None
            try:
                value = float(stripped)
            except ValueError:
                return value
        if isinstance(value, int | float) and value <= 0:
            return None
        if isinstance(value, int | float):
            return round(float(value))
        return value

    @field_validator(
        "size_gte",
        "size_lte",
        "rooms_gte",
        "rooms_lte",
        "floors_gte",
        "floors_lte",
        "toilets_gte",
        "toilets_lte",
        mode="before",
    )
    @classmethod
    def _normalize_empty_numeric_filters(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return None
            try:
                value = float(stripped)
            except ValueError:
                return value
        if isinstance(value, int | float) and value <= 0:
            return None
        return value

    @model_validator(mode="after")
    def _normalize_range_bounds(self) -> "PropertyDetailFilters":
        range_pairs = (
            ("price_gte", "price_lte"),
            ("size_gte", "size_lte"),
            ("rooms_gte", "rooms_lte"),
            ("floors_gte", "floors_lte"),
            ("toilets_gte", "toilets_lte"),
        )
        for lower_key, upper_key in range_pairs:
            lower = getattr(self, lower_key)
            upper = getattr(self, upper_key)
            if lower is not None and upper is not None and lower > upper:
                setattr(self, lower_key, upper)
                setattr(self, upper_key, lower)
        return self

    @field_validator(
        "property_type",
        "apartment_type",
        "house_type",
        "land_type",
        "commercial_type",
        "property_direction",
        "balcony_direction",
        "furnishing_status",
        "legal_information",
        "listing_type",
        mode="before",
    )
    @classmethod
    def _normalize_empty_string_filters(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("province_name", "district_name", "ward_name", mode="before")
    @classmethod
    def _normalize_address_filters(cls, value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = " ".join(value.split())
            return stripped or None
        return value


class PropertyDetailQueryPlan(BaseModel):
    reference_listing_id: str | None = Field(
        default=None,
        description="Internal listing reference id resolved from prior shortlist/context when available.",
        examples=["4e31f763-6a49-4bd2-af20-9f0a21d74597"],
    )
    semantic_query: str = Field(
        description="A concise Vietnamese semantic query optimized for property candidate retrieval.",
        examples=["căn hộ Midtown Phú Mỹ Hưng", "nhà"],
    )
    filters: PropertyDetailFilters = Field(
        description="Numeric, categorical, and canonical address constraints that translate into Milvus filters.",
    )
    clarification_question: str | None = Field(
        default=None,
        description="A short Vietnamese follow-up question when the current context is still too ambiguous.",
        examples=["Bạn đang nói căn nào? Mình cần thêm dự án, khu vực, hoặc mức giá để xác định đúng căn."],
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
                    "semantic_query": "căn hộ Midtown Phú Mỹ Hưng",
                    "filters": {
                        "price_gte": 7600000000,
                        "price_lte": 8400000000,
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
                        "district_name": None,
                        "ward_name": None,
                    },
                    "clarification_question": None,
                },
                {
                    "reference_listing_id": "4e31f763-6a49-4bd2-af20-9f0a21d74597",
                    "semantic_query": "nhà",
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
                        "house_type": "Nhà mặt phố, mặt tiền",
                        "land_type": None,
                        "commercial_type": None,
                        "property_direction": "Hướng Đông Nam",
                        "balcony_direction": None,
                        "furnishing_status": None,
                        "legal_information": None,
                        "province_name": "Tp Hồ Chí Minh",
                        "district_name": "Quận 7",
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
                    "clarification_question": "Bạn đang nói căn nào? Mình cần thêm dự án, khu vực, hoặc mức giá để xác định đúng căn.",
                },
            ]
        }
    }


__all__ = [
    "PropertyDetailFilters",
    "PropertyDetailQueryPlan",
    "PropertyDetailSemanticCandidate",
    "PropertyDetailSemanticResolution",
]
