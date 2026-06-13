import json
import logging
from collections.abc import Mapping
from typing import Any

from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from src.agents.structured_outputs.intent_routing_agent import IntentRoutingOutput, IntentRoutingUnit, PrimaryIntent
from src.constants import INTENT_ROUTING_OUTPUT_STATE_KEY

logger = logging.getLogger(__name__)


def build_text_content(text: str) -> types.Content:
    return types.Content(
        role="model",
        parts=[types.Part.from_text(text=text)],
    )


def build_json_content(payload: Mapping[str, Any]) -> types.Content:
    return build_text_content(json.dumps(payload, ensure_ascii=False))


def build_text_response(text: str) -> LlmResponse:
    return LlmResponse(
        content=build_text_content(text),
        partial=False,
        turn_complete=True,
    )


def build_json_response(payload: Mapping[str, Any]) -> LlmResponse:
    return build_text_response(json.dumps(payload, ensure_ascii=False))


def has_intent_routing_output(state: Mapping[str, Any] | Any) -> bool:
    return INTENT_ROUTING_OUTPUT_STATE_KEY in state and state.get(INTENT_ROUTING_OUTPUT_STATE_KEY) not in (None, "")


def load_intent_routing_output(state: Mapping[str, Any] | Any) -> IntentRoutingOutput | None:
    payload = state.get(INTENT_ROUTING_OUTPUT_STATE_KEY)
    if payload in (None, ""):
        return None
    if isinstance(payload, IntentRoutingOutput):
        return payload
    if isinstance(payload, Mapping):
        try:
            return IntentRoutingOutput.model_validate(payload)
        except Exception:
            logger.exception("Failed to parse intent routing output from session state.")
            return None
    return None


def should_skip_downstream_response(state: Mapping[str, Any] | Any) -> bool:
    routing_output = load_intent_routing_output(state)
    return bool(routing_output and routing_output.skip_downstream_response)


def find_matching_routing_unit(
    state: Mapping[str, Any] | Any,
    expected_intent: PrimaryIntent,
) -> IntentRoutingUnit | None:
    routing_output = load_intent_routing_output(state)
    if routing_output is None:
        return None
    if routing_output.skip_downstream_response:
        return None

    for routing_unit in routing_output.routing_units:
        if routing_unit.primary_intent == expected_intent:
            return routing_unit

    return None


def apply_normalized_query(llm_request: LlmRequest, routing_unit: IntentRoutingUnit) -> None:
    normalized_query = routing_unit.normalized_user_query.strip()
    if not normalized_query:
        return

    for content in reversed(llm_request.contents):
        if getattr(content, "role", None) != "user":
            continue
        raw_parts = getattr(content, "parts", None)
        if not isinstance(raw_parts, list) or not raw_parts:
            continue

        text_parts = [part for part in raw_parts if getattr(part, "text", None) is not None]
        if len(text_parts) != len(raw_parts):
            continue

        content.parts = [types.Part.from_text(text=normalized_query)]
        return

    llm_request.contents.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=normalized_query)],
        )
    )
