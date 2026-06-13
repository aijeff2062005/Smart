from collections.abc import Mapping
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, SerializerFunctionWrapHandler, field_validator, model_serializer


def _clean_string(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if stripped in {"", "[]", "{}", "null", "None", "N/A"}:
        return None
    return stripped


def _clean_string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in (_clean_string(entry) for entry in value) if item]


def _prune_empty(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned = {key: _prune_empty(item) for key, item in value.items() if item not in (None, "", [], {})}
        return {key: item for key, item in cleaned.items() if item not in (None, "", [], {})}
    if isinstance(value, list):
        cleaned = [_prune_empty(item) for item in value]
        return [item for item in cleaned if item not in (None, "", [], {})]
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


class PropertyDetailCleanModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    def model_dump_clean(self, *, exclude: set[str] | None = None) -> dict[str, Any]:
        data = self.model_dump(exclude=exclude or set())
        cleaned = _prune_empty(data)
        return cleaned if isinstance(cleaned, dict) else {}

    @model_serializer(mode="wrap")
    def _serialize_clean(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        serialized = handler(self)
        cleaned = _prune_empty(serialized)
        return cleaned if isinstance(cleaned, dict) else {}


class PropertyNearbyAmenityPoi(PropertyDetailCleanModel):
    name: str | None = Field(
        default=None,
        description="Display name of the nearby amenity.",
    )
    distance_m: float | None = Field(
        default=None,
        description="Distance from the property to this amenity in meters.",
    )
    subcategory: str | None = Field(
        default=None,
        description="Amenity subtype such as restaurant, bank, pagoda, or park.",
    )

    @field_validator("name", "subcategory", mode="before")
    @classmethod
    def _normalize_poi_text_fields(cls, value: Any) -> Any:
        return _clean_string(value)


class PropertyNearbyAmenityGroup(PropertyDetailCleanModel):
    category: str = Field(
        description="Canonical amenity category key.",
        examples=["food"],
    )
    label: str | None = Field(
        default=None,
        description="Human-readable amenity category label.",
        examples=["Ăn uống"],
    )
    count: int | None = Field(
        default=None,
        description="Number of nearby amenities detected in this category.",
    )
    pois: list[PropertyNearbyAmenityPoi] = Field(
        default_factory=list,
        description="Closest nearby amenity points for this category.",
    )

    @field_validator("category", "label", mode="before")
    @classmethod
    def _normalize_group_text_fields(cls, value: Any) -> Any:
        return _clean_string(value)


class PropertyDetailSemanticCandidate(PropertyDetailCleanModel):
    RESPONSE_EXCLUDE_FIELDS: ClassVar[set[str]] = {"id", "semantic_score"}

    id: str = Field(
        description="Candidate listing id returned from semantic retrieval.",
        examples=["4e31f763-6a49-4bd2-af20-9f0a21d74597"],
    )
    subject: str = Field(
        description="Candidate title used for quick disambiguation.",
        examples=["bán căn hộ shophouse tại khu đô thị Cao cấp Phú Mỹ Hưng, TP.HCM"],
    )
    category_name: str | None = Field(
        default=None,
        description="Category label if available, such as house or apartment.",
        examples=["Nhà ở"],
    )
    project_name: str | None = Field(
        default=None,
        description="Candidate project name if available.",
        examples=["The Symphony Giai đoạn 2 Midtown"],
    )
    region_name: str | None = Field(
        default=None,
        description="Province or city label for the candidate.",
        examples=["Tp Hồ Chí Minh"],
    )
    area_name: str | None = Field(
        default=None,
        description="District or area label for the candidate.",
        examples=["Quận 7"],
    )
    ward_name: str | None = Field(
        default=None,
        description="Ward label for the candidate.",
        examples=["Phường Tân Phú"],
    )
    street_number: str | None = Field(
        default=None,
        description="Street number or house number for the candidate if available.",
        examples=["1250"],
    )
    street_name: str | None = Field(
        default=None,
        description="Street name for the candidate if available.",
        examples=["Đường Huỳnh Tấn Phát"],
    )
    address: str | None = Field(
        default=None,
        description="Candidate address string for resolution support.",
        examples=["E2.02, Đường Số 16, Phường Tân Phú, Quận 7, Tp Hồ Chí Minh"],
    )
    price: float | None = Field(
        default=None,
        description="Candidate price in VND if available.",
        examples=[8000000000],
    )
    listing_type: str | None = Field(
        default=None,
        description="Listing transaction type, such as sale or rental.",
        examples=["Mua bán"],
    )
    size: float | None = Field(
        default=None,
        description="Candidate size in square meters if available.",
        examples=[63],
    )
    floors: int | None = Field(
        default=None,
        description="Number of floors if available.",
        examples=[1],
    )
    rooms: int | None = Field(
        default=None,
        description="Candidate bedroom count if available.",
        examples=[1],
    )
    toilets: int | None = Field(
        default=None,
        description="Candidate toilet count if available.",
        examples=[2],
    )
    body: str | None = Field(
        default=None,
        description="Free-text listing description from semantic source.",
    )
    property_legal_document: str | None = Field(
        default=None,
        description="Legal document information if available.",
    )
    images: list[str] = Field(
        default_factory=list,
        description="Image URLs from semantic source if available.",
    )
    direction: str | None = Field(
        default=None,
        description="Property direction if available.",
    )
    house_type: str | None = Field(
        default=None,
        description="House type if available.",
    )
    apartment_type: str | None = Field(
        default=None,
        description="Apartment type if available.",
    )
    furnishing_sell: str | None = Field(
        default=None,
        description="Furnishing information if available.",
    )
    balconydirection: str | None = Field(
        default=None,
        description="Balcony direction if available.",
    )
    nearby_amenities: list[PropertyNearbyAmenityGroup] = Field(
        default_factory=list,
        description="Grouped nearby amenities with counts and selected POIs when available.",
    )
    semantic_score: float = Field(
        description="Similarity score returned from Milvus search.",
        examples=[0.91],
    )

    @field_validator(
        "subject",
        "category_name",
        "project_name",
        "region_name",
        "area_name",
        "ward_name",
        "street_number",
        "street_name",
        "address",
        "listing_type",
        "body",
        "property_legal_document",
        "direction",
        "house_type",
        "apartment_type",
        "furnishing_sell",
        "balconydirection",
        mode="before",
    )
    @classmethod
    def _normalize_text_fields(cls, value: Any) -> Any:
        return _clean_string(value)

    @field_validator("id", mode="before")
    @classmethod
    def _normalize_id(cls, value: Any) -> Any:
        if value is None:
            return value
        return str(value).strip()

    @field_validator("images", mode="before")
    @classmethod
    def _normalize_images(cls, value: Any) -> list[str]:
        return _clean_string_list(value)

    def to_response_payload(self) -> dict[str, Any]:
        return self.model_dump_clean(exclude=self.RESPONSE_EXCLUDE_FIELDS)


class PropertyDetailSemanticResolution(PropertyDetailCleanModel):
    semantic_query: str = Field(
        description="Final semantic query used for candidate retrieval.",
        examples=["căn hộ Midtown Phú Mỹ Hưng 8 tỷ"],
    )
    filters: dict[str, str | float | int | None] = Field(
        description="Filter payload inferred from the user request, including numeric and categorical constraints.",
    )
    milvus_filter_expr: str | None = Field(
        default=None,
        description="Boolean filter expression derived from filters for Milvus search.",
        examples=["price >= 7600000000 and price <= 8400000000"],
    )
    clarification_question: str | None = Field(
        default=None,
        description="A follow-up question when the target property is still too ambiguous.",
    )
    candidates: list[PropertyDetailSemanticCandidate] = Field(
        default_factory=list,
        description="Top semantic candidates returned from Milvus. Empty when clarification is required.",
    )

    @field_validator("semantic_query", "milvus_filter_expr", "clarification_question", mode="before")
    @classmethod
    def _normalize_resolution_text_fields(cls, value: Any) -> Any:
        return _clean_string(value)

    def to_response_payload(self) -> dict[str, Any]:
        return _prune_empty(
            {
                "clarification_question": self.clarification_question,
                "key_facts": [candidate.to_response_payload() for candidate in self.candidates],
            }
        )


class PropertyDetailProcessResult(PropertyDetailCleanModel):
    semantic_resolution: PropertyDetailSemanticResolution = Field(
        description="Semantic resolution result from Milvus, used as key facts for the property-detail flow.",
    )

    def to_internal_context(self) -> dict[str, Any]:
        return self.model_dump_clean()

    def to_response_context(self) -> dict[str, Any]:
        return _prune_empty(
            {
                "semantic_resolution": self.semantic_resolution.to_response_payload(),
            }
        )


def build_property_process_result_response_context(payload: Any) -> Any:
    if payload is None:
        return None
    if isinstance(payload, PropertyDetailProcessResult):
        return payload.to_response_context()
    if isinstance(payload, Mapping):
        try:
            return PropertyDetailProcessResult.model_validate(payload).to_response_context()
        except Exception:
            return payload
    return payload
