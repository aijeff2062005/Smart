from types import SimpleNamespace

from src.agents.agent_x import AgentX
from src.agents.callbacks.routing_callbacks import find_matching_routing_unit, should_skip_downstream_response
from src.agents.domain_parallel_agent import DomainParallelAgent
from src.agents.response_composer_agent import ResponseComposerAgent
from src.agents.structured_outputs.intent_routing_agent import (
    IntentRoutingOutput,
    IntentRoutingUnit,
    InteractionMode,
    PrimaryIntent,
)
from src.constants import (
    GENERAL_CONVERSATION_RESPONSE_STATE_KEY,
    INTENT_ROUTING_OUTPUT_STATE_KEY,
    PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY,
    RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY,
    RESPONSE_COMPOSER_MODEL_NAME,
)


def _skip_routing_output() -> IntentRoutingOutput:
    return IntentRoutingOutput(
        skip_downstream_response=True,
        routing_units=[
            IntentRoutingUnit(
                primary_intent=PrimaryIntent.GENERAL_CONVERSATION,
                interaction_mode=InteractionMode.DIRECT_ANSWER,
                normalized_user_query="Người dùng cung cấp thông tin qualification cho hồ sơ khách hàng.",
                reasoning_brief="Lượt này chỉ cung cấp thông tin cho luồng khai thác nhu cầu.",
            )
        ],
    )


def test_skip_downstream_response_hides_matching_units_from_domain_agents():
    state = {INTENT_ROUTING_OUTPUT_STATE_KEY: _skip_routing_output().model_dump(mode="json")}

    assert should_skip_downstream_response(state) is True
    assert find_matching_routing_unit(state, PrimaryIntent.GENERAL_CONVERSATION) is None


def test_domain_parallel_builds_no_unit_outputs_when_routing_skips_downstream_response():
    assert DomainParallelAgent._build_unit_outputs(_skip_routing_output()) == []


def test_response_composer_runs_for_playbook_only_guidance_when_no_units():
    composer = object.__new__(ResponseComposerAgent)
    callback_context = SimpleNamespace(
        state={
            INTENT_ROUTING_OUTPUT_STATE_KEY: _skip_routing_output().model_dump(mode="json"),
            PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY: "Anh/chị dự định mua để ở hay đầu tư ạ?",
        }
    )

    result = composer._before_agent_callback(callback_context)

    assert result is None


def test_response_composer_instruction_provider_injects_cta_context_without_option_ids():
    composer = ResponseComposerAgent(enable_exact_caching=False, enable_tracing=False)
    readonly_context = SimpleNamespace(
        state={
            INTENT_ROUTING_OUTPUT_STATE_KEY: _skip_routing_output().model_dump(mode="json"),
            PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY: "Anh/chị kỳ vọng dòng tiền hay tăng giá sau khi mua?",
            "playbook_output": {
                "cta_hint": [
                    {"option_id": "Q-B2_A", "name": "Dòng tiền cho thuê ổn định"},
                    {"option_id": "Q-B2_B", "name": "Mua giữ dài hạn chờ tăng giá"},
                ]
            },
        }
    )

    instruction = composer.instruction_provider(readonly_context)

    assert "CTA Button Context" in instruction
    assert "Dòng tiền cho thuê ổn định" in instruction
    assert "Mua giữ dài hạn chờ tăng giá" in instruction
    assert "option_id" not in instruction


def test_response_composer_returns_empty_text_when_skip_has_no_playbook_guidance():
    composer = object.__new__(ResponseComposerAgent)
    callback_context = SimpleNamespace(
        state={
            INTENT_ROUTING_OUTPUT_STATE_KEY: _skip_routing_output().model_dump(mode="json"),
            PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY: None,
        }
    )

    result = composer._before_agent_callback(callback_context)

    assert result is not None
    assert result.parts[0].text == ""
    assert callback_context.state[RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY] == ""


def test_response_composer_short_circuit_persists_single_unit_output_key():
    composer = object.__new__(ResponseComposerAgent)
    routing_unit = IntentRoutingUnit(
        primary_intent=PrimaryIntent.GENERAL_CONVERSATION,
        interaction_mode=InteractionMode.STANDALONE_QUERY,
        normalized_user_query="Xin chào",
        reasoning_brief="Greeting",
    )
    callback_context = SimpleNamespace(
        state={
            INTENT_ROUTING_OUTPUT_STATE_KEY: IntentRoutingOutput(routing_units=[routing_unit]).model_dump(mode="json"),
            GENERAL_CONVERSATION_RESPONSE_STATE_KEY: "Xin chào anh/chị.",
            PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY: None,
        }
    )

    result = composer._before_agent_callback(callback_context)

    assert result is not None
    assert result.parts[0].text == "Xin chào anh/chị."
    assert callback_context.state[RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY] == "Xin chào anh/chị."


def test_agent_x_streaming_uses_composer_for_skipped_routing_with_playbook_guidance():
    assert AgentX._resolve_streaming_authors(
        _skip_routing_output(),
        has_playbook_guidance=True,
    ) == {RESPONSE_COMPOSER_MODEL_NAME}


def test_agent_x_streaming_waits_when_skipped_routing_has_no_playbook_guidance():
    assert AgentX._resolve_streaming_authors(
        _skip_routing_output(),
        has_playbook_guidance=False,
    ) is None
