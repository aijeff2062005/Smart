from collections.abc import Mapping, MutableMapping
from datetime import UTC, datetime, timedelta
from typing import Any

from src.constants import (
    ANONYMOUS_GROUP1_QUOTA_LIMIT,
    ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY,
    ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY,
    ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY,
    ANONYMOUS_GROUP1_QUOTA_WINDOW_HOURS,
    LOGIN_BUTTON_EVENT,
    AUTH_REQUIRED_REASON_STATE_KEY,
    AUTH_REQUIRED_STATE_KEY,
    LOGIN_BUTTON_NAME,
    LOGIN_BUTTON_TYPE,
)


def normalize_user_type(raw_value: Any) -> str:
    if not isinstance(raw_value, str):
        return "customer"

    normalized = raw_value.strip().lower()
    if normalized in {"customer", "sales"}:
        return normalized
    return "customer"


def build_login_button() -> dict[str, Any]:
    return {
        "name": LOGIN_BUTTON_NAME,
        "type": LOGIN_BUTTON_TYPE,
        "event": LOGIN_BUTTON_EVENT,
        "payload": {},
    }


def _coerce_quota_used(raw_value: Any) -> int:
    if isinstance(raw_value, bool):
        return int(raw_value)
    if isinstance(raw_value, int):
        return max(raw_value, 0)
    if isinstance(raw_value, float):
        return max(int(raw_value), 0)
    if isinstance(raw_value, str):
        stripped = raw_value.strip()
        if not stripped:
            return 0
        try:
            return max(int(stripped), 0)
        except ValueError:
            return 0
    return 0


def parse_quota_started_at(raw_value: Any) -> datetime | None:
    if not isinstance(raw_value, str):
        return None

    stripped = raw_value.strip()
    if not stripped:
        return None

    try:
        parsed = datetime.fromisoformat(stripped)
    except ValueError:
        return None

    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def strip_login_buttons(raw_buttons: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_buttons, list):
        return []

    cleaned_buttons: list[dict[str, Any]] = []
    for raw_button in raw_buttons:
        if not isinstance(raw_button, Mapping):
            continue
        button = dict(raw_button)
        if button.get("name") == LOGIN_BUTTON_NAME:
            continue
        cleaned_buttons.append(button)
    return cleaned_buttons


def clear_login_button_in_state(state: MutableMapping[str, Any]) -> None:
    raw_extra_data = state.get("extra_data")
    extra_data = dict(raw_extra_data) if isinstance(raw_extra_data, Mapping) else {}

    buttons = strip_login_buttons(extra_data.get("buttons"))
    if buttons:
        extra_data["buttons"] = buttons
    else:
        extra_data.pop("buttons", None)

    if extra_data:
        state["extra_data"] = extra_data
    else:
        state["extra_data"] = {}


def set_login_button_in_state(state: MutableMapping[str, Any]) -> None:
    raw_extra_data = state.get("extra_data")
    extra_data = dict(raw_extra_data) if isinstance(raw_extra_data, Mapping) else {}
    extra_data["buttons"] = [build_login_button()]
    state["extra_data"] = extra_data


def clear_auth_required_in_state(state: MutableMapping[str, Any]) -> None:
    state[AUTH_REQUIRED_STATE_KEY] = False
    state[AUTH_REQUIRED_REASON_STATE_KEY] = None
    clear_login_button_in_state(state)


def mark_auth_required_in_state(state: MutableMapping[str, Any], *, reason: str) -> None:
    state[AUTH_REQUIRED_STATE_KEY] = True
    state[AUTH_REQUIRED_REASON_STATE_KEY] = reason
    state[ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY] = False
    set_login_button_in_state(state)


def reset_anonymous_quota_in_state(state: MutableMapping[str, Any]) -> None:
    state[ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY] = 0
    state[ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY] = None
    state[ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY] = False


def is_quota_window_expired(state: Mapping[str, Any], *, now: datetime | None = None) -> bool:
    started_at = parse_quota_started_at(state.get(ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY))
    if started_at is None:
        return False

    current_time = (now or datetime.now(UTC)).astimezone(UTC)
    return current_time - started_at >= timedelta(hours=ANONYMOUS_GROUP1_QUOTA_WINDOW_HOURS)


def refresh_anonymous_quota_window_in_state(state: MutableMapping[str, Any], *, now: datetime | None = None) -> None:
    if is_quota_window_expired(state, now=now):
        reset_anonymous_quota_in_state(state)


def is_anonymous_quota_exhausted(state: Mapping[str, Any], *, now: datetime | None = None) -> bool:
    if is_quota_window_expired(state, now=now):
        return False
    return _coerce_quota_used(state.get(ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY)) >= ANONYMOUS_GROUP1_QUOTA_LIMIT


def mark_anonymous_quota_pending_in_state(state: MutableMapping[str, Any], *, now: datetime | None = None) -> None:
    current_time = (now or datetime.now(UTC)).astimezone(UTC)
    refresh_anonymous_quota_window_in_state(state, now=current_time)

    if parse_quota_started_at(state.get(ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY)) is None:
        state[ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY] = current_time.isoformat()

    state[ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY] = _coerce_quota_used(
        state.get(ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY)
    )
    state[ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY] = True


def build_finalize_anonymous_quota_state_delta(
    state: Mapping[str, Any],
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any] | None, bool]:
    if not bool(state.get(ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY)):
        return None, False

    current_time = (now or datetime.now(UTC)).astimezone(UTC)
    used = _coerce_quota_used(state.get(ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY))
    started_at = parse_quota_started_at(state.get(ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY))

    delta: dict[str, Any] = {
        ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY: False,
        ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY: used + 1,
        ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY: (started_at or current_time).isoformat(),
    }
    is_last_free_turn = used + 1 == ANONYMOUS_GROUP1_QUOTA_LIMIT
    return delta, is_last_free_turn
