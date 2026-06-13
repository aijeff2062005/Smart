import json
import logging
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import BaseModel, Field

from src.agents.callbacks.logging_callbacks import LoggingUtils
from src.agents.callbacks.orchestration_state import (
    build_unit_extra_data_from_state,
    resolve_attachments_state_key,
    resolve_process_result_state_key,
    resolve_query_plan_state_key,
)
from src.agents.structured_outputs.chatbot_qa import ChatbotQAUnitResponse
from src.agents.structured_outputs.intent_routing_agent import (
    IntentRoutingUnit,
    InteractionMode,
    PrimaryIntent,
)
from src.constants import CONVERSATION_UNIT_MEMORY_STATE_KEY

logger = logging.getLogger(__name__)

_QUERY_MEMORY_REUSE_STATE_KEYS = {
    PrimaryIntent.PROPERTY_DETAIL: "_property_detail_query_memory_reuse",
    PrimaryIntent.BUYER_MATCHING: "_buyer_matching_query_memory_reuse",
    PrimaryIntent.RENTING_MATCHING: "_renting_matching_query_memory_reuse",
    PrimaryIntent.SELLING_SUPPORTER: "_selling_supporter_memory_reuse",
    PrimaryIntent.LEASING_SUPPORTER: "_leasing_supporter_memory_reuse",
    PrimaryIntent.MARKET_INSIGHT: "_market_insight_query_memory_reuse",
}
_REFERENCE_SUPPORTED_INTENTS = (
    PrimaryIntent.PROPERTY_DETAIL,
    PrimaryIntent.BUYER_MATCHING,
    PrimaryIntent.RENTING_MATCHING,
)
SELECTION_REFERENCE_MAP_EXTRA_DATA_KEY = "selection_reference_map"
_DEFAULT_DIRECT_ANSWER_REUSE_MAX_AGE = timedelta(hours=2)
_DIRECT_ANSWER_REUSE_MAX_AGE_BY_INTENT = {
    PrimaryIntent.PROPERTY_DETAIL: timedelta(hours=2),
    PrimaryIntent.BUYER_MATCHING: timedelta(hours=2),
    PrimaryIntent.RENTING_MATCHING: timedelta(hours=2),
    PrimaryIntent.MARKET_INSIGHT: timedelta(hours=6),
}
_LISTING_REFERENCE_MAX_AGE = timedelta(hours=12)


class ConversationUnitSnapshot(BaseModel):
    primary_intent: PrimaryIntent
    routing_unit: IntentRoutingUnit
    normalized_user_query: str
    query_plan: dict[str, Any] | None = None
    process_result: dict[str, Any] | None = None
    assistant_response: str | None = None
    extra_data: dict[str, Any] = Field(default_factory=dict)
    updated_at: str


class ConversationUnitMemoryState(BaseModel):
    snapshots: dict[str, ConversationUnitSnapshot] = Field(default_factory=dict)

    def get_snapshot(self, primary_intent: PrimaryIntent) -> ConversationUnitSnapshot | None:
        return self.snapshots.get(primary_intent.value)

    def set_snapshot(self, snapshot: ConversationUnitSnapshot) -> None:
        self.snapshots[snapshot.primary_intent.value] = snapshot


class ResolvedUnitExecutionInputs(BaseModel):
    snapshot: ConversationUnitSnapshot | None = None
    should_skip_query: bool = False
    query_plan: dict[str, Any] | None = None
    process_result: dict[str, Any] | None = None
    assistant_response: str | None = None
    extra_data: dict[str, Any] = Field(default_factory=dict)

    @property
    def has_snapshot(self) -> bool:
        return self.snapshot is not None


def _extract_clarification_question(payload: Any) -> str | None:
    if not isinstance(payload, Mapping):
        return None

    direct_question = payload.get("clarification_question")
    if isinstance(direct_question, str) and direct_question.strip():
        return direct_question.strip()

    semantic_resolution = payload.get("semantic_resolution")
    if isinstance(semantic_resolution, Mapping):
        nested_question = semantic_resolution.get("clarification_question")
        if isinstance(nested_question, str) and nested_question.strip():
            return nested_question.strip()

    return None


def _snapshot_has_pending_clarification(snapshot: ConversationUnitSnapshot) -> bool:
    return bool(
        _extract_clarification_question(snapshot.query_plan) or _extract_clarification_question(snapshot.process_result)
    )


def _normalize_json_payload(payload: Any) -> Any:
    if payload is None:
        return None
    if isinstance(payload, BaseModel):
        return payload.model_dump(mode="json")
    try:
        return json.loads(json.dumps(payload, ensure_ascii=False, default=str))
    except Exception:
        return payload


