from datetime import UTC, datetime, timedelta

from src.constants import (
    ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY,
    ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY,
    ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY,
)
from src.utils.anonymous_access_utils import (
    build_finalize_anonymous_quota_state_delta,
    build_login_button,
    clear_auth_required_in_state,
    is_anonymous_quota_exhausted,
    mark_anonymous_quota_pending_in_state,
    mark_auth_required_in_state,
    refresh_anonymous_quota_window_in_state,
    reset_anonymous_quota_in_state,
)


def test_mark_auth_required_in_state_sets_login_button_and_reason():
    state = {"extra_data": {"buttons": [{"name": "Cũ", "option_id": "OLD"}]}}

    mark_auth_required_in_state(state, reason="customer_group_2")

    assert state["auth_required"] is True
    assert state["auth_required_reason"] == "customer_group_2"
    assert state["extra_data"]["buttons"] == [build_login_button()]


def test_clear_auth_required_in_state_removes_login_button_only():
    state = {
        "auth_required": True,
        "auth_required_reason": "quota_exhausted",
        "extra_data": {
            "buttons": [
                build_login_button(),
                {"name": "Tự quản lý", "option_id": "Q-L2_A"},
            ]
        },
    }

    clear_auth_required_in_state(state)

    assert state["auth_required"] is False
    assert state["auth_required_reason"] is None
    assert state["extra_data"]["buttons"] == [{"name": "Tự quản lý", "option_id": "Q-L2_A"}]


def test_build_login_button_uses_auth_event_contract():
    assert build_login_button() == {
        "name": "Đăng nhập",
        "type": "event",
        "event": "AUTH_LOGIN",
        "payload": {},
    }


def test_reset_anonymous_quota_in_state_clears_all_quota_fields():
    state = {
        ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY: 3,
        ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY: datetime.now(UTC).isoformat(),
        ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY: True,
    }

    reset_anonymous_quota_in_state(state)

    assert state[ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY] == 0
    assert state[ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY] is None
    assert state[ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY] is False


def test_mark_anonymous_quota_pending_initializes_window_start():
    state = {}
    now = datetime(2026, 5, 26, 10, 0, tzinfo=UTC)

    mark_anonymous_quota_pending_in_state(state, now=now)

    assert state[ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY] == 0
    assert state[ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY] is True
    assert state[ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY] == now.isoformat()


def test_is_anonymous_quota_exhausted_returns_true_only_inside_active_window():
    now = datetime(2026, 5, 26, 10, 0, tzinfo=UTC)
    state = {
        ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY: 3,
        ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY: now.isoformat(),
    }

    assert is_anonymous_quota_exhausted(state, now=now) is True
    assert is_anonymous_quota_exhausted(state, now=now + timedelta(hours=25)) is False


def test_refresh_anonymous_quota_window_in_state_resets_expired_window():
    now = datetime(2026, 5, 26, 10, 0, tzinfo=UTC)
    state = {
        ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY: 2,
        ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY: (now - timedelta(hours=25)).isoformat(),
        ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY: True,
    }

    refresh_anonymous_quota_window_in_state(state, now=now)

    assert state[ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY] == 0
    assert state[ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY] is None
    assert state[ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY] is False


def test_build_finalize_anonymous_quota_state_delta_marks_last_free_turn():
    now = datetime(2026, 5, 26, 10, 0, tzinfo=UTC)
    state = {
        ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY: 2,
        ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY: now.isoformat(),
        ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY: True,
    }

    delta, is_last_free_turn = build_finalize_anonymous_quota_state_delta(state, now=now)

    assert delta == {
        ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY: False,
        ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY: 3,
        ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY: now.isoformat(),
    }
    assert is_last_free_turn is True


def test_build_finalize_anonymous_quota_state_delta_returns_none_without_pending():
    delta, is_last_free_turn = build_finalize_anonymous_quota_state_delta(
        {ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY: False}
    )

    assert delta is None
    assert is_last_free_turn is False
