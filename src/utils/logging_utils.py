from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any


def preview_text(value: Any, max_length: int = 160) -> str:
    if value in (None, ""):
        return "-"

    normalized = " ".join(str(value).split())
    if len(normalized) <= max_length:
        return normalized
    return f"{normalized[:max_length]}..."


def normalize_log_payload(value: Any) -> Any:
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")

    if isinstance(value, Mapping):
        return {str(key): normalize_log_payload(item) for key, item in value.items()}

    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return [normalize_log_payload(item) for item in value]

    return value


def format_json_payload(value: Any, *, indent: int = 2, max_length: int | None = None) -> str:
    if value in (None, ""):
        return "-"

    normalized = normalize_log_payload(value)
    try:
        rendered = json.dumps(
            normalized,
            ensure_ascii=False,
            indent=indent,
            sort_keys=True,
            default=str,
        )
    except Exception:
        rendered = repr(normalized)

    if max_length is not None and len(rendered) > max_length:
        return f"{rendered[:max_length]}..."
    return rendered


def summarize_payload_for_log(value: Any) -> str:
    normalized = normalize_log_payload(value)
    if not isinstance(normalized, Mapping):
        return f"payload={preview_text(normalized)}"

    rendered_fields = [f"payload_keys={summarize_mapping_keys(normalized)}"]
    for key, item in normalized.items():
        key_text = str(key)
        if isinstance(item, Mapping):
            rendered_fields.append(f"{key_text}_keys={summarize_mapping_keys(item)}")
            continue

        if isinstance(item, Sequence) and not isinstance(item, (str, bytes, bytearray)):
            rendered_fields.append(f"{key_text}_count={len(item)}")
            continue

        rendered_fields.append(f"{key_text}={preview_text(item)}")

    return " | ".join(rendered_fields)


def summarize_mapping_keys(value: Any) -> str:
    if not isinstance(value, Mapping) or not value:
        return "-"
    return ",".join(sorted(str(key) for key in value))


def summarize_filters(filters: Any) -> str:
    if hasattr(filters, "model_dump"):
        filters = filters.model_dump(mode="json")

    if not isinstance(filters, Mapping):
        return "-"

    active_keys = [str(key) for key, value in filters.items() if value is not None]
    if not active_keys:
        return "-"
    return ",".join(sorted(active_keys))


def summarize_query_plan(query_plan: Any) -> str:
    if query_plan is None:
        return "-"

    semantic_query = preview_text(getattr(query_plan, "semantic_query", None))
    filters = summarize_filters(getattr(query_plan, "filters", None))
    clarification = preview_text(getattr(query_plan, "clarification_question", None), max_length=100)
    return f"semantic_query={semantic_query} | filters={filters} | clarification={clarification}"


def summarize_process_result(process_result: Any) -> str:
    if process_result is None:
        return "-"

    semantic_resolution = getattr(process_result, "semantic_resolution", None)
    semantic_query = preview_text(getattr(semantic_resolution, "semantic_query", None))
    clarification = preview_text(getattr(semantic_resolution, "clarification_question", None), max_length=100)
    filters = summarize_filters(getattr(semantic_resolution, "filters", None))
    candidates = getattr(semantic_resolution, "candidates", None) or []

    return (
        f"semantic_query={semantic_query} | filters={filters} | "
        f"candidate_count={len(candidates)} | "
        f"clarification={clarification}"
    )


def summarize_routing_units(routing_output: Any) -> str:
    if routing_output is None:
        return "-"

    routing_units = getattr(routing_output, "routing_units", routing_output)
    if not isinstance(routing_units, Sequence) or isinstance(routing_units, (str, bytes)):
        return "-"

    rendered_units: list[str] = []
    for index, unit in enumerate(routing_units):
        primary_intent = getattr(unit, "primary_intent", None)
        interaction_mode = getattr(unit, "interaction_mode", None)
        normalized_query = getattr(unit, "normalized_user_query", None)

        primary_intent_value = getattr(primary_intent, "value", primary_intent) or "-"
        interaction_mode_value = getattr(interaction_mode, "value", interaction_mode) or "-"

        rendered_units.append(
            f"{index}:{primary_intent_value}/{interaction_mode_value}/{preview_text(normalized_query, max_length=80)}"
        )

    return "; ".join(rendered_units) if rendered_units else "-"


def summarize_unit_responses(unit_responses: Any) -> str:
    if not isinstance(unit_responses, Sequence) or isinstance(unit_responses, (str, bytes)):
        return "-"

    rendered_units: list[str] = []
    for unit in unit_responses:
        rendered_units.append(
            f"{getattr(unit, 'unit_index', '-')}:"
            f"{getattr(unit, 'agent_name', '-')}="
            f"{preview_text(getattr(unit, 'assistant_response', None), max_length=100)}"
        )

    return "; ".join(rendered_units) if rendered_units else "-"
