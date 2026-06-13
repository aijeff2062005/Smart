import logging
from collections.abc import Mapping
from typing import Any

from src.agents.callbacks.routing_callbacks import load_intent_routing_output
from src.agents.structured_outputs.chatbot_qa import ChatbotQAUnitResponse
from src.agents.structured_outputs.intent_routing_agent import PrimaryIntent
from src.constants import (
    BUYER_MATCHING_ATTACHMENTS_STATE_KEY,
    BUYER_MATCHING_PROCESS_RESULT_STATE_KEY,
    BUYER_MATCHING_QUERY_PLAN_STATE_KEY,
    BUYER_MATCHING_RESPONSE_STATE_KEY,
    GENERAL_CONVERSATION_RESPONSE_STATE_KEY,
    LEASING_SUPPORTER_OUTPUT_STATE_KEY,
    LEASING_SUPPORTER_RESPONSE_STATE_KEY,
    MARKET_INSIGHT_PROCESS_RESULT_STATE_KEY,
    MARKET_INSIGHT_QUERY_PLAN_STATE_KEY,
    MARKET_INSIGHT_RESPONSE_STATE_KEY,
    OUT_OF_SCOPE_RESPONSE_STATE_KEY,
    PROPERTY_DETAIL_ATTACHMENTS_STATE_KEY,
    PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY,
    PROPERTY_DETAIL_QUERY_PLAN_STATE_KEY,
    PROPERTY_DETAIL_RESPONSE_STATE_KEY,
    RENTING_MATCHING_PROCESS_RESULT_STATE_KEY,
    RENTING_MATCHING_QUERY_PLAN_STATE_KEY,
    RENTING_MATCHING_RESPONSE_STATE_KEY,
    SELLING_SUPPORTER_OUTPUT_STATE_KEY,
    SELLING_SUPPORTER_RESPONSE_STATE_KEY,
)
from src.utils.attachment_utils import build_attachments, extract_attachment_urls_from_semantic_candidates

logger = logging.getLogger(__name__)

_RESPONSE_ATTACHMENTS_PAIRS: tuple[tuple[str, str], ...] = (
    (PROPERTY_DETAIL_RESPONSE_STATE_KEY, PROPERTY_DETAIL_ATTACHMENTS_STATE_KEY),
    (BUYER_MATCHING_RESPONSE_STATE_KEY, BUYER_MATCHING_ATTACHMENTS_STATE_KEY),
)


def resolve_response_state_key(primary_intent: PrimaryIntent) -> str | None:
    match primary_intent:
        case PrimaryIntent.BUYER_MATCHING:
            return BUYER_MATCHING_RESPONSE_STATE_KEY
        case PrimaryIntent.RENTING_MATCHING:
            return RENTING_MATCHING_RESPONSE_STATE_KEY
        case PrimaryIntent.PROPERTY_DETAIL:
            return PROPERTY_DETAIL_RESPONSE_STATE_KEY
        case PrimaryIntent.MARKET_INSIGHT:
            return MARKET_INSIGHT_RESPONSE_STATE_KEY
        case PrimaryIntent.GENERAL_CONVERSATION:
            return GENERAL_CONVERSATION_RESPONSE_STATE_KEY
        case PrimaryIntent.OUT_OF_SCOPE:
            return OUT_OF_SCOPE_RESPONSE_STATE_KEY
        case PrimaryIntent.SELLING_SUPPORTER:
            return SELLING_SUPPORTER_RESPONSE_STATE_KEY
        case PrimaryIntent.LEASING_SUPPORTER:
            return LEASING_SUPPORTER_RESPONSE_STATE_KEY
        case _:
            return None


