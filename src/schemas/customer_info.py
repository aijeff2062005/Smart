import re
import unicodedata
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator


class PurposeCode(StrEnum):
    RENT_OUT = "RENT_OUT"
    SELL = "SELL"
    RENT = "RENT"
    BUY = "BUY"


class LandlordPropertyCount(StrEnum):
    ONE = "ONE"
    TWO_TO_FIVE = "TWO_TO_FIVE"
    SIX_TO_TWENTY = "SIX_TO_TWENTY"
    MORE_THAN_TWENTY = "MORE_THAN_TWENTY"


class LandlordManagementMode(StrEnum):
    SELF_MANAGED = "SELF_MANAGED"
    BROKER_ASSISTED = "BROKER_ASSISTED"
    PROFESSIONAL_OPERATOR = "PROFESSIONAL_OPERATOR"
    IN_HOUSE_TEAM = "IN_HOUSE_TEAM"


class LandlordRentalGoal(StrEnum):
    SUPPLEMENTAL_INCOME = "SUPPLEMENTAL_INCOME"
    PORTFOLIO_CASHFLOW = "PORTFOLIO_CASHFLOW"
    HOLD_FOR_APPRECIATION = "HOLD_FOR_APPRECIATION"
    INSTITUTIONAL_STRATEGY = "INSTITUTIONAL_STRATEGY"


class OwnerDisposalIntent(StrEnum):
    MOVE_HOME = "MOVE_HOME"
    EXIT_MARKET = "EXIT_MARKET"
    CASH_RELEASE = "CASH_RELEASE"
    KEEP_UNDECIDED = "KEEP_UNDECIDED"


class OwnerPostSalePlan(StrEnum):
    BUY_NEXT_HOME = "BUY_NEXT_HOME"
    RENT_TEMPORARILY = "RENT_TEMPORARILY"
    USE_CAPITAL_OTHER = "USE_CAPITAL_OTHER"
    NO_CLEAR_PLAN = "NO_CLEAR_PLAN"


class OwnerDisposalTimeline(StrEnum):
    ONE_TO_THREE_MONTHS = "ONE_TO_THREE_MONTHS"
    THREE_TO_SIX_MONTHS = "THREE_TO_SIX_MONTHS"
    SIX_TO_TWELVE_MONTHS = "SIX_TO_TWELVE_MONTHS"
    NO_URGENCY = "NO_URGENCY"


class TenantRentalPurpose(StrEnum):
    WORK_SINGLE_OR_SHARED = "WORK_SINGLE_OR_SHARED"
    STUDY = "STUDY"
    FAMILY_WITH_CHILDREN = "FAMILY_WITH_CHILDREN"


class TenantLeaseDuration(StrEnum):
    UNDER_6M = "UNDER_6M"
    SIX_TO_TWELVE_MONTHS = "SIX_TO_TWELVE_MONTHS"
    ONE_TO_TWO_YEARS = "ONE_TO_TWO_YEARS"
    OVER_TWO_YEARS = "OVER_TWO_YEARS"


class TenantRelocationOrigin(StrEnum):
    SAME_CITY = "SAME_CITY"
    DOMESTIC_OTHER_CITY = "DOMESTIC_OTHER_CITY"
    INTERNATIONAL_OR_FOREIGNER = "INTERNATIONAL_OR_FOREIGNER"


class BuyerPurchasePurpose(StrEnum):
    LIVE_LONG_TERM = "LIVE_LONG_TERM"
    RENTAL_CASHFLOW = "RENTAL_CASHFLOW"
    RENOVATE_RESELL = "RENOVATE_RESELL"


class BuyerPostPurchaseExpectation(StrEnum):
    STABLE_RENTAL_INCOME = "STABLE_RENTAL_INCOME"
    QUICK_RENOVATION_PROFIT = "QUICK_RENOVATION_PROFIT"
    LONG_TERM_APPRECIATION = "LONG_TERM_APPRECIATION"


class BuyerRenovationReadiness(StrEnum):
    READY_IF_GOOD_DEAL = "READY_IF_GOOD_DEAL"
    NOT_READY = "NOT_READY"
    UNSURE = "UNSURE"