def _normalize_reference_payload(payload: Any) -> dict[str, Any] | None:
    if not isinstance(payload, Mapping):
        return None

    listing_id = payload.get("reference_listing_id", payload.get("listing_id"))

    if listing_id is None:
        return None

    normalized_listing_id = str(listing_id).strip()
    if not normalized_listing_id:
        return None

    normalized_payload: dict[str, Any] = {
        "reference_listing_id": normalized_listing_id,
    }
    candidate = payload.get("candidate")
    if isinstance(candidate, Mapping):
        normalized_payload["candidate"] = _normalize_json_payload(candidate)
    return normalized_payload


def _build_candidate_reference(candidate_payload: Any, *, include_candidate: bool = True) -> dict[str, Any] | None:
    if not isinstance(candidate_payload, Mapping):
        return None

    return _normalize_reference_payload(
        {
            "listing_id": candidate_payload.get("id"),
            "candidate": candidate_payload if include_candidate else None,
        }
    )


def _extract_semantic_candidates(process_result_payload: Any) -> list[dict[str, Any]]:
    if not isinstance(process_result_payload, Mapping):
        return []

    semantic_resolution = process_result_payload.get("semantic_resolution")
    if not isinstance(semantic_resolution, Mapping):
        return []

    candidates = semantic_resolution.get("candidates")
    if not isinstance(candidates, list):
        return []
    return [candidate for candidate in candidates if isinstance(candidate, Mapping)]


def build_selection_reference_map(process_result_payload: Any) -> dict[str, Any]:
    by_ordinal: dict[str, dict[str, Any]] = {}
    for index, candidate_payload in enumerate(_extract_semantic_candidates(process_result_payload), start=1):
        reference = _build_candidate_reference(candidate_payload)
        if reference is None:
            continue
        by_ordinal[str(index)] = reference

    if not by_ordinal:
        return {}

    default_reference = None
    if len(by_ordinal) == 1:
        default_reference = next(iter(by_ordinal.values()))

    return {
        "by_ordinal": by_ordinal,
        "default_reference": default_reference,
    }


def _get_selection_reference_map(snapshot: ConversationUnitSnapshot) -> dict[str, Any]:
    extra_data = snapshot.extra_data if isinstance(snapshot.extra_data, Mapping) else {}
    stored_map = extra_data.get(SELECTION_REFERENCE_MAP_EXTRA_DATA_KEY)
    if isinstance(stored_map, Mapping):
        normalized_map = _normalize_json_payload(stored_map)
        if isinstance(normalized_map, dict) and normalized_map.get("by_ordinal"):
            return _normalize_selection_reference_map(normalized_map)

    return build_selection_reference_map(snapshot.process_result)


def _normalize_selection_reference_map(selection_map: Mapping[str, Any]) -> dict[str, Any]:
    normalized_by_ordinal: dict[str, Any] = {}
    by_ordinal = selection_map.get("by_ordinal")
    if isinstance(by_ordinal, Mapping):
        for ordinal, reference_payload in by_ordinal.items():
            normalized_reference = _normalize_reference_payload(reference_payload)
            if normalized_reference is not None:
                normalized_by_ordinal[str(ordinal)] = normalized_reference

    normalized_default_reference = None
    default_reference = selection_map.get("default_reference")
    if isinstance(default_reference, Mapping):
        normalized_default_reference = _normalize_reference_payload(default_reference)

    return {
        "by_ordinal": normalized_by_ordinal,
        "default_reference": normalized_default_reference,
    }


def _snapshot_sort_key(
    snapshot: ConversationUnitSnapshot,
    *,
    preferred_intent: PrimaryIntent | None,
) -> tuple[float, int]:
    priority = 0 if preferred_intent is not None and snapshot.primary_intent == preferred_intent else 1
    parsed_updated_at = _parse_snapshot_updated_at(snapshot)
    if parsed_updated_at is None:
        updated_at_ts = float("-inf")
    else:
        updated_at_ts = parsed_updated_at.timestamp()
    return -updated_at_ts, priority


def _parse_snapshot_updated_at(snapshot: ConversationUnitSnapshot) -> datetime | None:
    try:
        updated_at = datetime.fromisoformat(snapshot.updated_at)
    except (TypeError, ValueError):
        return None
    if updated_at.tzinfo is None:
        return updated_at.replace(tzinfo=UTC)
    return updated_at


def _snapshot_is_fresh(
    snapshot: ConversationUnitSnapshot,
    *,
    max_age: timedelta,
    now: datetime | None = None,
) -> bool:
    snapshot_updated_at = _parse_snapshot_updated_at(snapshot)
    if snapshot_updated_at is None:
        return False

    resolved_now = now or datetime.now(UTC)
    return resolved_now - snapshot_updated_at <= max_age


