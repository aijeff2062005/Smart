import json
import logging
from types import SimpleNamespace

import pytest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from src.agents.customer_info_collector_agent import CustomerInfoCollectorAgent, SegmentSignalDetectorAgent
from src.agents.playbook_guidance_agent import PlaybookGuidanceAgent
from src.constants import CUSTOMER_INFO_EXTRACTION_RESULT_STATE_KEY, SEGMENT_SIGNAL_DETECTION_RESULT_STATE_KEY
from src.schemas.customer_info import CustomerInfo


def _build_llm_response(payload: dict) -> LlmResponse:
    return LlmResponse(
        content=types.Content(
            role="model",
            parts=[types.Part.from_text(text=json.dumps(payload, ensure_ascii=False))],
        ),
        partial=False,
        turn_complete=True,
    )


def test_build_persisted_state_delta_only_keeps_public_collector_keys():
    delta = CustomerInfoCollectorAgent._build_persisted_state_delta(
        {
            "customer_info": {"name": "Nam"},
            "has_product_inquiry": True,
            "has_scheduled": False,
            "has_commit_signal": False,
            "current_stage": "interest",
            CUSTOMER_INFO_EXTRACTION_RESULT_STATE_KEY: {"name": "Nam"},
            "ignored_key": "ignored",
        }
    )

    assert delta == {
        "customer_info": {"name": "Nam"},
        "has_product_inquiry": True,
        "has_scheduled": False,
        "has_commit_signal": False,
        "current_stage": "interest",
    }


def test_customer_info_collector_agent_uses_runtime_instruction_provider():
    agent = CustomerInfoCollectorAgent(enable_exact_caching=False, enable_tracing=False)

    assert agent.instruction_provider is not None


def test_instruction_provider_injects_known_customer_info_context():
    agent = CustomerInfoCollectorAgent(enable_exact_caching=False, enable_tracing=False)
    readonly_context = SimpleNamespace(
        state={
            "customer_info": {
                "name": "Nam cũ",
                "phone": "0901234567",
                "email": None,
                "budget": None,
                "purpose": None,
                "location": None,
                "timeline": None,
            }
        }
    )

    instruction = agent.instruction_provider(readonly_context)

    assert "Runtime Customer Context" in instruction
    assert "name: Nam cũ" in instruction
    assert 'phone: "0901234567"' in instruction
    assert "Conversation context" not in instruction


def test_segment_signal_instruction_provider_injects_playbook_context_without_option_ids():
    agent = SegmentSignalDetectorAgent(enable_exact_caching=False, enable_tracing=False)
    readonly_context = SimpleNamespace(
        state={
            "customer_info": {"purpose": "BUY"},
            "segment_answers": {"buyer_purchase_purpose": "LIVE_LONG_TERM"},
            "playbook_output": {
                "question_code": "Q-B2",
                "answer_hint": "Bạn kỳ vọng điều gì sau khi mua?",
                "cta_hint": [
                    {"option_id": "Q-B2_A", "name": "Dòng tiền cho thuê ổn định"},
                    {"option_id": "Q-B2_B", "name": "Mua giữ dài hạn chờ tăng giá"},
                ],
            },
        }
    )

    instruction = agent.instruction_provider(readonly_context)

    assert "Mục đích đã biết" in instruction
    assert "BUY" in instruction
    assert "Q-B2" in instruction
    assert "Mua giữ dài hạn chờ tăng giá" in instruction
    assert "option_id" not in instruction


def test_playbook_guidance_instruction_provider_injects_cta_context_without_option_ids():
    agent = PlaybookGuidanceAgent(enable_exact_caching=False, enable_tracing=False)
    readonly_context = SimpleNamespace(
        state={
            "playbook_answer_guidance": "Bạn kỳ vọng điều gì sau khi mua?",
            "playbook_output": {
                "question_code": "Q-B2",
                "answer_hint": "Bạn kỳ vọng điều gì sau khi mua?",
                "cta_hint": [
                    {"option_id": "Q-B2_A", "name": "Dòng tiền cho thuê ổn định"},
                    {"option_id": "Q-B2_B", "name": "Mua giữ dài hạn chờ tăng giá"},
                ],
            },
        }
    )

    instruction = agent.instruction_provider(readonly_context)

    assert "CTA Button Context" in instruction
    assert "Dòng tiền cho thuê ổn định" in instruction
    assert "Mua giữ dài hạn chờ tăng giá" in instruction
    assert "option_id" not in instruction


def test_after_model_callback_merges_customer_info_and_stage(monkeypatch):
    agent = CustomerInfoCollectorAgent(enable_exact_caching=False, enable_tracing=False)
    callback_context = SimpleNamespace(
        state={
            "customer_info": {
                "name": "Nam",
                "phone": None,
                "email": None,
                "budget": None,
                "purpose": "BUY",
                "location": None,
                "timeline": None,
            }
        }
    )
    monkeypatch.setattr(agent._stage_detector_service, "detect_stage", lambda **_kwargs: "qualification")

    agent._after_model_callback(
        callback_context,
        _build_llm_response(
            {
                "phone": "0901234567",
                "budget": "tầm 5 tỷ",
                "name": None,
                "email": None,
                "purpose": None,
                "location": None,
                "timeline": None,
                "has_product_inquiry": True,
                "has_scheduled": False,
                "has_commit_signal": False,
            }
        ),
    )

    extraction_payload = callback_context.state[CUSTOMER_INFO_EXTRACTION_RESULT_STATE_KEY]
    assert extraction_payload == {
        "name": None,
        "phone": "0901234567",
        "email": None,
        "budget": "tầm 5 tỷ",
        "purpose": None,
        "location": None,
        "timeline": None,
        "has_product_inquiry": True,
        "has_scheduled": False,
        "has_commit_signal": False,
    }
    assert callback_context.state["customer_info"] == {
        "name": "Nam",
        "phone": "0901234567",
        "email": None,
        "budget": "tầm 5 tỷ",
        "purpose": "BUY",
        "location": None,
        "timeline": None,
    }
    assert callback_context.state["has_product_inquiry"] is True
    assert callback_context.state["has_scheduled"] is False
    assert callback_context.state["has_commit_signal"] is False
    assert callback_context.state["current_stage"] == "qualification"
    assert "segment_main" not in callback_context.state


