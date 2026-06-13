import json
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, cast

from google.adk.agents.readonly_context import ReadonlyContext
from pydantic import BaseModel

logger = logging.getLogger(__name__)

RUNTIME_TIME_CONTEXT_PLACEHOLDER = "{{RUNTIME_TIME_CONTEXT}}"
STRUCTURED_OUTPUT_SCHEMA_PLACEHOLDER = "{{STRUCTURED_OUTPUT_SCHEMA}}"
TemplateContextValue = str | Callable[[], str]
toon_encode: Callable[[Any, Any], str] | None

try:
    from toon import encode as _toon_encode

    toon_encode = _toon_encode
except ImportError:  # pragma: no cover - covered indirectly in runtime fallback.
    toon_encode = None


def build_runtime_context_block(now: datetime | None = None) -> str:
    source_now = now or datetime.now().astimezone()
    local_now = source_now.astimezone()
    utc_now = local_now.astimezone(UTC)
    timezone_name = (
        getattr(source_now.tzinfo, "key", None)
        or getattr(local_now.tzinfo, "key", None)
        or local_now.tzname()
        or str(local_now.tzinfo)
    )

    return """Runtime time context:
- current_local_datetime: {local_datetime}
- current_timezone: {timezone_name}
- current_utc_datetime: {utc_datetime}
- current_local_date: {local_date}
- current_local_day_of_week: {day_of_week}

Use this time context whenever you interpret relative references such as hôm nay, hôm qua, ngày mai, tuần này, tháng này, quý này, or năm nay.""".format(
        local_datetime=local_now.isoformat(),
        timezone_name=timezone_name,
        utc_datetime=utc_now.isoformat(),
        local_date=local_now.date().isoformat(),
        day_of_week=local_now.strftime("%A"),
    )


def _resolve_schema_ref(node: dict[str, Any], root_schema: dict[str, Any]) -> dict[str, Any]:
    ref = node.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return node

    resolved: Any = root_schema
    for part in ref[2:].split("/"):
        resolved = resolved[part]

    if isinstance(resolved, dict):
        return resolved
    return node


def _summarize_schema_type(node: dict[str, Any], root_schema: dict[str, Any]) -> str:
    resolved_node = _resolve_schema_ref(node, root_schema)

    enum_values = resolved_node.get("enum")
    if isinstance(enum_values, list) and enum_values:
        rendered_values = ", ".join(f"`{value}`" for value in enum_values)
        return f"enum [{rendered_values}]"

    node_type = resolved_node.get("type")
    if node_type == "array":
        item_node = _resolve_schema_ref(resolved_node.get("items", {}), root_schema)
        item_type = item_node.get("type")
        label = "array of objects" if item_type == "object" else f"array of {item_type or 'values'}"
        if resolved_node.get("minItems", 0) >= 1:
            label = f"non-empty {label}"
        return label
    if node_type == "object":
        return "object"
    if isinstance(node_type, str):
        return node_type
    return "value"


def _append_compact_schema_lines(
    lines: list[str],
    *,
    node: dict[str, Any],
    root_schema: dict[str, Any],
    indent_level: int = 0,
) -> None:
    resolved_node = _resolve_schema_ref(node, root_schema)
    properties = resolved_node.get("properties")
    if not isinstance(properties, dict):
        return

    required_fields = set(resolved_node.get("required") or [])
    indent = "  " * indent_level

    for field_name, field_node in properties.items():
        resolved_field_node = _resolve_schema_ref(field_node, root_schema)
        requirement = "required" if field_name in required_fields else "optional"
        type_summary = _summarize_schema_type(resolved_field_node, root_schema)
        lines.append(f'{indent}- "{field_name}": {requirement} {type_summary}')

        if resolved_field_node.get("type") == "object":
            _append_compact_schema_lines(
                lines,
                node=resolved_field_node,
                root_schema=root_schema,
                indent_level=indent_level + 1,
            )
            continue

        if resolved_field_node.get("type") == "array":
            item_node = _resolve_schema_ref(resolved_field_node.get("items", {}), root_schema)
            if item_node.get("type") == "object":
                lines.append(f"{indent}  - item fields:")
                _append_compact_schema_lines(
                    lines,
                    node=item_node,
                    root_schema=root_schema,
                    indent_level=indent_level + 2,
                )