def _is_grounded_process_result(
    process_result: Any,
    *,
    primary_intent: PrimaryIntent,
) -> bool:
    if not isinstance(process_result, Mapping):
        return False

    semantic_resolution = process_result.get("semantic_resolution")
    if not isinstance(semantic_resolution, Mapping):
        return False

    candidates = semantic_resolution.get("candidates")
    if not isinstance(candidates, list):
        return False

    if primary_intent in _REFERENCE_SUPPORTED_INTENTS:
        return any(isinstance(candidate, Mapping) for candidate in candidates)
    return len(candidates) > 0


def find_candidate_for_listing_reference(
    state: Mapping[str, Any] | Any,
    *,
    listing_id: str,
    preferred_intent: PrimaryIntent | None = None,
) -> dict[str, Any] | None:
    normalized_listing_id = str(listing_id).strip()
    if not normalized_listing_id:
        return None

    memory_state = load_conversation_unit_memory(state)
    candidate_snapshots: list[ConversationUnitSnapshot] = []
    for primary_intent in _REFERENCE_SUPPORTED_INTENTS:
        snapshot = memory_state.get_snapshot(primary_intent)
        if snapshot is not None and _snapshot_is_fresh(snapshot, max_age=_LISTING_REFERENCE_MAX_AGE):
            candidate_snapshots.append(snapshot)

    candidate_snapshots.sort(key=lambda snapshot: _snapshot_sort_key(snapshot, preferred_intent=preferred_intent))

    for snapshot in candidate_snapshots:
        for candidate_payload in _extract_semantic_candidates(snapshot.process_result):
            reference = _build_candidate_reference(candidate_payload)
            if reference is None:
                continue
            if reference["reference_listing_id"] == normalized_listing_id:
                return _normalize_json_payload(candidate_payload)
    return None


def build_listing_reference_query_context(
    state: Mapping[str, Any] | Any,
    *,
    primary_intent: PrimaryIntent,
) -> dict[str, Any]:
    memory_state = load_conversation_unit_memory(state)
    candidate_snapshots: list[ConversationUnitSnapshot] = []
    for intent in _REFERENCE_SUPPORTED_INTENTS:
        snapshot = memory_state.get_snapshot(intent)
        if snapshot is None:
            continue
        if not _snapshot_is_fresh(snapshot, max_age=_LISTING_REFERENCE_MAX_AGE):
            continue
        if not _extract_semantic_candidates(snapshot.process_result):
            continue
        candidate_snapshots.append(snapshot)

    candidate_snapshots.sort(key=lambda snapshot: _snapshot_sort_key(snapshot, preferred_intent=primary_intent))

    contexts: list[dict[str, Any]] = []
    for snapshot in candidate_snapshots[:2]:
        selection_map = _get_selection_reference_map(snapshot)
        contexts.append(
            {
                "primary_intent": snapshot.primary_intent.value,
                "updated_at": snapshot.updated_at,
                "normalized_user_query": snapshot.normalized_user_query,
                "selection_reference_map": selection_map,
                "candidates": _extract_semantic_candidates(snapshot.process_result),
            }
        )

    return {"shortlist_contexts": contexts}


def load_conversation_unit_memory(state: Mapping[str, Any] | Any) -> ConversationUnitMemoryState:
    payload = state.get(CONVERSATION_UNIT_MEMORY_STATE_KEY)
    if not payload:
        return ConversationUnitMemoryState()
    if isinstance(payload, ConversationUnitMemoryState):
        return payload
    if isinstance(payload, Mapping):
        try:
            return ConversationUnitMemoryState.model_validate(payload)
        except Exception:
            logger.exception("Failed to parse conversation unit memory from session state.")
    return ConversationUnitMemoryState()


def build_updated_conversation_unit_memory(
    state: Mapping[str, Any],
    unit_responses: list[ChatbotQAUnitResponse],
) -> ConversationUnitMemoryState:
    memory_state = load_conversation_unit_memory(state)

    for unit_response in unit_responses:
        assistant_response = unit_response.assistant_response.strip()
        if not assistant_response:
            continue

        primary_intent = unit_response.routing_unit.primary_intent
        query_plan_state_key = resolve_query_plan_state_key(primary_intent)
        process_result_state_key = resolve_process_result_state_key(primary_intent)

        snapshot = ConversationUnitSnapshot(
            primary_intent=primary_intent,
            routing_unit=unit_response.routing_unit,
            normalized_user_query=unit_response.routing_unit.normalized_user_query,
            query_plan=(
                _normalize_json_payload(state.get(query_plan_state_key)) if query_plan_state_key is not None else None
            ),
            process_result=(
                _normalize_json_payload(state.get(process_result_state_key))
                if process_result_state_key is not None
                else None
            ),
            assistant_response=assistant_response,
            extra_data=build_unit_extra_data_from_state(state, primary_intent=primary_intent),
            updated_at=datetime.now(UTC).isoformat(),
        )
        memory_state.set_snapshot(snapshot)

    return memory_state


