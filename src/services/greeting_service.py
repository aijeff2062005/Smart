from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

from src.configs import get_settings
from src.constants.property_enums import UserType


def _clean_greeting_name(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()


def resolve_greeting_display_name(
    *,
    user_id: str,
    customer_info: dict[str, Any] | None = None,
    session_state: dict[str, Any] | None = None,
) -> str:
    customer_info = customer_info or {}
    session_state = session_state or {}
    customer_info_from_state = session_state.get("customer_info", {})
    if not isinstance(customer_info_from_state, dict):
        customer_info_from_state = {}

    for candidate in (
        customer_info.get("name"),
        customer_info.get("full_name"),
        customer_info_from_state.get("name"),
        customer_info_from_state.get("full_name"),
        session_state.get("student_name"),
    ):
        cleaned_name = _clean_greeting_name(candidate)
        if cleaned_name:
            return cleaned_name
    return "anh/chị"


def _resolve_day_period(local_timestamp: datetime) -> str:
    hour = local_timestamp.hour
    if 5 <= hour < 12:
        return "sáng"
    if 12 <= hour < 18:
        return "chiều"
    return "tối"


def resolve_user_type(customer_info: dict[str, Any] | None = None) -> UserType | None:
    if not customer_info:
        return None
    user_type_str = customer_info.get("user_type")
    if not isinstance(user_type_str, str):
        return None
    try:
        return UserType(user_type_str.lower())
    except ValueError:
        return None


def build_default_greeting_message(
    *,
    display_name: str,
    local_timestamp: datetime,
    user_type: UserType | None = None,
) -> str:
    day_period = _resolve_day_period(local_timestamp)

    if user_type == UserType.SALES:
        return (
            f"Chào buổi {day_period} {display_name}! "
            "Em là trợ lý hỗ trợ nội bộ dành cho Sales BĐS. "
            "Anh/chị cần tra cứu thông tin dự án, giá hay chính sách bán hàng gì không ạ?"
        )

    return (
        f"Chào buổi {day_period} {display_name}, em là trợ lý hỗ trợ về việc mua bán BĐS. "
        "Hôm nay anh/chị muốn em hỗ trợ thông tin gì về BĐS nè?"
    )


class GreetingService:
    async def build_first_contact_greeting(
        self,
        *,
        user_id: str,
        customer_info: dict[str, Any] | None = None,
        session_state: dict[str, Any] | None = None,
        local_timestamp: datetime | None = None,
    ) -> str:
        settings = get_settings()
        timestamp = local_timestamp or datetime.now(UTC)
        timezone = ZoneInfo(settings.agent_x_greeting_timezone)
        local_time = timestamp.astimezone(timezone)

        display_name = resolve_greeting_display_name(
            user_id=user_id,
            customer_info=customer_info,
            session_state=session_state,
        )
        user_type = resolve_user_type(customer_info=customer_info)

        return build_default_greeting_message(
            display_name=display_name,
            local_timestamp=local_time,
            user_type=user_type,
        )
