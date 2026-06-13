from datetime import datetime
from types import MappingProxyType
from zoneinfo import ZoneInfo

from src.agents.prompt_utils import (
    RUNTIME_TIME_CONTEXT_PLACEHOLDER,
    STRUCTURED_OUTPUT_SCHEMA_PLACEHOLDER,
    build_agent_template_context,
    build_instruction_template_context,
    build_runtime_context_block,
    build_state_toon_instruction_provider,
    build_static_instruction_template_context,
    build_structured_output_prompt_section,
    encode_payload_to_toon,
)
from src.agents.structured_outputs.intent_routing_agent import IntentRoutingOutput


def test_build_structured_output_prompt_section_includes_schema_and_output_key():
    section = build_structured_output_prompt_section(IntentRoutingOutput, output_key="intent_routing")

    assert "Structured output contract:" in section
    assert "`IntentRoutingOutput`" in section
    assert "`intent_routing`" in section
    assert '"routing_units"' in section


def test_runtime_context_block_includes_exact_time_fields():
    now = datetime(2026, 4, 1, 9, 30, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))

    block = build_runtime_context_block(now=now)

    assert "current_local_datetime: 2026-04-01T09:30:00+07:00" in block
    assert "current_timezone: Asia/Ho_Chi_Minh" in block
    assert "current_utc_datetime: 2026-04-01T02:30:00+00:00" in block
    assert "current_local_date: 2026-04-01" in block


def test_build_agent_template_context_includes_runtime_and_schema_entries():
    context = build_agent_template_context(
        schema_model=IntentRoutingOutput,
        output_key="intent_routing",
    )

    runtime_context = context[RUNTIME_TIME_CONTEXT_PLACEHOLDER]
    schema_context = context[STRUCTURED_OUTPUT_SCHEMA_PLACEHOLDER]

    assert callable(runtime_context)
    assert callable(schema_context)
    assert "Runtime time context:" in runtime_context()
    assert "Structured output contract:" in schema_context()
    assert "`intent_routing`" in schema_context()


def test_build_static_instruction_template_context_only_includes_schema_entry():
    context = build_static_instruction_template_context(
        schema_model=IntentRoutingOutput,
        output_key="intent_routing",
    )

    assert RUNTIME_TIME_CONTEXT_PLACEHOLDER not in context
    assert callable(context[STRUCTURED_OUTPUT_SCHEMA_PLACEHOLDER])


def test_build_instruction_template_context_can_limit_to_runtime_context_only():
    context = build_instruction_template_context(include_runtime_time_context=True)

    assert STRUCTURED_OUTPUT_SCHEMA_PLACEHOLDER not in context
    assert callable(context[RUNTIME_TIME_CONTEXT_PLACEHOLDER])


def test_template_context_can_fill_prompt_placeholders():
    context = build_agent_template_context(
        schema_model=IntentRoutingOutput,
        output_key="intent_routing",
    )
    prompt_template = "{{RUNTIME_TIME_CONTEXT}}\n\n{{STRUCTURED_OUTPUT_SCHEMA}}"
    rendered_prompt = prompt_template
    for key, value in context.items():
        rendered_prompt = rendered_prompt.replace(key, value() if callable(value) else value)

    assert RUNTIME_TIME_CONTEXT_PLACEHOLDER not in rendered_prompt
    assert STRUCTURED_OUTPUT_SCHEMA_PLACEHOLDER not in rendered_prompt
    assert "Runtime time context:" in rendered_prompt
    assert "Structured output contract:" in rendered_prompt


def test_encode_payload_to_toon_compacts_simple_json_like_payload():
    encoded = encode_payload_to_toon({"name": "Ada", "age": 30})

    assert "name: Ada" in encoded
    assert "age: 30" in encoded
    assert "{" not in encoded


def test_encode_payload_to_toon_supports_custom_delimiter_options():
    encoded = encode_payload_to_toon(
        {"items": [{"id": 1, "name": "Ada"}, {"id": 2, "name": "Bob"}]},
        options={"delimiter": "\t"},
    )

    assert "items[2\t]{id\tname}:" in encoded
    assert "1\tAda" in encoded
    assert "2\tBob" in encoded


def test_build_state_toon_instruction_provider_renders_toon_payload():
    class FakeReadonlyContext:
        def __init__(self) -> None:
            self.state = MappingProxyType({"payload": {"name": "Ada", "age": 30}})

    provider = build_state_toon_instruction_provider(
        "Payload:\n{payload?}",
        payload_extractors={"{payload?}": "payload"},
    )

    rendered = provider(FakeReadonlyContext())

    assert rendered.startswith("Payload:\n")
    assert "name: Ada" in rendered
    assert "age: 30" in rendered


def test_build_state_toon_instruction_provider_can_apply_per_placeholder_toon_options():
    class FakeReadonlyContext:
        def __init__(self) -> None:
            self.state = MappingProxyType({"payload": {"items": [{"id": 1, "name": "Ada"}]}})

    provider = build_state_toon_instruction_provider(
        "Payload:\n{payload?}",
        payload_extractors={"{payload?}": "payload"},
        toon_options_by_placeholder={"{payload?}": {"delimiter": "\t"}},
    )

    rendered = provider(FakeReadonlyContext())

    assert rendered.startswith("Payload:\n")
    assert "items[1\t]{id\tname}:" in rendered
    assert "1\tAda" in rendered