def resolve_unit_execution_inputs(
    routing_unit: IntentRoutingUnit,
    state: Mapping[str, Any] | Any,
) -> ResolvedUnitExecutionInputs:
    memory_state = load_conversation_unit_memory(state)
    snapshot = memory_state.get_snapshot(routing_unit.primary_intent)
    if snapshot is None:
        return ResolvedUnitExecutionInputs()

    interaction_mode = routing_unit.interaction_mode
    if interaction_mode not in {
        InteractionMode.CONTEXTUAL_FOLLOWUP,
        InteractionMode.DIRECT_ANSWER,
    }:
        return ResolvedUnitExecutionInputs(snapshot=snapshot)

    process_result = _normalize_json_payload(snapshot.process_result)
    query_plan = _normalize_json_payload(snapshot.query_plan)
    assistant_response = (snapshot.assistant_response or "").strip() or None
    extra_data = _normalize_json_payload(snapshot.extra_data) or {}

    if interaction_mode == InteractionMode.CONTEXTUAL_FOLLOWUP:
        return ResolvedUnitExecutionInputs(snapshot=snapshot)

    should_skip_query = (
        interaction_mode == InteractionMode.DIRECT_ANSWER
        and process_result is not None
        and not _snapshot_has_pending_clarification(snapshot)
        and _snapshot_is_fresh(
            snapshot,
            max_age=_DIRECT_ANSWER_REUSE_MAX_AGE_BY_INTENT.get(
                routing_unit.primary_intent,
                _DEFAULT_DIRECT_ANSWER_REUSE_MAX_AGE,
            ),
        )
        and _is_grounded_process_result(
            process_result,
            primary_intent=routing_unit.primary_intent,
        )
    )

    return ResolvedUnitExecutionInputs(
        snapshot=snapshot,
        should_skip_query=should_skip_query,
        query_plan=query_plan if should_skip_query and isinstance(query_plan, dict) else None,
        process_result=process_result if should_skip_query and isinstance(process_result, dict) else None,
        assistant_response=assistant_response,
        extra_data=extra_data if isinstance(extra_data, dict) else {},
    )


def apply_execution_inputs_to_state(
    state: dict[str, Any] | Any,
    *,
    primary_intent: PrimaryIntent,
    execution_inputs: ResolvedUnitExecutionInputs,
) -> None:
    query_plan_state_key = resolve_query_plan_state_key(primary_intent)
    if query_plan_state_key is not None and execution_inputs.query_plan is not None:
        state[query_plan_state_key] = _normalize_json_payload(execution_inputs.query_plan)

    process_result_state_key = resolve_process_result_state_key(primary_intent)
    if process_result_state_key is not None and execution_inputs.process_result is not None:
        state[process_result_state_key] = _normalize_json_payload(execution_inputs.process_result)

    attachments_state_key = resolve_attachments_state_key(primary_intent)
    attachments = execution_inputs.extra_data.get("attachments")
    if attachments_state_key is not None and isinstance(attachments, list):
        state[attachments_state_key] = _normalize_json_payload(attachments)


def get_query_memory_reuse_state_key(primary_intent: PrimaryIntent) -> str | None:
    return _QUERY_MEMORY_REUSE_STATE_KEYS.get(primary_intent)


def set_query_memory_reuse_flag(
    state: dict[str, Any] | Any,
    primary_intent: PrimaryIntent,
    enabled: bool,
) -> None:
    reuse_state_key = get_query_memory_reuse_state_key(primary_intent)
    if reuse_state_key is None:
        return
    state[reuse_state_key] = bool(enabled)


def consume_query_memory_reuse_flag(state: Any, primary_intent: PrimaryIntent) -> bool:
    reuse_state_key = get_query_memory_reuse_state_key(primary_intent)
    if reuse_state_key is None:
        return False

    reuse_flag = bool(getattr(state, "get", lambda *_args, **_kwargs: False)(reuse_state_key, False))
    if reuse_flag:
        state[reuse_state_key] = False
    return reuse_flag


def log_unit_memory_resolution(
    context: Any,
    *,
    routing_unit: IntentRoutingUnit,
    execution_inputs: ResolvedUnitExecutionInputs,
    stage: str,
) -> None:
    metadata = LoggingUtils.extract_context_metadata(context)
    logger.info(
        (
            "Conversation memory resolution | stage=%s | user_id=%s | session_id=%s | intent=%s | "
            "interaction_mode=%s | has_snapshot=%s | reused_process_result=%s | "
            "reused_assistant_response=%s | skip_query=%s"
        ),
        stage,
        metadata.get("user_id"),
        metadata.get("session_id"),
        routing_unit.primary_intent.value,
        routing_unit.interaction_mode.value,
        execution_inputs.has_snapshot,
        execution_inputs.process_result is not None,
        bool(execution_inputs.assistant_response),
        execution_inputs.should_skip_query,
    )
