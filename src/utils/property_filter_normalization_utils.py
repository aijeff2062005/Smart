import re
from collections.abc import Mapping
from typing import Any

from src.constants import ListingType

SEMANTIC_SIGNAL_LOOKBEHIND_CHARS = 64
SEMANTIC_SIGNAL_LOOKAHEAD_CHARS = 40
AMOUNT_PATTERN = re.compile(
    r"(?<!\w)(?P<number>\d+(?:[\.,]\d+)?)\s*(?P<unit>tỷ|tỉ|ty|ti|triệu|trieu)(?!\w)",
    re.IGNORECASE,
)
RANGE_PATTERN = re.compile(
    r"(?<!\w)(?P<lower>\d+(?:[\.,]\d+)?)\s*"
    r"(?P<lower_unit>tỷ|tỉ|ty|ti|triệu|trieu)?\s*"
    r"(?:đến\s+khoảng|den\s+khoang|-|đến|den|tới|toi)\s*"
    r"(?P<upper>\d+(?:[\.,]\d+)?)\s*"
    r"(?P<upper_unit>tỷ|tỉ|ty|ti|triệu|trieu)(?!\w)",
    re.IGNORECASE,
)
PRICE_SIGNAL_TRAILING_CONTEXT_PATTERN = re.compile(
    r"^(?:"
    r"\s+|[:=,.;/-]+|"
    r"là|la|mức|muc|giá|gia|tầm|tam|khoảng|khoang|cỡ|co|"
    r"được|duoc|vào|vao|tối|toi|đa|da|thiểu|thieu|"
    r"ngân|ngan|sách|sach|tài|tai|chính|chinh|"
    r"của|cua|tôi|toi|mình|minh|em|anh|chị|chi"
    r")*$",
    flags=re.IGNORECASE,
)
PRICE_UPPER_BOUND_SIGNALS = (
    "dưới",
    "duoi",
    "tối đa",
    "toi da",
    "không quá",
    "khong qua",
    "đổ lại",
    "do lai",
    "quay đầu",
    "quay dau",
    "ngân sách",
    "ngan sach",
    "tài chính",
    "tai chinh",
)
PRICE_UPPER_BOUND_SUFFIX_SIGNALS = ("đổ lại", "do lai", "quay đầu", "quay dau")
PRICE_LOWER_BOUND_SIGNALS = ("trên", "tren", "tối thiểu", "toi thieu")
PRICE_LOWER_BOUND_SUFFIX_SIGNALS = ("trở lên", "tro len")
PRICE_APPROXIMATE_SIGNALS = (
    "khoảng",
    "khoang",
    "tầm",
    "tam",
    "ước chừng",
    "uoc chung",
    "ước lượng",
    "uoc luong",
    "xấp xỉ",
    "xap xi",
    "quanh",
    "cỡ",
)
APPROXIMATE_PRICE_TOLERANCE = 0.1
PURPOSE_TO_LISTING_TYPE = {
    "BUY": ListingType.SALE,
    "SELL": ListingType.SALE,
    "RENT": ListingType.RENT,
    "RENT_OUT": ListingType.RENT,
}

SALE_SIGNAL_PATTERNS = (
    r"mua",
    r"tìm\s+mua",
    r"tim\s+mua",
    r"cần\s+mua",
    r"can\s+mua",
    r"muốn\s+mua",
    r"muon\s+mua",
    r"bán",
    r"cần\s+bán",
    r"can\s+ban",
    r"muốn\s+bán",
    r"muon\s+ban",
    r"bán\s+(?:nhà|căn|đất|bđs|bất\s+động\s+sản|chung\s+cư|căn\s+hộ)",
    r"ban\s+(?:nha|can|dat|bds|bat\s+dong\s+san|chung\s+cu|can\s+ho)",
    r"sang\s+nhượng",
    r"sang\s+nhuong",
)
RENT_SIGNAL_PATTERNS = (
    r"thuê",
    r"thue",
    r"tìm\s+thuê",
    r"tim\s+thue",
    r"cần\s+thuê",
    r"can\s+thue",
    r"muốn\s+thuê",
    r"muon\s+thue",
    r"cho\s+thuê",
    r"cho\s+thue",
)