SEGMENT_ANSWER_FIELD_NAMES = (
    "landlord_property_count",
    "landlord_management_mode",
    "landlord_rental_goal",
    "owner_disposal_intent",
    "owner_post_sale_plan",
    "owner_disposal_timeline",
    "tenant_rental_purpose",
    "tenant_lease_duration",
    "tenant_relocation_origin",
    "buyer_purchase_purpose",
    "buyer_post_purchase_expectation",
    "buyer_renovation_readiness",
)

SEGMENT_ANSWER_VALUES: dict[str, tuple[str, ...]] = {
    "landlord_property_count": ("ONE", "TWO_TO_FIVE", "SIX_TO_TWENTY", "MORE_THAN_TWENTY"),
    "landlord_management_mode": (
        "SELF_MANAGED",
        "BROKER_ASSISTED",
        "PROFESSIONAL_OPERATOR",
        "IN_HOUSE_TEAM",
    ),
    "landlord_rental_goal": (
        "SUPPLEMENTAL_INCOME",
        "PORTFOLIO_CASHFLOW",
        "HOLD_FOR_APPRECIATION",
        "INSTITUTIONAL_STRATEGY",
    ),
    "owner_disposal_intent": ("MOVE_HOME", "EXIT_MARKET", "CASH_RELEASE", "KEEP_UNDECIDED"),
    "owner_post_sale_plan": ("BUY_NEXT_HOME", "RENT_TEMPORARILY", "USE_CAPITAL_OTHER", "NO_CLEAR_PLAN"),
    "owner_disposal_timeline": (
        "ONE_TO_THREE_MONTHS",
        "THREE_TO_SIX_MONTHS",
        "SIX_TO_TWELVE_MONTHS",
        "NO_URGENCY",
    ),
    "tenant_rental_purpose": ("WORK_SINGLE_OR_SHARED", "STUDY", "FAMILY_WITH_CHILDREN"),
    "tenant_lease_duration": ("UNDER_6M", "SIX_TO_TWELVE_MONTHS", "ONE_TO_TWO_YEARS", "OVER_TWO_YEARS"),
    "tenant_relocation_origin": ("SAME_CITY", "DOMESTIC_OTHER_CITY", "INTERNATIONAL_OR_FOREIGNER"),
    "buyer_purchase_purpose": ("LIVE_LONG_TERM", "RENTAL_CASHFLOW", "RENOVATE_RESELL"),
    "buyer_post_purchase_expectation": (
        "STABLE_RENTAL_INCOME",
        "QUICK_RENOVATION_PROFIT",
        "LONG_TERM_APPRECIATION",
    ),
    "buyer_renovation_readiness": ("READY_IF_GOOD_DEAL", "NOT_READY", "UNSURE"),
}

PURPOSE_TEXT_ALIASES = {
    "cho thue": PurposeCode.RENT_OUT,
    "ban": PurposeCode.SELL,
    "tim thue": PurposeCode.RENT,
    "thue": PurposeCode.RENT,
    "tim mua": PurposeCode.BUY,
    "mua": PurposeCode.BUY,
}


def _normalize_enum_text(raw_value: str) -> str:
    normalized_value = unicodedata.normalize("NFKD", raw_value)
    normalized_value = "".join(ch for ch in normalized_value if not unicodedata.combining(ch))
    normalized_value = normalized_value.replace("\u0111", "d").replace("\u0110", "d").lower()
    normalized_value = normalized_value.replace("bđs", "bat dong san").replace("bds", "bat dong san")
    normalized_value = re.sub(r"[^a-z0-9\s]+", " ", normalized_value)
    return re.sub(r"\s+", " ", normalized_value).strip()


def _normalize_enum_token(raw_value: str) -> str:
    normalized_value = unicodedata.normalize("NFKC", raw_value).strip().upper()
    normalized_value = re.sub(r"[^A-Z0-9]+", "_", normalized_value)
    return re.sub(r"_+", "_", normalized_value).strip("_")