def build_structured_output_prompt_section(
    schema_model: type[BaseModel],
    output_key: str | None = None,
) -> str:
    schema = schema_model.model_json_schema()

    lines = [
        "Structured output contract:",
        "- Return exactly one valid JSON object.",
        "- Do not wrap the JSON in markdown fences.",
        "- Do not add commentary before or after the JSON.",
        f"- The JSON must validate against the `{schema_model.__name__}` contract below.",
        "- Treat optional fields as sparse: use `null` for weak or missing evidence instead of filling every available slot.",
        "- Never guess values, defaults, or extra constraints just because the schema exposes those fields.",
        "- Required fields and allowed values:",
    ]
    _append_compact_schema_lines(lines, node=schema, root_schema=schema)

    if output_key:
        lines.extend(
            [
                "",
                f"- If runtime tooling wraps the payload under `{output_key}`, the inner value must still match the schema exactly.",
                f"- Prefer returning the schema payload directly without adding your own wrapper keys beyond `{output_key}`.",
            ]
        )

    return "\n".join(lines)


def build_static_instruction_template_context(
    *,
    schema_model: type[BaseModel] | None = None,
    output_key: str | None = None,
) -> dict[str, TemplateContextValue]:
    context: dict[str, TemplateContextValue] = {
        STRUCTURED_OUTPUT_SCHEMA_PLACEHOLDER: "",
    }
    if schema_model is not None:
        context[STRUCTURED_OUTPUT_SCHEMA_PLACEHOLDER] = lambda: build_structured_output_prompt_section(
            schema_model,
            output_key=output_key,
        )
    return context


def build_instruction_template_context(
    *,
    include_runtime_time_context: bool = False,
) -> dict[str, TemplateContextValue]:
    if not include_runtime_time_context:
        return {}

    return {
        RUNTIME_TIME_CONTEXT_PLACEHOLDER: build_runtime_context_block,
    }


def build_agent_template_context(
    *,
    schema_model: type[BaseModel] | None = None,
    output_key: str | None = None,
) -> dict[str, TemplateContextValue]:
    context = build_instruction_template_context(include_runtime_time_context=True)
    context.update(
        build_static_instruction_template_context(
            schema_model=schema_model,
            output_key=output_key,
        )
    )
    return context


def _normalize_json_like_payload(value: Any) -> Any:
    if value is None or isinstance(value, str | int | float | bool):
        return value
    if hasattr(value, "model_dump"):
        return _normalize_json_like_payload(value.model_dump(mode="json"))
    if isinstance(value, dict):
        return {str(key): _normalize_json_like_payload(item) for key, item in value.items()}
    if isinstance(value, list | tuple | set):
        return [_normalize_json_like_payload(item) for item in value]
    return str(value)


def encode_payload_to_toon(value: Any, options: dict[str, Any] | None = None) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()

    normalized_payload = _normalize_json_like_payload(value)
    if toon_encode is None:
        logger.warning("python-toon is unavailable; falling back to compact JSON for instruction payload encoding.")
        return json.dumps(
            normalized_payload,
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        )

    return toon_encode(normalized_payload, cast(Any, options))


def build_state_toon_instruction_provider(
    template: str,
    *,
    payload_extractors: dict[str, str | Callable[[dict[str, Any]], Any]],
    toon_options_by_placeholder: dict[str, dict[str, Any]] | None = None,
) -> Callable[[ReadonlyContext], str]:
    def provider(readonly_context: ReadonlyContext) -> str:
        rendered_instruction = template
        state = dict(readonly_context.state)
        options_by_placeholder = toon_options_by_placeholder or {}

        for placeholder, extractor in payload_extractors.items():
            if isinstance(extractor, str):
                payload = state.get(extractor)
            else:
                payload = extractor(state)
            rendered_instruction = rendered_instruction.replace(
                placeholder,
                encode_payload_to_toon(payload, options=options_by_placeholder.get(placeholder)),
            )

        return rendered_instruction

    return provider