def test_segment_signal_after_model_callback_merges_answers_and_runs_dmns(monkeypatch, caplog):
    agent = SegmentSignalDetectorAgent(enable_exact_caching=False, enable_tracing=False)
    callback_context = SimpleNamespace(
        state={
            "customer_info": {
                "name": None,
                "phone": None,
                "email": None,
                "budget": None,
                "purpose": "RENT_OUT",
                "location": None,
                "timeline": None,
            }
        }
    )
    segment_calls = []
    playbook_calls = []

    def fake_detect_segment(**kwargs):
        segment_calls.append(kwargs)
        return {"main_segment": "LANDLORD", "sub_segment": "Company Wrapper"}

    def fake_detect_playbook(**kwargs):
        playbook_calls.append(kwargs)
        return {
            "question_code": "Q-L2",
            "answer_hint": "Bạn đang quản lý danh mục thế nào?",
            "cta_hint": [{"name": "Tự quản lý"}],
        }

    monkeypatch.setattr(agent._segment_dmn_service, "detect_segment", fake_detect_segment)
    monkeypatch.setattr(agent._playbook_dmn_service, "detect_playbook", fake_detect_playbook)

    with caplog.at_level(logging.INFO, logger="src.agents.customer_info_collector_agent"):
        agent._after_model_callback(
            callback_context,
            _build_llm_response(
                {
                    "purpose": None,
                    "landlord_property_count": None,
                    "landlord_management_mode": None,
                    "landlord_rental_goal": "PORTFOLIO_CASHFLOW",
                    "owner_disposal_intent": None,
                    "owner_post_sale_plan": None,
                    "owner_disposal_timeline": None,
                    "tenant_rental_purpose": None,
                    "tenant_lease_duration": None,
                    "tenant_relocation_origin": None,
                    "buyer_purchase_purpose": None,
                    "buyer_post_purchase_expectation": None,
                    "buyer_renovation_readiness": None,
                }
            ),
        )

    assert callback_context.state[SEGMENT_SIGNAL_DETECTION_RESULT_STATE_KEY]["landlord_rental_goal"] == (
        "PORTFOLIO_CASHFLOW"
    )
    assert callback_context.state["segment_answers"] == {"landlord_rental_goal": "PORTFOLIO_CASHFLOW"}
    assert segment_calls[0]["payload"]["purpose"] == "RENT_OUT"
    assert segment_calls[0]["payload"]["landlord_rental_goal"] == "PORTFOLIO_CASHFLOW"
    assert "option_id" not in segment_calls[0]["payload"]
    assert playbook_calls[0]["payload"]["has_landlord_rental_goal"] is True
    assert callback_context.state["segment_main"] == "LANDLORD"
    assert callback_context.state["segment_sub"] == "Company Wrapper"
    assert callback_context.state["segment_status"] == "Company Wrapper"
    assert "answer_hint=Bạn đang quản lý danh mục thế nào?" in caplog.text
    assert "cta_count=1" in caplog.text
    assert "cta_options=Q-L2_A:Tự quản lý" in caplog.text


@pytest.mark.anyio
async def test_collect_message_returns_snapshot_from_runtime_session(monkeypatch):
    agent = CustomerInfoCollectorAgent(enable_exact_caching=False, enable_tracing=False)

    class FakeRuntime:
        session_service = object()

        async def run_async(self, **kwargs):
            assert kwargs["message"] == "Tôi tên Lan"
            assert kwargs["session_id"] == "session-1:customer_info_collector"
            if False:
                yield None

    async def fake_get_or_create_session(session_service, app_name, user_id, session_id):
        assert session_service is FakeRuntime.session_service
        assert app_name == "customer_info_collector_agent"
        assert user_id == "user-1"
        assert session_id == "session-1:customer_info_collector"
        return SimpleNamespace(
            state={
                "customer_info": {
                    "name": "Lan",
                    "phone": None,
                    "email": None,
                    "budget": None,
                    "purpose": None,
                    "location": None,
                    "timeline": None,
                },
                "current_stage": "awareness",
                "has_product_inquiry": False,
                "has_scheduled": False,
                "has_commit_signal": False,
            }
        )

    monkeypatch.setattr(agent, "_get_runtime", lambda: FakeRuntime())
    monkeypatch.setattr("src.agents.customer_info_collector_agent.get_or_create_session", fake_get_or_create_session)

    snapshot = await agent.collect_message(
        message="  Tôi tên Lan  ",
        user_id="user-1",
        session_id="session-1",
    )

    assert snapshot is not None
    assert snapshot.customer_info == CustomerInfo(name="Lan")
    assert snapshot.current_stage == "awareness"


@pytest.mark.anyio
async def test_collect_message_swallows_runtime_errors(monkeypatch):
    agent = CustomerInfoCollectorAgent(enable_exact_caching=False, enable_tracing=False)

    class FakeRuntime:
        session_service = object()

        async def run_async(self, **_kwargs):
            raise RuntimeError("boom")
            yield

    monkeypatch.setattr(agent, "_get_runtime", lambda: FakeRuntime())

    snapshot = await agent.collect_message(
        message="Tôi tên Nam",
        user_id="user-1",
        session_id="session-1",
    )

    assert snapshot is None