SEGMENT_ANSWER_TEXT_ALIASES: dict[str, dict[str, str]] = {
    field_name: {_normalize_enum_text(raw_label): canonical_value for raw_label, canonical_value in raw_aliases.items()}
    for field_name, raw_aliases in {
        "landlord_property_count": {
            "1 căn": "ONE",
            "2-5 căn": "TWO_TO_FIVE",
            "6-20 căn": "SIX_TO_TWENTY",
            "Hơn 20 căn": "MORE_THAN_TWENTY",
        },
        "landlord_management_mode": {
            "Tự quản lý": "SELF_MANAGED",
            "Môi giới hỗ trợ": "BROKER_ASSISTED",
            "Thuê quản lý vận hành": "PROFESSIONAL_OPERATOR",
            "Có đội ngũ riêng phụ trách": "IN_HOUSE_TEAM",
        },
        "landlord_rental_goal": {
            "Thêm thu nhập": "SUPPLEMENTAL_INCOME",
            "Tối ưu lợi nhuận": "PORTFOLIO_CASHFLOW",
            "Tối ưu dòng tiền và lợi nhuận từ danh mục": "PORTFOLIO_CASHFLOW",
            "Sinh lời chờ tăng giá": "HOLD_FOR_APPRECIATION",
            "Khai thác bài bản": "INSTITUTIONAL_STRATEGY",
        },
        "owner_disposal_intent": {
            "Bán, chuyển nhà khác hợp hơn": "MOVE_HOME",
            "Bán hẳn": "EXIT_MARKET",
            "Vay thêm/Rút vốn, vẫn giữ nhà": "CASH_RELEASE",
            "Vay thêm/Rútvốn, vẫn giữ nhà": "CASH_RELEASE",
            "Đang cân nhắc": "KEEP_UNDECIDED",
        },
        "owner_post_sale_plan": {
            "Mua căn khác để ở": "BUY_NEXT_HOME",
            "Chuyển sang thuê": "RENT_TEMPORARILY",
            "Dùng vốn cho mục đích khác": "USE_CAPITAL_OTHER",
            "Chưa có kế hoạch cụ thể": "NO_CLEAR_PLAN",
        },
        "owner_disposal_timeline": {
            "1-3 tháng": "ONE_TO_THREE_MONTHS",
            "3-6 tháng": "THREE_TO_SIX_MONTHS",
            "6-12 tháng": "SIX_TO_TWELVE_MONTHS",
            "Chưa gấp, đang tìm hiểu": "NO_URGENCY",
        },
        "tenant_rental_purpose": {
            "Ở một mình/ở ghép": "WORK_SINGLE_OR_SHARED",
            "Học tập": "STUDY",
            "Gia đình sinh sống, có con nhỏ": "FAMILY_WITH_CHILDREN",
        },
        "tenant_lease_duration": {
            "Dưới 6 tháng": "UNDER_6M",
            "6-12 tháng": "SIX_TO_TWELVE_MONTHS",
            "1-2 năm": "ONE_TO_TWO_YEARS",
            "Trên 2 năm": "OVER_TWO_YEARS",
        },
        "tenant_relocation_origin": {
            "Cùng thành phố": "SAME_CITY",
            "Từ tỉnh/thành khác trong nước": "DOMESTIC_OTHER_CITY",
            "Từ nước ngoài về/người nước ngoài": "INTERNATIONAL_OR_FOREIGNER",
        },
        "buyer_purchase_purpose": {
            "An cư lâu dài": "LIVE_LONG_TERM",
            "Cho thuê/Lấy dòng tiền": "RENTAL_CASHFLOW",
            "Cải tạo/Sửa chữa và bán lại": "RENOVATE_RESELL",
        },
        "buyer_post_purchase_expectation": {
            "Dòng tiền ổn định": "STABLE_RENTAL_INCOME",
            "Lợi nhuận nhanh sau bán": "QUICK_RENOVATION_PROFIT",
            "Tài sản tăng giá giữ dài hạn": "LONG_TERM_APPRECIATION",
        },
        "buyer_renovation_readiness": {
            "Có giá tốt, pháp lý rõ": "READY_IF_GOOD_DEAL",
            "Ưu tiên nhà sẵn/mới bàn giao": "NOT_READY",
            "Chưa có ưu tiên": "UNSURE",
        },
    }.items()
}


