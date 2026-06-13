from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from src.agents.intent_routing_agent import IntentRoutingAgent
from src.constants import (
    ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY,
    ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY,
    ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY,
)
from src.schemas.broker_question_classifier import (
    AuthRequiredReason,
    BrokerModule,
    BrokerQuestionClassification,
    ClassificationConfidence,
)


class _StateProxy(dict):
    def to_dict(self):
        return dict(self)


def _build_callback_context(question: str, *, state: dict | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        state=_StateProxy(state or {}),
        session=SimpleNamespace(
            events=[
                SimpleNamespace(
                    author="user",
                    content=SimpleNamespace(parts=[SimpleNamespace(text=question)]),
                )
            ]
        ),
    )


@pytest.mark.anyio
async def test_before_routing_callback_blocks_auth_required_question(monkeypatch):
    async def fake_classify(_question: str):
        return BrokerQuestionClassification(
            module=BrokerModule.OTHERS,
            confidence=ClassificationConfidence.HIGH,
            reasoning="Blocked customer-side question.",
            auth_required=True,
            auth_required_reason=AuthRequiredReason.CUSTOMER_GROUP_2,
        )

    agent = IntentRoutingAgent(enable_exact_caching=False, enable_tracing=False)
    callback_context = _build_callback_context("Vinhomes Grand Park còn căn nào?")
    monkeypatch.setattr("src.agents.intent_routing_agent.classify_broker_question", fake_classify)

    content = await agent._before_routing_callback(callback_context)

    assert content is not None
    assert callback_context.state["auth_required"] is True
    assert callback_context.state["auth_required_reason"] == "customer_group_2"
    assert callback_context.state["extra_data"]["buttons"] == [
        {"name": "Đăng nhập", "type": "event", "event": "AUTH_LOGIN", "payload": {}}
    ]
    assert callback_context.state["intent_routing"]["routing_units"][0]["primary_intent"] == "out_of_scope"


@pytest.mark.anyio
async def test_before_routing_callback_blocks_when_quota_exhausted(monkeypatch):
    async def fake_classify(_question: str):
        return BrokerQuestionClassification(
            module=BrokerModule.OTHERS,
            confidence=ClassificationConfidence.HIGH,
            reasoning="Allowed question.",
            auth_required=False,
            auth_required_reason=AuthRequiredReason.NONE,
        )

    agent = IntentRoutingAgent(enable_exact_caching=False, enable_tracing=False)
    now = datetime(2026, 5, 26, 10, 0, tzinfo=UTC)
    callback_context = _build_callback_context(
        "Thông tin về Vinhomes Grand Park",
        state={
            ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY: 3,
            ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY: now.isoformat(),
        },
    )
    monkeypatch.setattr("src.agents.intent_routing_agent.classify_broker_question", fake_classify)

    class _FakeDateTime:
        @staticmethod
        def now(_tz=None):
            return now

    monkeypatch.setattr("src.agents.intent_routing_agent.datetime", _FakeDateTime)

    content = await agent._before_routing_callback(callback_context)

    assert content is not None
    assert callback_context.state["auth_required_reason"] == "quota_exhausted"
    assert callback_context.state["intent_routing"]["routing_units"][0]["primary_intent"] == "out_of_scope"


@pytest.mark.anyio
async def test_before_routing_callback_marks_pending_quota_for_allowed_question(monkeypatch):
    async def fake_classify(_question: str):
        return BrokerQuestionClassification(
            module=BrokerModule.OTHERS,
            confidence=ClassificationConfidence.HIGH,
            reasoning="Allowed question.",
            auth_required=False,
            auth_required_reason=AuthRequiredReason.NONE,
        )

    agent = IntentRoutingAgent(enable_exact_caching=False, enable_tracing=False)
    now = datetime(2026, 5, 26, 10, 0, tzinfo=UTC)
    callback_context = _build_callback_context("Tôi có 3 tỷ tìm căn hộ ở Thủ Đức")
    monkeypatch.setattr("src.agents.intent_routing_agent.classify_broker_question", fake_classify)

    class _FakeDateTime:
        @staticmethod
        def now(_tz=None):
            return now

    monkeypatch.setattr("src.agents.intent_routing_agent.datetime", _FakeDateTime)

    content = await agent._before_routing_callback(callback_context)

    assert content is None
    assert callback_context.state[ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY] is True
    assert callback_context.state[ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY] == now.isoformat()


@pytest.mark.anyio
async def test_before_routing_callback_mutates_runtime_state_not_to_dict_copy(monkeypatch):
    async def fake_classify(_question: str):
        return BrokerQuestionClassification(
            module=BrokerModule.OTHERS,
            confidence=ClassificationConfidence.HIGH,
            reasoning="Allowed question.",
            auth_required=False,
            auth_required_reason=AuthRequiredReason.NONE,
        )

    agent = IntentRoutingAgent(enable_exact_caching=False, enable_tracing=False)
    now = datetime(2026, 5, 26, 10, 0, tzinfo=UTC)
    callback_context = _build_callback_context("Tôi có 3 tỷ tìm căn hộ ở Thủ Đức")
    monkeypatch.setattr("src.agents.intent_routing_agent.classify_broker_question", fake_classify)

    class _FakeDateTime:
        @staticmethod
        def now(_tz=None):
            return now

    monkeypatch.setattr("src.agents.intent_routing_agent.datetime", _FakeDateTime)

    content = await agent._before_routing_callback(callback_context)

    assert content is None
    assert callback_context.state[ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY] == 0
    assert callback_context.state[ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY] is True
    assert callback_context.state.to_dict().get(ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY) is True


@pytest.mark.anyio
async def test_before_routing_callback_resets_quota_for_sales_user(monkeypatch):
    async def fail_classify(_question: str):
        raise AssertionError("sales users should bypass anonymous gate classification")

    agent = IntentRoutingAgent(enable_exact_caching=False, enable_tracing=False)
    callback_context = _build_callback_context(
        "Lead nào đang nguội dần?",
        state={
            "user_type": "sales",
            ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY: 2,
            ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY: datetime.now(UTC).isoformat(),
            ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY: True,
        },
    )
    monkeypatch.setattr("src.agents.intent_routing_agent.classify_broker_question", fail_classify)

    content = await agent._before_routing_callback(callback_context)

    assert content is None
    assert callback_context.state[ANONYMOUS_GROUP1_QUOTA_USED_STATE_KEY] == 0
    assert callback_context.state[ANONYMOUS_GROUP1_QUOTA_STARTED_AT_STATE_KEY] is None
    assert callback_context.state[ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY] is False