def resolve_process_result_state_key(primary_intent: PrimaryIntent) -> str | None:
    match primary_intent:
        case PrimaryIntent.BUYER_MATCHING:
            return BUYER_MATCHING_PROCESS_RESULT_STATE_KEY
        case PrimaryIntent.RENTING_MATCHING:
            return RENTING_MATCHING_PROCESS_RESULT_STATE_KEY
        case PrimaryIntent.PROPERTY_DETAIL:
            return PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY
        case PrimaryIntent.MARKET_INSIGHT:
            return MARKET_INSIGHT_PROCESS_RESULT_STATE_KEY
        case _:
            return None


def resolve_query_plan_state_key(primary_intent: PrimaryIntent) -> str | None:
    match primary_intent:
        case PrimaryIntent.BUYER_MATCHING:
            return BUYER_MATCHING_QUERY_PLAN_STATE_KEY
        case PrimaryIntent.RENTING_MATCHING:
            return RENTING_MATCHING_QUERY_PLAN_STATE_KEY
        case PrimaryIntent.PROPERTY_DETAIL:
            return PROPERTY_DETAIL_QUERY_PLAN_STATE_KEY
        case PrimaryIntent.MARKET_INSIGHT:
            return MARKET_INSIGHT_QUERY_PLAN_STATE_KEY
        case PrimaryIntent.SELLING_SUPPORTER:
            return SELLING_SUPPORTER_OUTPUT_STATE_KEY
        case PrimaryIntent.LEASING_SUPPORTER:
            return LEASING_SUPPORTER_OUTPUT_STATE_KEY
        case _:
            return None


def resolve_attachments_state_key(primary_intent: PrimaryIntent) -> str | None:
    match primary_intent:
        case PrimaryIntent.BUYER_MATCHING:
            return BUYER_MATCHING_ATTACHMENTS_STATE_KEY
        case PrimaryIntent.PROPERTY_DETAIL:
            return PROPERTY_DETAIL_ATTACHMENTS_STATE_KEY
        case _:
            return None


def _extract_attachment_urls_from_process_result(process_result_payload: Any) -> list[str]:
    if not isinstance(process_result_payload, Mapping):
        return []

    semantic_resolution = process_result_payload.get("semantic_resolution")
    if not isinstance(semantic_resolution, Mapping):
        return []
    return extract_attachment_urls_from_semantic_candidates(semantic_resolution.get("candidates"))


def _normalize_attachments_payload(attachments_payload: Any) -> list[dict[str, Any]]:
    if not isinstance(attachments_payload, list):
        return []

    urls = [
        attachment.get("url", "").strip()
        for attachment in attachments_payload
        if isinstance(attachment, Mapping) and isinstance(attachment.get("url"), str) and attachment.get("url").strip()
    ]
    return build_attachments(urls)


def _extract_attachment_urls_from_normalized_payload(attachments_payload: Any) -> list[str]:
    attachments = _normalize_attachments_payload(attachments_payload)
    return [
        attachment.get("url", "").strip()
        for attachment in attachments
        if isinstance(attachment, Mapping) and isinstance(attachment.get("url"), str) and attachment.get("url").strip()
    ]


def _has_text_response(state: Mapping[str, Any], response_state_key: str) -> bool:
    response_value = state.get(response_state_key)
    return isinstance(response_value, str) and bool(response_value.strip())


def build_unit_extra_data_from_state(
    state: Mapping[str, Any],
    *,
    primary_intent: PrimaryIntent,
) -> dict[str, Any]:
    extra_data: dict[str, Any] = {}
    attachment_urls: list[str] = []
    attachments_state_key = resolve_attachments_state_key(primary_intent)
    if attachments_state_key is not None:
        attachment_urls.extend(_extract_attachment_urls_from_normalized_payload(state.get(attachments_state_key)))

    process_result_state_key = resolve_process_result_state_key(primary_intent)
    if process_result_state_key is None:
        attachments = build_attachments(attachment_urls)
        if attachments:
            extra_data["attachments"] = attachments
        return extra_data

    process_result_payload = state.get(process_result_state_key)
    if primary_intent in {PrimaryIntent.PROPERTY_DETAIL, PrimaryIntent.BUYER_MATCHING, PrimaryIntent.RENTING_MATCHING}:
        from src.agents.callbacks.conversation_memory import (
            SELECTION_REFERENCE_MAP_EXTRA_DATA_KEY,
            build_selection_reference_map,
        )

        selection_reference_map = build_selection_reference_map(process_result_payload)
        if selection_reference_map:
            extra_data[SELECTION_REFERENCE_MAP_EXTRA_DATA_KEY] = selection_reference_map

    attachment_urls.extend(_extract_attachment_urls_from_process_result(process_result_payload))
    attachments = build_attachments(attachment_urls)
    if attachments:
        extra_data["attachments"] = attachments

    return extra_data