def normalize_segment_answer_value(field_name: str, raw_value: Any) -> str | None:
    if raw_value is None:
        return None

    if isinstance(raw_value, StrEnum):
        raw_value = raw_value.value
    if not isinstance(raw_value, str):
        return None

    normalized_value = _normalize_enum_token(raw_value)
    if not normalized_value:
        return None

    allowed_values = SEGMENT_ANSWER_VALUES.get(field_name, ())
    canonical_by_normalized = {_normalize_enum_token(value): value for value in allowed_values}
    canonical_value = canonical_by_normalized.get(normalized_value)
    if canonical_value is not None:
        return canonical_value

    normalized_text = _normalize_enum_text(raw_value)
    return SEGMENT_ANSWER_TEXT_ALIASES.get(field_name, {}).get(normalized_text)


class CustomerInfo(BaseModel):
    model_config = ConfigDict(
        extra="ignore",
        str_strip_whitespace=True,
    )

    name: str | None = Field(
        default=None,
        description="Customer name extracted from conversation as free text.",
    )
    phone: str | None = Field(
        default=None,
        description="Customer phone number extracted from conversation as free text.",
    )
    email: str | None = Field(
        default=None,
        description="Customer email extracted from conversation as free text.",
    )
    budget: str | None = Field(
        default=None,
        description="Customer budget extracted from conversation as free text.",
    )
    purpose: PurposeCode | None = Field(
        default=None,
        description="Normalized customer purpose code: RENT_OUT, SELL, RENT, or BUY.",
    )
    location: str | None = Field(
        default=None,
        description="Customer preferred location extracted from conversation as free text.",
    )
    timeline: str | None = Field(
        default=None,
        description="Customer purchase or rental timeline extracted from conversation as free text.",
    )

    @classmethod
    def _normalize_purpose_code(cls, raw_value: Any) -> PurposeCode | None:
        if raw_value is None:
            return None

        if isinstance(raw_value, PurposeCode):
            return raw_value
        if not isinstance(raw_value, str):
            return None

        normalized_value = _normalize_enum_token(raw_value)
        if not normalized_value:
            return None

        canonical_codes = {code.value: code for code in PurposeCode}
        purpose_code = canonical_codes.get(normalized_value)
        if purpose_code is not None:
            return purpose_code

        return PURPOSE_TEXT_ALIASES.get(_normalize_enum_text(raw_value))

    @field_validator("purpose", mode="before")
    @classmethod
    def normalize_purpose(cls, raw_value: Any) -> PurposeCode | None:
        return cls._normalize_purpose_code(raw_value)


class SegmentSignalExtractionResult(BaseModel):
    model_config = ConfigDict(
        extra="ignore",
        str_strip_whitespace=True,
    )

    purpose: PurposeCode | None = Field(
        default=None,
        description="Normalized customer purpose code for segment detection: RENT_OUT, SELL, RENT, or BUY.",
    )
    landlord_property_count: LandlordPropertyCount | None = Field(
        default=None,
        description="Segment answer for Q-L1: ONE, TWO_TO_FIVE, SIX_TO_TWENTY, MORE_THAN_TWENTY.",
    )
    landlord_management_mode: LandlordManagementMode | None = Field(
        default=None,
        description=("Segment answer for Q-L2: SELF_MANAGED, BROKER_ASSISTED, PROFESSIONAL_OPERATOR, IN_HOUSE_TEAM."),
    )
    landlord_rental_goal: LandlordRentalGoal | None = Field(
        default=None,
        description=(
            "Segment answer for Q-L3: SUPPLEMENTAL_INCOME, PORTFOLIO_CASHFLOW, "
            "HOLD_FOR_APPRECIATION, INSTITUTIONAL_STRATEGY."
        ),
    )
    owner_disposal_intent: OwnerDisposalIntent | None = Field(
        default=None,
        description="Segment answer for Q-O1: MOVE_HOME, EXIT_MARKET, CASH_RELEASE, KEEP_UNDECIDED.",
    )
    owner_post_sale_plan: OwnerPostSalePlan | None = Field(
        default=None,
        description="Segment answer for Q-O2: BUY_NEXT_HOME, RENT_TEMPORARILY, USE_CAPITAL_OTHER, NO_CLEAR_PLAN.",
    )
    owner_disposal_timeline: OwnerDisposalTimeline | None = Field(
        default=None,
        description=(
            "Segment answer for Q-O3: ONE_TO_THREE_MONTHS, THREE_TO_SIX_MONTHS, SIX_TO_TWELVE_MONTHS, NO_URGENCY."
        ),
    )
    tenant_rental_purpose: TenantRentalPurpose | None = Field(
        default=None,
        description="Segment answer for Q-T1: WORK_SINGLE_OR_SHARED, STUDY, FAMILY_WITH_CHILDREN.",
    )
    tenant_lease_duration: TenantLeaseDuration | None = Field(
        default=None,
        description="Segment answer for Q-T2: UNDER_6M, SIX_TO_TWELVE_MONTHS, ONE_TO_TWO_YEARS, OVER_TWO_YEARS.",
    )
    tenant_relocation_origin: TenantRelocationOrigin | None = Field(
        default=None,
        description="Segment answer for Q-T3: SAME_CITY, DOMESTIC_OTHER_CITY, INTERNATIONAL_OR_FOREIGNER.",
    )
    buyer_purchase_purpose: BuyerPurchasePurpose | None = Field(
        default=None,
        description="Segment answer for Q-B1: LIVE_LONG_TERM, RENTAL_CASHFLOW, RENOVATE_RESELL.",
    )
    buyer_post_purchase_expectation: BuyerPostPurchaseExpectation | None = Field(
        default=None,
        description=("Segment answer for Q-B2: STABLE_RENTAL_INCOME, QUICK_RENOVATION_PROFIT, LONG_TERM_APPRECIATION."),
    )
    buyer_renovation_readiness: BuyerRenovationReadiness | None = Field(
        default=None,
        description="Segment answer for Q-B3: READY_IF_GOOD_DEAL, NOT_READY, UNSURE.",
    )

    @field_validator("purpose", mode="before")
    @classmethod
    def normalize_purpose(cls, raw_value: Any) -> PurposeCode | None:
        return CustomerInfo._normalize_purpose_code(raw_value)

    @field_validator(*SEGMENT_ANSWER_FIELD_NAMES, mode="before")
    @classmethod
    def normalize_segment_answer(cls, raw_value: Any, info: ValidationInfo) -> str | None:
        if info.field_name is None:
            return None
        return normalize_segment_answer_value(info.field_name, raw_value)