def _compile_semantic_phrase_pattern(signal: str) -> re.Pattern[str]:
    normalized_signal = re.escape(signal.strip())
    normalized_signal = re.sub(r"\\\s+", r"\\s+", normalized_signal)
    return re.compile(rf"(?<!\w){normalized_signal}(?!\w)", flags=re.IGNORECASE)


def _compile_semantic_regex_pattern(signal: str) -> re.Pattern[str]:
    return re.compile(rf"(?<!\w)(?:{signal})(?!\w)", flags=re.IGNORECASE)


PRICE_UPPER_BOUND_SIGNAL_RE = tuple(_compile_semantic_phrase_pattern(signal) for signal in PRICE_UPPER_BOUND_SIGNALS)
PRICE_UPPER_BOUND_SUFFIX_SIGNAL_RE = tuple(
    _compile_semantic_phrase_pattern(signal) for signal in PRICE_UPPER_BOUND_SUFFIX_SIGNALS
)
PRICE_LOWER_BOUND_SIGNAL_RE = tuple(_compile_semantic_phrase_pattern(signal) for signal in PRICE_LOWER_BOUND_SIGNALS)
PRICE_LOWER_BOUND_SUFFIX_SIGNAL_RE = tuple(
    _compile_semantic_phrase_pattern(signal) for signal in PRICE_LOWER_BOUND_SUFFIX_SIGNALS
)
PRICE_APPROXIMATE_SIGNAL_RE = tuple(_compile_semantic_phrase_pattern(signal) for signal in PRICE_APPROXIMATE_SIGNALS)
SALE_SIGNAL_RE = tuple(_compile_semantic_regex_pattern(signal) for signal in SALE_SIGNAL_PATTERNS)
RENT_SIGNAL_RE = tuple(_compile_semantic_regex_pattern(signal) for signal in RENT_SIGNAL_PATTERNS)


def _get_mapping_value(value: Any, key: str) -> Any:
    if isinstance(value, Mapping):
        return value.get(key)
    return getattr(value, key, None)


def infer_listing_type_from_context(
    state: Mapping[str, Any] | None, query_text: str | None = None
) -> ListingType | None:
    customer_info = _get_mapping_value(state or {}, "customer_info")
    purpose = _get_mapping_value(customer_info, "purpose")
    if isinstance(purpose, str):
        listing_type = PURPOSE_TO_LISTING_TYPE.get(purpose.strip().upper())
        if listing_type is not None:
            return listing_type

    normalized_query = query_text or ""
    has_sale_signal = any(pattern.search(normalized_query) for pattern in SALE_SIGNAL_RE)
    has_rent_signal = any(pattern.search(normalized_query) for pattern in RENT_SIGNAL_RE)
    if has_sale_signal and not has_rent_signal:
        return ListingType.SALE
    if has_rent_signal and not has_sale_signal:
        return ListingType.RENT
    return None


def apply_listing_type_filter_from_context(
    plan: Any,
    *,
    state: Mapping[str, Any] | None = None,
    query_text: str | None = None,
) -> None:
    filters = getattr(plan, "filters", None)
    if filters is None or not hasattr(filters, "listing_type") or filters.listing_type is not None:
        return

    listing_type = infer_listing_type_from_context(state, query_text)
    if listing_type is not None:
        filters.listing_type = listing_type


def _parse_money_amount_vnd(number_text: str, unit_text: str) -> int | None:
    raw_number = number_text.replace(",", ".")
    try:
        number = float(raw_number)
    except ValueError:
        return None

    unit = unit_text.casefold()
    multiplier = 1_000_000_000 if unit in {"tỷ", "tỉ", "ty", "ti"} else 1_000_000
    return round(number * multiplier)


def _has_signal_before_amount(query_text: str, amount_start: int, signals: tuple[re.Pattern[str], ...]) -> bool:
    prefix = query_text[max(0, amount_start - SEMANTIC_SIGNAL_LOOKBEHIND_CHARS) : amount_start]
    for signal in signals:
        for match in signal.finditer(prefix):
            if PRICE_SIGNAL_TRAILING_CONTEXT_PATTERN.fullmatch(prefix[match.end() :]):
                return True
    return False


def _has_signal_after_amount(query_text: str, amount_end: int, signals: tuple[re.Pattern[str], ...]) -> bool:
    suffix = query_text[amount_end : amount_end + SEMANTIC_SIGNAL_LOOKAHEAD_CHARS]
    return any(signal.search(suffix) for signal in signals)