def build_response_extra_data_from_state(state: Mapping[str, Any]) -> dict[str, Any]:
    response_extra_data: dict[str, Any] = {}

    raw_extra_data = state.get("extra_data")
    if isinstance(raw_extra_data, Mapping):
        buttons = raw_extra_data.get("buttons")
        if isinstance(buttons, list):
            response_extra_data["buttons"] = buttons

    attachment_urls: list[str] = []
    for response_state_key, attachments_state_key in _RESPONSE_ATTACHMENTS_PAIRS:
        if not _has_text_response(state, response_state_key):
            continue
        attachment_urls.extend(_extract_attachment_urls_from_normalized_payload(state.get(attachments_state_key)))

    routing_output = load_intent_routing_output(state)
    if routing_output is not None and not routing_output.skip_downstream_response:
        for routing_unit in routing_output.routing_units:
            attachments = build_unit_extra_data_from_state(
                state,
                primary_intent=routing_unit.primary_intent,
            ).get("attachments")
            if not isinstance(attachments, list):
                continue

            attachment_urls.extend(
                attachment.get("url", "").strip()
                for attachment in attachments
                if isinstance(attachment, Mapping)
                and isinstance(attachment.get("url"), str)
                and attachment.get("url").strip()
            )

    aggregated_attachments = build_attachments(attachment_urls)
    if aggregated_attachments:
        response_extra_data["attachments"] = aggregated_attachments

    logger.info(
        "Built response extra_data | has_intent_routing=%s | has_property_detail_response=%s | "
        "property_detail_attachment_count=%s | has_buyer_matching_response=%s | buyer_matching_attachment_count=%s | "
        "final_attachment_count=%s",
        routing_output is not None,
        _has_text_response(state, PROPERTY_DETAIL_RESPONSE_STATE_KEY),
        len(_normalize_attachments_payload(state.get(PROPERTY_DETAIL_ATTACHMENTS_STATE_KEY))),
        _has_text_response(state, BUYER_MATCHING_RESPONSE_STATE_KEY),
        len(_normalize_attachments_payload(state.get(BUYER_MATCHING_ATTACHMENTS_STATE_KEY))),
        len(aggregated_attachments),
    )

    return response_extra_data


def build_unit_responses_from_state(state: Mapping[str, Any]) -> list[ChatbotQAUnitResponse]:
    routing_output = load_intent_routing_output(state)
    if routing_output is None or routing_output.skip_downstream_response:
        return []

    unit_responses: list[ChatbotQAUnitResponse] = []
    seen_intents: set[str] = set()
    for unit_index, routing_unit in enumerate(routing_output.routing_units):
        intent_value = routing_unit.primary_intent.value
        if intent_value in seen_intents:
            logger.warning(
                "Skipping duplicate routing unit for intent `%s` while building unit responses.",
                intent_value,
            )
            continue
        seen_intents.add(intent_value)

        response_state_key = resolve_response_state_key(routing_unit.primary_intent)
        if response_state_key is None:
            continue
        assistant_response = state.get(response_state_key)
        if not isinstance(assistant_response, str) or not assistant_response.strip():
            continue

        unit_responses.append(
            ChatbotQAUnitResponse(
                unit_index=unit_index,
                routing_unit=routing_unit,
                assistant_response=assistant_response.strip(),
            )
        )

    return unit_responses
