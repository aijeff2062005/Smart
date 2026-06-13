from typing import Any

from pydantic import BaseModel, Field, field_validator

from src.agents.structured_outputs.property_detail_agent import PropertyDetailFilters
from src.constants import UserDemandType


class SellingSupporterInfo(PropertyDetailFilters):
    """Property attributes collected from an owner/seller who wants to sell."""

    listing_type: UserDemandType | None = Field(
        default=None,
        description="Seller-side listing transaction type. Set only when seller sale intent is explicit or safely grounded.",
    )


class SellingSupporterOutput(BaseModel):
    info: SellingSupporterInfo = Field(
        description="Normalized property attributes collected from the seller conversation.",
    )
    clarification_question: str | None = Field(
        default=None,
        description="A short Vietnamese follow-up question for the seller when important information is missing.",
        examples=["Anh/chị cho mình biết căn này ở khu vực nào và diện tích khoảng bao nhiêu m2?"],
    )

    @field_validator("info", mode="before")
    @classmethod
    def _normalize_info_object(cls, value: Any) -> Any:
        if value is None:
            return {}
        return value

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "info": {
                        "price_gte": 5000000000,
                        "price_lte": 5000000000,
                        "listing_type": "Mua bán",
                        "size_gte": 70,
                        "size_lte": 70,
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
                        "furnishing_status": None,
                        "legal_information": "Sổ hồng riêng",
                        "province_name": None,
                        "district_name": "Thủ Đức",
                        "ward_name": "Phường An Khánh",
                    },
                    "clarification_question": None,
                },
                {
                    "info": {
                        "price_gte": None,
                        "price_lte": None,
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
                        "property_direction": None,
                        "balcony_direction": None,
                        "furnishing_status": None,
                        "legal_information": None,
                        "province_name": None,
                        "district_name": None,
                        "ward_name": None,
                    },
                    "clarification_question": "Căn nhà mình ở khu vực nào, diện tích khoảng bao nhiêu m2 và anh/chị muốn bán giá tầm bao nhiêu?",
                },
            ]
        }
    }


__all__ = [
    "SellingSupporterInfo",
    "SellingSupporterOutput",
]