class CustomerInfoExtractionResult(CustomerInfo):
    has_product_inquiry: bool = Field(
        default=False,
        description="Whether the latest user turn shows concrete real-estate inquiry interest.",
    )
    has_scheduled: bool = Field(
        default=False,
        description="Whether the latest user turn confirms or schedules a property viewing.",
    )
    has_commit_signal: bool = Field(
        default=False,
        description="Whether the latest user turn signals agreement to move forward with a deal.",
    )

    def to_customer_info(self) -> CustomerInfo:
        return CustomerInfo.model_validate(
            {field_name: getattr(self, field_name) for field_name in CustomerInfo.model_fields}
        )


class CollectorStateSnapshot(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    customer_info: CustomerInfo | None = Field(
        default=None,
        description="Public customer info stored in collector state.",
    )
    current_stage: str | None = Field(
        default=None,
        description="Current customer journey stage resolved from the external DMN.",
    )
    current_status: str | None = Field(
        default=None,
        description="Default customer status derived from the current customer journey stage.",
    )
    latest_segments: str | None = Field(
        default=None,
        description='Latest normalized segment pair in format "segment_main/segment_sub".',
    )


class CustomerInfoResponse(BaseModel):
    model_config = ConfigDict(
        extra="ignore",
        str_strip_whitespace=True,
    )

    name: str | None = Field(default=None)
    phone: str | None = Field(default=None)
    email: str | None = Field(default=None)
    budget: int | None = Field(default=None)
    purpose: PurposeCode | None = Field(default=None)
    location: str | None = Field(default=None)
    timeline: str | None = Field(default=None)


class AgentXResponseStateSnapshot(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    customer_info: CustomerInfoResponse | None = Field(
        default=None,
        description="Public customer info snapshot returned by AgentX final response APIs.",
    )
    current_stage: str | None = Field(
        default=None,
        description="Current customer journey stage resolved from the external DMN.",
    )
    current_status: str | None = Field(
        default=None,
        description="Default customer status derived from the current customer journey stage.",
    )
    latest_segments: str | None = Field(
        default=None,
        description='Latest normalized segment pair in format "segment_main/segment_sub".',
    )
    interested_property_id: list[str] = Field(
        default_factory=list,
        description="Ordered ids of the latest interested properties resolved for the current turn.",
    )