def _apply_price_range(filters: Any, lower_bound: int, upper_bound: int) -> None:
    if hasattr(filters, "price_gte"):
        filters.price_gte = lower_bound
    if hasattr(filters, "price_lte"):
        filters.price_lte = upper_bound


def _apply_approximate_price_range(filters: Any, parsed_value: int) -> None:
    lower_bound = round(parsed_value * (1 - APPROXIMATE_PRICE_TOLERANCE))
    upper_bound = round(parsed_value * (1 + APPROXIMATE_PRICE_TOLERANCE))
    _apply_price_range(filters, lower_bound, upper_bound)


def apply_price_filters_from_query(plan: Any, *, query_text: str | None = None) -> None:
    filters = getattr(plan, "filters", None)
    if filters is None:
        return

    normalized_query = query_text or ""
    range_match = RANGE_PATTERN.search(normalized_query)
    if range_match is not None:
        lower_unit = range_match.group("lower_unit") or range_match.group("upper_unit")
        lower_value = _parse_money_amount_vnd(range_match.group("lower"), lower_unit)
        upper_value = _parse_money_amount_vnd(range_match.group("upper"), range_match.group("upper_unit"))
        if lower_value is None or upper_value is None:
            return

        lower_bound, upper_bound = sorted((lower_value, upper_value))
        _apply_price_range(filters, lower_bound, upper_bound)
        return

    matches = list(AMOUNT_PATTERN.finditer(normalized_query))
    if len(matches) != 1:
        return

    match = matches[0]
    parsed_value = _parse_money_amount_vnd(match.group("number"), match.group("unit"))
    if parsed_value is None:
        return

    has_upper_signal = _has_signal_before_amount(
        normalized_query,
        match.start(),
        PRICE_UPPER_BOUND_SIGNAL_RE,
    ) or _has_signal_after_amount(
        normalized_query,
        match.end(),
        PRICE_UPPER_BOUND_SUFFIX_SIGNAL_RE,
    )
    has_lower_signal = _has_signal_before_amount(
        normalized_query,
        match.start(),
        PRICE_LOWER_BOUND_SIGNAL_RE,
    ) or _has_signal_after_amount(
        normalized_query,
        match.end(),
        PRICE_LOWER_BOUND_SUFFIX_SIGNAL_RE,
    )
    has_approximate_signal = _has_signal_before_amount(
        normalized_query,
        match.start(),
        PRICE_APPROXIMATE_SIGNAL_RE,
    )
    if has_upper_signal and hasattr(filters, "price_lte"):
        filters.price_lte = parsed_value
    elif has_lower_signal and hasattr(filters, "price_gte"):
        filters.price_gte = parsed_value
    elif has_approximate_signal:
        _apply_approximate_price_range(filters, parsed_value)


def extract_budget_value_from_text(query_text: str | None) -> int | None:
    if not isinstance(query_text, str):
        return None

    normalized_query = query_text.strip()
    if not normalized_query:
        return None

    range_match = RANGE_PATTERN.search(normalized_query)
    if range_match is not None:
        lower_unit = range_match.group("lower_unit") or range_match.group("upper_unit")
        lower_value = _parse_money_amount_vnd(range_match.group("lower"), lower_unit)
        upper_value = _parse_money_amount_vnd(range_match.group("upper"), range_match.group("upper_unit"))
        if lower_value is None or upper_value is None:
            return None
        return max(lower_value, upper_value)

    match = AMOUNT_PATTERN.search(normalized_query)
    if match is None:
        return None

    return _parse_money_amount_vnd(match.group("number"), match.group("unit"))


def apply_contextual_filter_defaults(
    plan: Any,
    *,
    state: Any = None,
    query_text: str | None = None,
) -> None:
    apply_listing_type_filter_from_context(plan, state=state, query_text=query_text)
    customer_info = _get_mapping_value(state or {}, "customer_info")
    budget_text = _get_mapping_value(customer_info, "budget")
    price_query_text = query_text if query_text and AMOUNT_PATTERN.search(query_text) else budget_text
    apply_price_filters_from_query(plan, query_text=price_query_text if isinstance(price_query_text, str) else None)
