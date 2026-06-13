import json
import logging
import re
import subprocess
import sys
from collections.abc import Mapping
from datetime import UTC, datetime
from hashlib import sha1
from typing import Any
from uuid import uuid4

import chainlit as cl
from chainlit.context import ChainlitContextException, context as chainlit_context

from src.agents.agent_x import AgentX
from src.agents.baselines.session_service import get_gg_adk_session_service
from src.agents.structured_outputs.chatbot_qa import ChatbotQAResponse
from src.configs import (
    end_agentops_trace,
    get_settings,
    initialize_agentops,
    is_agentops_enabled,
    reset_observability_context,
    set_observability_context,
    shutdown_agentops,
    start_agentops_trace,
)
from src.configs.commons import TraceEndState
from src.constants import (
    BUYER_MATCHING_AGENT_APP_NAME,
    BUYER_MATCHING_QUERY_APP_NAME,
    BUYER_MATCHING_RESPONSE_APP_NAME,
    CHATBOT_QA_AGENT_APP_NAME,
    CUSTOMER_INFO_COLLECTOR_AGENT_APP_NAME,
    DOMAIN_PARALLEL_AGENT_APP_NAME,
    GENERAL_CONVERSATION_AGENT_APP_NAME,
    INTENT_ROUTING_AGENT_APP_NAME,
    INTENT_ROUTING_OUTPUT_STATE_KEY,
    MARKET_INSIGHT_AGENT_APP_NAME,
    MARKET_INSIGHT_QUERY_APP_NAME,
    MARKET_INSIGHT_RESPONSE_APP_NAME,
    OUT_OF_SCOPE_AGENT_APP_NAME,
    PROPERTY_DETAIL_AGENT_APP_NAME,
    PROPERTY_DETAIL_QUERY_APP_NAME,
    PROPERTY_DETAIL_RESPONSE_APP_NAME,
    RESPONSE_COMPOSER_AGENT_APP_NAME,
)
from src.databases import close_shared_data_clients, initialize_shared_data_clients
from src.services.customer_info_service import CustomerInfoService

logger = logging.getLogger(__name__)

EXPORT_CONVERSATION_ACTION_NAME = "export_conversation"
CONVERSATION_TURNS_SESSION_KEY = "conversation_export_turns"
CONVERSATION_STARTED_AT_SESSION_KEY = "conversation_started_at"
EXPORT_SCHEMA_VERSION = "1.0"
MESSAGE_PREVIEW_LENGTH = 240
SHOW_ADK_DEBUG_ACTION = "show_adk_debug_panel"
HIDE_ADK_DEBUG_ACTION = "hide_adk_debug_panel"
ADK_DEBUG_VISIBLE_SESSION_KEY = "adk_debug_visible"
ADK_DEBUG_SESSION_REFS_SESSION_KEY = "adk_debug_session_refs"
ADK_DEBUG_LAST_SIDEBAR_KEY_SESSION_KEY = "adk_debug_last_sidebar_key"
ADK_DEBUG_DEFAULT_VISIBLE = True

_ADK_STAGE_ORDER = (
    "routing",
    "property_querying",
    "market_querying",
    "response_generation",
)
_ADK_STAGE_LABELS = {
    "routing": "Route câu hỏi",
    "property_querying": "Truy vấn property",
    "market_querying": "Phân tích market insight",
    "response_generation": "Sinh câu trả lời",
}
_ADK_DEBUG_APP_REFS = (
    (CHATBOT_QA_AGENT_APP_NAME, "chatbot-qa-root"),
    (INTENT_ROUTING_AGENT_APP_NAME, "intent-routing"),
    (DOMAIN_PARALLEL_AGENT_APP_NAME, "domain-parallel"),
    (RESPONSE_COMPOSER_AGENT_APP_NAME, "response-composer"),
    (PROPERTY_DETAIL_AGENT_APP_NAME, "property-detail"),
    (PROPERTY_DETAIL_QUERY_APP_NAME, "property-detail-query"),
    (PROPERTY_DETAIL_RESPONSE_APP_NAME, "property-detail-response"),
    (BUYER_MATCHING_AGENT_APP_NAME, "buyer-matching"),
    (BUYER_MATCHING_QUERY_APP_NAME, "buyer-matching-query"),
    (BUYER_MATCHING_RESPONSE_APP_NAME, "buyer-matching-response"),
    (MARKET_INSIGHT_AGENT_APP_NAME, "market-insight"),
    (MARKET_INSIGHT_QUERY_APP_NAME, "market-insight-query"),
    (MARKET_INSIGHT_RESPONSE_APP_NAME, "market-insight-response"),
    (GENERAL_CONVERSATION_AGENT_APP_NAME, "general-conversation"),
    (OUT_OF_SCOPE_AGENT_APP_NAME, "out-of-scope"),
    (CUSTOMER_INFO_COLLECTOR_AGENT_APP_NAME, "customer-info-collector"),
)


def _utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _build_response_text(result: ChatbotQAResponse) -> str:
    if result.final_response and result.final_response.strip():
        return result.final_response.strip()

    return "\n\n".join(
        unit.assistant_response.strip()
        for unit in result.unit_responses
        if unit.assistant_response and unit.assistant_response.strip()
    )


def _get_attachment_thread_id() -> str:
    try:
        return chainlit_context.session.thread_id
    except ChainlitContextException:
        return "chatbot-qa-attachments"


def _build_attachment_elements(result: ChatbotQAResponse) -> list[cl.Image]:
    extra_data = result.extra_data if isinstance(result.extra_data, dict) else {}
    attachments = extra_data.get("attachments")
    if not isinstance(attachments, list):
        return []

    thread_id = _get_attachment_thread_id()
    elements: list[cl.Image] = []

    for index, attachment in enumerate(attachments):
        if not isinstance(attachment, Mapping):
            continue
        attachment_payload = dict(attachment)

        url = attachment_payload.get("url")
        if not isinstance(url, str) or not url.strip():
            continue

        file_name = attachment_payload.get("file_name")
        if not isinstance(file_name, str) or not file_name.strip():
            file_name = f"attachment-{index + 1}"

        elements.append(
            cl.Image(
                thread_id=thread_id,
                name=file_name,
                url=url,
                display="inline",
                size="medium",
            )
        )

    return elements


def _build_export_action() -> cl.Action:
    return cl.Action(
        name=EXPORT_CONVERSATION_ACTION_NAME,
        payload={},
        label="Export conversation",
        tooltip="Tải transcript và metadata của phiên chat hiện tại",
        icon="download",
    )


def _build_adk_debug_controls() -> list[cl.Action]:
    return [
        cl.Action(
            name=SHOW_ADK_DEBUG_ACTION,
            payload={},
            label="Mở debug panel",
            tooltip="Mở sidebar hiển thị state/session debug của ADK",
            icon="panel-left-open",
        ),
        cl.Action(
            name=HIDE_ADK_DEBUG_ACTION,
            payload={},
            label="Ẩn debug panel",
            tooltip="Ẩn sidebar debug để tập trung đọc nội dung trả lời",
            icon="panel-left-close",
        ),
    ]


def _build_stage_content(*, active_stage: str | None, stage_history: set[str]) -> str:
    rendered_lines = ["### Luồng xử lý", ""]
    stages_to_render: list[str] = ["routing"]
    if (
        "property_querying" in stage_history
        or active_stage == "property_querying"
        or active_stage == "response_generation"
    ):
        stages_to_render.append("property_querying")
    if "market_querying" in stage_history or active_stage == "market_querying" or active_stage == "response_generation":
        stages_to_render.append("market_querying")
    if active_stage != "routing" or "response_generation" in stage_history:
        stages_to_render.append("response_generation")

    for stage in stages_to_render:
        status = "[ ]"
        if stage == active_stage:
            status = "[>]"
        elif stage in stage_history:
            status = "[x]"
        rendered_lines.append(f"{status} {_ADK_STAGE_LABELS[stage]}")
    return "\n".join(rendered_lines)


def _normalize_stage_history(result: ChatbotQAResponse | None) -> tuple[str | None, set[str]]:
    if result is None:
        return "routing", {"routing"}

    stage_history: set[str] = {"routing"}
    active_stage = "response_generation"
    for unit in result.unit_responses:
        intent = unit.routing_unit.primary_intent.value
        if intent in {"property_detail", "buyer_matching"}:
            stage_history.add("property_querying")
        elif intent == "market_insight":
            stage_history.add("market_querying")
    stage_history.add("response_generation")
    return active_stage, stage_history


def _extract_unit_debug_payload(unit: Any) -> dict[str, Any]:
    if hasattr(unit, "model_extra") and isinstance(unit.model_extra, dict):
        raw_payload = unit.model_extra.get("debug_payload")
        if isinstance(raw_payload, dict):
            return raw_payload
    return {}


def _build_debug_content(result: ChatbotQAResponse | None) -> str:
    if result is None:
        return "### Agent routing\n\nChưa có kết quả để hiển thị."

    lines = ["### Agent routing", ""]
    for unit in result.unit_responses:
        lines.append(
            f"- Unit {unit.unit_index}: `{unit.agent_name}` | "
            f"intent=`{unit.routing_unit.primary_intent.value}` | "
            f"mode=`{unit.routing_unit.interaction_mode.value}`"
        )
        lines.append(f"  Query: `{unit.routing_unit.normalized_user_query}`")

        debug_payload = _extract_unit_debug_payload(unit)
        query_data = debug_payload.get("query_plan")
        if query_data is not None:
            lines.append("")
            lines.append(f"**Unit {unit.unit_index} query data**")
            lines.append("```json")
            lines.append(json.dumps(_safe_jsonable(query_data), ensure_ascii=False, indent=2))
            lines.append("```")

        semantic_resolution = debug_payload.get("semantic_resolution")
        if semantic_resolution is not None:
            lines.append("")
            lines.append(f"**Unit {unit.unit_index} semantic resolution**")
            lines.append("```json")
            lines.append(json.dumps(_safe_jsonable(semantic_resolution), ensure_ascii=False, indent=2))
            lines.append("```")

    if result.final_response:
        lines.extend(
            [
                "",
                "**Final response preview**",
                f"`{_preview_text(result.final_response, max_length=360)}`",
            ]
        )

    return "\n".join(lines)


def _build_adk_debug_session_refs(*, root_session_id: str, result: ChatbotQAResponse | None) -> list[dict[str, str]]:
    _ = result
    return [
        {
            "app_name": CHATBOT_QA_AGENT_APP_NAME,
            "session_id": root_session_id,
            "label": "chatbot-qa-root",
        }
    ]


def _build_all_adk_debug_session_refs(*, root_session_id: str) -> list[dict[str, str]]:
    return [
        {
            "app_name": app_name,
            "session_id": root_session_id,
            "label": label,
        }
        for app_name, label in _ADK_DEBUG_APP_REFS
    ]


def _merge_adk_debug_session_refs(
    *,
    existing_refs: list[dict[str, str]],
    new_refs: list[dict[str, str]],
) -> list[dict[str, str]]:
    merged: list[dict[str, str]] = []
    seen_pairs: set[tuple[str, str]] = set()

    for ref in [*existing_refs, *new_refs]:
        app_name = ref.get("app_name")
        session_id = ref.get("session_id")
        label = ref.get("label")
        if not isinstance(app_name, str) or not app_name:
            continue
        if not isinstance(session_id, str) or not session_id:
            continue
        if not isinstance(label, str) or not label:
            continue

        pair = (app_name, session_id)
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        merged.append({"app_name": app_name, "session_id": session_id, "label": label})

    return merged


def _serialize_adk_session(session: Any, *, label: str) -> dict[str, Any]:
    events = list(getattr(session, "events", []) or [])
    recent_authors = [str(getattr(event, "author", "unknown")) for event in events[-5:]]

    last_update_time = getattr(session, "last_update_time", None)
    if isinstance(last_update_time, (int, float)):
        last_update_iso = datetime.fromtimestamp(last_update_time, tz=UTC).isoformat()
    else:
        last_update_iso = None

    return {
        "label": label,
        "status": "ok",
        "app_name": getattr(session, "app_name", None),
        "user_id": getattr(session, "user_id", None),
        "session_id": getattr(session, "id", None),
        "event_count": len(events),
        "recent_event_authors": recent_authors,
        "state": _safe_jsonable(getattr(session, "state", {}) or {}),
        "last_update_time": last_update_iso,
    }


def _build_adk_debug_sidebar_key(*, root_session_id: str, session_snapshots: list[dict[str, Any]]) -> str:
    digest_source = {
        "root_session_id": root_session_id,
        "session_snapshots": _safe_jsonable(session_snapshots),
    }
    digest = sha1(json.dumps(digest_source, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    return f"adk-debug-{root_session_id}-{digest[:12]}"


def _build_data_collector_tracking_payload(
    *,
    root_session_id: str,
    session_snapshots: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "root_session_id": root_session_id,
        "status": "disabled",
        "reason": "customer-data-collector-disabled",
        "tracked_session_count": len(session_snapshots),
    }


async def _collect_adk_session_snapshots(*, user_id: str, session_refs: list[dict[str, str]]) -> list[dict[str, Any]]:
    session_service = get_gg_adk_session_service()
    snapshots: list[dict[str, Any]] = []
    for session_ref in session_refs:
        app_name = session_ref.get("app_name")
        session_id = session_ref.get("session_id")
        label = session_ref.get("label")
        if not isinstance(app_name, str) or not app_name:
            continue
        if not isinstance(session_id, str) or not session_id:
            continue
        if not isinstance(label, str) or not label:
            continue

        try:
            session = await session_service.get_session(
                app_name=app_name,
                user_id=user_id,
                session_id=session_id,
            )
        except Exception as exc:
            snapshots.append(
                {
                    "label": label,
                    "app_name": app_name,
                    "session_id": session_id,
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue

        if session is None:
            snapshots.append(
                {
                    "label": label,
                    "app_name": app_name,
                    "session_id": session_id,
                    "status": "missing",
                }
            )
            continue

        snapshots.append(_serialize_adk_session(session, label=label))

    return snapshots


def _build_adk_debug_sidebar_elements(
    *,
    result: ChatbotQAResponse | None,
    session_debug: dict[str, Any] | None,
    session_snapshots: list[dict[str, Any]],
    root_session_id: str,
) -> list[cl.Text]:
    active_stage, stage_history = _normalize_stage_history(result)
    stage_content = _build_stage_content(active_stage=active_stage, stage_history=stage_history)
    routing_content = _build_debug_content(result)
    session_debug_content = json.dumps(_safe_jsonable(session_debug or {}), ensure_ascii=False, indent=2)
    snapshot_content = json.dumps(_safe_jsonable(session_snapshots), ensure_ascii=False, indent=2)
    data_collector_content = json.dumps(
        _build_data_collector_tracking_payload(
            root_session_id=root_session_id,
            session_snapshots=session_snapshots,
        ),
        ensure_ascii=False,
        indent=2,
    )
    return [
        cl.Text(name="1-stage.md", display="side", content=stage_content),
        cl.Text(name="2-routing.md", display="side", content=routing_content),
        cl.Text(name="3-session-debug.json", display="side", content=session_debug_content, language="json"),
        cl.Text(name="4-agent-snapshots.json", display="side", content=snapshot_content, language="json"),
        cl.Text(name="5-data-collector.json", display="side", content=data_collector_content, language="json"),
    ]


async def _refresh_adk_debug_sidebar(
    *,
    result: ChatbotQAResponse | None,
    session_state: dict[str, Any] | None,
    current_state: dict[str, Any] | None,
) -> None:
    if not bool(cl.user_session.get(ADK_DEBUG_VISIBLE_SESSION_KEY)):
        return

    user_id: str | None = cl.user_session.get("user_id")
    root_session_id: str | None = cl.user_session.get("session_id")
    if not user_id or not root_session_id:
        return

    session_refs = list(cl.user_session.get(ADK_DEBUG_SESSION_REFS_SESSION_KEY) or [])
    if not session_refs:
        session_refs = _build_all_adk_debug_session_refs(root_session_id=root_session_id)
        cl.user_session.set(ADK_DEBUG_SESSION_REFS_SESSION_KEY, session_refs)

    session_snapshots = await _collect_adk_session_snapshots(user_id=user_id, session_refs=session_refs)
    session_debug = _build_session_debug_payload(session_state=session_state, current_state=current_state)
    sidebar_key = _build_adk_debug_sidebar_key(
        root_session_id=root_session_id,
        session_snapshots=session_snapshots,
    )
    cl.user_session.set(ADK_DEBUG_LAST_SIDEBAR_KEY_SESSION_KEY, sidebar_key)

    await cl.ElementSidebar.set_title("ADK Debug Sidebar")
    await cl.ElementSidebar.set_elements(
        _build_adk_debug_sidebar_elements(
            result=result,
            session_debug=session_debug,
            session_snapshots=session_snapshots,
            root_session_id=root_session_id,
        ),
        key=sidebar_key,
    )


def _safe_jsonable(value: Any) -> Any:
    try:
        return json.loads(json.dumps(value, ensure_ascii=False, default=str))
    except Exception:
        return str(value)


def _preview_text(value: str | None, max_length: int = MESSAGE_PREVIEW_LENGTH) -> str | None:
    if value is None:
        return None

    normalized = " ".join(str(value).split())
    if len(normalized) <= max_length:
        return normalized

    return f"{normalized[:max_length]}..."


def _get_git_revision() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=2,
        )
    except Exception:
        return None

    revision = result.stdout.strip()
    return revision or None


def _get_git_branch() -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            check=True,
            capture_output=True,
            text=True,
            timeout=2,
        )
    except Exception:
        return None

    branch_name = result.stdout.strip()
    return branch_name or None


def _build_export_source_metadata() -> dict[str, Any]:
    metadata = {
        "channel": "chainlit",
        "agent": "AgentX",
        "chainlit_version": getattr(cl, "__version__", "unknown"),
        "python_version": sys.version.split()[0],
        "tracing_enabled": True,
        "agentops_enabled": is_agentops_enabled(),
        "git_revision": _get_git_revision(),
        "git_branch": _get_git_branch(),
    }

    try:
        settings = get_settings()
        metadata["models"] = {
            "response": settings.llm.response_model_name,
            "reasoning": settings.llm.reasoning_model_name,
        }
    except Exception:
        logger.exception("Failed to resolve settings for conversation export source metadata.")

    return metadata


def _serialize_chatbot_qa_response(result: ChatbotQAResponse) -> dict[str, Any]:
    serialized_result = result.model_dump(mode="json")
    serialized_result["unit_responses"] = [
        {
            **unit_response.model_dump(mode="json"),
            "agent_name": unit_response.agent_name,
        }
        for unit_response in result.unit_responses
    ]
    return serialized_result


def _build_turn_result_summary(result_payload: dict[str, Any], response_text: str) -> dict[str, Any]:
    unit_responses = result_payload.get("unit_responses")
    if not isinstance(unit_responses, list):
        unit_responses = []

    attachments = result_payload.get("extra_data", {}).get("attachments")
    if not isinstance(attachments, list):
        attachments = []

    return {
        "unit_count": len(unit_responses),
        "agent_names": [
            item.get("agent_name")
            for item in unit_responses
            if isinstance(item, dict) and isinstance(item.get("agent_name"), str)
        ],
        "primary_intents": [
            item.get("routing_unit", {}).get("primary_intent")
            for item in unit_responses
            if isinstance(item, dict) and isinstance(item.get("routing_unit"), dict)
        ],
        "interaction_modes": [
            item.get("routing_unit", {}).get("interaction_mode")
            for item in unit_responses
            if isinstance(item, dict) and isinstance(item.get("routing_unit"), dict)
        ],
        "attachment_count": len(attachments),
        "response_length": len(response_text),
        "response_preview": _preview_text(response_text),
        "has_final_response": bool(result_payload.get("final_response")),
    }


def _build_session_debug_payload(
    *,
    session_state: dict[str, Any] | None,
    current_state: dict[str, Any] | None,
) -> dict[str, Any]:
    session_state = session_state or {}
    routing_output = session_state.get(INTENT_ROUTING_OUTPUT_STATE_KEY)
    customer_info = session_state.get(CustomerInfoService.CUSTOMER_INFO_STATE_KEY)

    return {
        "state_key_count": len(session_state),
        "state_keys": sorted(session_state.keys()),
        "routing_output": _safe_jsonable(routing_output) if routing_output else None,
        "customer_info": _safe_jsonable(customer_info) if customer_info else None,
        "current_stage": CustomerInfoService.get_current_stage_from_state(session_state),
        "collector_flags": {
            "has_product_inquiry": CustomerInfoService.normalize_bool(
                session_state.get(CustomerInfoService.HAS_PRODUCT_INQUIRY_STATE_KEY)
            ),
            "has_scheduled": CustomerInfoService.normalize_bool(
                session_state.get(CustomerInfoService.HAS_SCHEDULED_STATE_KEY)
            ),
            "has_commit_signal": CustomerInfoService.normalize_bool(
                session_state.get(CustomerInfoService.HAS_COMMIT_SIGNAL_STATE_KEY)
            ),
        },
        "current_state": _safe_jsonable(current_state or {}),
        "state_snapshot": _safe_jsonable(session_state),
    }


def _build_verification_summary(
    *,
    turns: list[dict[str, Any]],
    session_debug: dict[str, Any] | None,
) -> dict[str, Any]:
    statuses = [turn.get("status") for turn in turns if isinstance(turn.get("status"), str)]
    successful_turns = [turn for turn in turns if turn.get("status") == "success"]
    failed_turn_ids = [
        turn.get("turn_id")
        for turn in turns
        if turn.get("status") in {"error", "empty_response"} and isinstance(turn.get("turn_id"), str)
    ]
    last_turn = turns[-1] if turns else {}
    total_attachment_count = sum(
        int(turn.get("summary", {}).get("attachment_count", 0))
        for turn in successful_turns
        if isinstance(turn.get("summary"), dict)
    )
    total_unit_count = sum(
        int(turn.get("summary", {}).get("unit_count", 0))
        for turn in successful_turns
        if isinstance(turn.get("summary"), dict)
    )

    return {
        "all_turn_statuses": statuses,
        "failed_turn_ids": failed_turn_ids,
        "replay_user_messages": [
            turn.get("user_message") for turn in turns if isinstance(turn.get("user_message"), str)
        ],
        "last_user_message": last_turn.get("user_message"),
        "last_assistant_message_preview": _preview_text(last_turn.get("assistant_message")),
        "last_primary_intents": (
            last_turn.get("summary", {}).get("primary_intents") if isinstance(last_turn.get("summary"), dict) else []
        ),
        "total_attachment_count": total_attachment_count,
        "total_unit_count": total_unit_count,
        "current_stage": (session_debug or {}).get("current_stage"),
        "has_customer_info": bool((session_debug or {}).get("customer_info")),
    }


def _append_conversation_turn(turn_payload: dict[str, Any]) -> None:
    turns = list(cl.user_session.get(CONVERSATION_TURNS_SESSION_KEY) or [])
    turns.append(turn_payload)
    cl.user_session.set(CONVERSATION_TURNS_SESSION_KEY, turns)


def _sanitize_export_filename_fragment(value: str | None) -> str:
    if not value:
        return "session"

    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-")
    return sanitized or "session"


def _build_conversation_export_filename(session_id: str | None) -> str:
    safe_session_id = _sanitize_export_filename_fragment(session_id)
    return f"agentx-conversation-{safe_session_id}.json"


def _build_conversation_export_payload(
    *,
    turns: list[dict[str, Any]],
    user_id: str | None,
    session_id: str | None,
    thread_id: str,
    session_started_at: str | None,
    current_state: dict[str, Any] | None = None,
    session_debug: dict[str, Any] | None = None,
    source_metadata: dict[str, Any] | None = None,
    exported_at: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "schema_version": EXPORT_SCHEMA_VERSION,
        "exported_at": exported_at or _utc_now_iso(),
        "source": source_metadata or _build_export_source_metadata(),
        "session": {
            "thread_id": thread_id,
            "user_id": user_id,
            "session_id": session_id,
            "started_at": session_started_at,
        },
        "turn_count": len(turns),
        "turns": turns,
        "verification": _build_verification_summary(turns=turns, session_debug=session_debug),
    }

    if current_state:
        payload["current_state"] = current_state
    if session_debug:
        payload["session_debug"] = session_debug

    return payload


async def _load_latest_session_and_response_state(
    *,
    chatbot_qa_agent: AgentX | None,
    user_id: str | None,
    session_id: str | None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if chatbot_qa_agent is None or not user_id or not session_id:
        return None, None

    current_state: dict[str, Any] | None = None
    session_state: dict[str, Any] | None = None

    try:
        current_state = await chatbot_qa_agent.get_response_state(user_id=user_id, session_id=session_id)
    except Exception:
        logger.exception(
            "Failed to load response state | user_id=%s | session_id=%s",
            user_id,
            session_id,
        )

    try:
        session_state = await chatbot_qa_agent._load_session_state(user_id=user_id, session_id=session_id)
    except Exception:
        logger.exception(
            "Failed to load raw session state | user_id=%s | session_id=%s",
            user_id,
            session_id,
        )

    return current_state, session_state


async def _send_conversation_export() -> None:
    chatbot_qa_agent = cl.user_session.get("chatbot_qa_agent")
    user_id: str | None = cl.user_session.get("user_id")
    session_id: str | None = cl.user_session.get("session_id")
    session_started_at: str | None = cl.user_session.get(CONVERSATION_STARTED_AT_SESSION_KEY)
    turns = list(cl.user_session.get(CONVERSATION_TURNS_SESSION_KEY) or [])

    current_state, session_state = await _load_latest_session_and_response_state(
        chatbot_qa_agent=chatbot_qa_agent,
        user_id=user_id,
        session_id=session_id,
    )

    session_debug = _build_session_debug_payload(session_state=session_state, current_state=current_state)

    payload = _build_conversation_export_payload(
        turns=turns,
        user_id=user_id,
        session_id=session_id,
        thread_id=_get_attachment_thread_id(),
        session_started_at=session_started_at,
        current_state=current_state,
        session_debug=session_debug,
    )
    file_name = _build_conversation_export_filename(session_id)
    export_content = json.dumps(payload, ensure_ascii=False, indent=2)

    await cl.Message(
        content=(
            "File export conversation đã sẵn sàng. QA/QC có thể dùng file này để replay hội thoại, "
            "đối chiếu `session_id` và lần ngược trace/log khi cần."
        ),
        elements=[
            cl.File(
                thread_id=_get_attachment_thread_id(),
                name=file_name,
                content=export_content,
                mime="application/json",
                display="inline",
            )
        ],
        actions=[_build_export_action()],
    ).send()


@cl.on_app_startup
def on_app_startup() -> None:
    initialize_agentops()
    initialize_shared_data_clients()


@cl.on_app_shutdown
def on_app_shutdown() -> None:
    shutdown_agentops()
    close_shared_data_clients()


@cl.on_chat_start
async def on_chat_start() -> None:
    cl.user_session.set("chatbot_qa_agent", AgentX(enable_exact_caching=False, enable_tracing=True))
    cl.user_session.set("user_id", str(uuid4()))
    cl.user_session.set("session_id", str(uuid4()))
    cl.user_session.set(CONVERSATION_STARTED_AT_SESSION_KEY, _utc_now_iso())
    cl.user_session.set(CONVERSATION_TURNS_SESSION_KEY, [])
    cl.user_session.set(ADK_DEBUG_VISIBLE_SESSION_KEY, ADK_DEBUG_DEFAULT_VISIBLE)
    root_session_id: str = cl.user_session.get("session_id")
    cl.user_session.set(
        ADK_DEBUG_SESSION_REFS_SESSION_KEY,
        _build_all_adk_debug_session_refs(root_session_id=root_session_id),
    )

    await cl.Message(
        content=(
            "AgentX đã sẵn sàng.\n\n"
            "Bạn có thể trò chuyện với chatbot như bình thường để QA/QC nội dung phản hồi.\n"
            "Khi cần reproduce bug hoặc trace lại session, bấm `Export conversation` hoặc gửi lệnh `/export`."
        ),
        actions=[_build_export_action(), *_build_adk_debug_controls()],
    ).send()

    await _refresh_adk_debug_sidebar(result=None, session_state=None, current_state=None)


@cl.action_callback(EXPORT_CONVERSATION_ACTION_NAME)
async def on_export_conversation(_action: cl.Action) -> None:
    await _send_conversation_export()


@cl.action_callback(SHOW_ADK_DEBUG_ACTION)
async def on_show_adk_debug_panel(_action: cl.Action) -> None:
    cl.user_session.set(ADK_DEBUG_VISIBLE_SESSION_KEY, True)
    await _refresh_adk_debug_sidebar(result=None, session_state=None, current_state=None)
    await cl.Message(content="Đã mở debug panel ở sidebar.", actions=_build_adk_debug_controls()).send()


@cl.action_callback(HIDE_ADK_DEBUG_ACTION)
async def on_hide_adk_debug_panel(_action: cl.Action) -> None:
    cl.user_session.set(ADK_DEBUG_VISIBLE_SESSION_KEY, False)
    await cl.ElementSidebar.set_elements([], key=_utc_now_iso())
    await cl.Message(content="Đã ẩn debug panel.", actions=_build_adk_debug_controls()).send()


@cl.on_message
async def on_message(message: cl.Message) -> None:
    if message.content.strip().lower() == "/export":
        await _send_conversation_export()
        return

    chatbot_qa_agent: AgentX = cl.user_session.get("chatbot_qa_agent")
    user_id: str = cl.user_session.get("user_id")
    session_id: str = cl.user_session.get("session_id")
    request_id = str(uuid4())
    trace_name = "CHAINLIT on_message"
    trace_context = start_agentops_trace(name=trace_name, tags=["chainlit", "chat"])
    context_token = set_observability_context(
        request_id=request_id,
        trace_name=trace_name,
        channel="chainlit",
        thread_id=_get_attachment_thread_id(),
        user_id=user_id,
        session_id=session_id,
    )
    summary: dict[str, Any] = {
        "user_message_length": len(message.content),
    }
    turn_payload: dict[str, Any] = {
        "turn_id": str(uuid4()),
        "created_at": _utc_now_iso(),
        "request_id": request_id,
        "trace_name": trace_name,
        "user_message": message.content,
        "summary": summary,
    }
    trace_finalized = False
    try:
        processing_message = cl.Message(content="Đang xử lý...")
        await processing_message.send()

        response_message = cl.Message(content="")
        response_started = False
        processing_removed = False

        async def stream_to_ui(delta_text: str) -> None:
            nonlocal processing_removed, response_started
            if not delta_text:
                return

            if not response_started:
                response_started = True
                await response_message.send()

            if not processing_removed:
                await processing_message.remove()
                processing_removed = True

            await response_message.stream_token(delta_text)

        try:
            result = await chatbot_qa_agent.stream_message(
                message=message.content,
                on_text_delta=stream_to_ui,
                user_id=user_id,
                session_id=session_id,
            )
        except Exception as exc:
            error_message = f"Không gọi được AgentX.\n\nChi tiết lỗi: `{type(exc).__name__}: {exc}`"
            turn_payload["status"] = "error"
            turn_payload["assistant_message"] = error_message
            turn_payload["error"] = {
                "type": type(exc).__name__,
                "message": str(exc),
            }
            turn_payload["summary"]["response_length"] = len(error_message)
            turn_payload["summary"]["response_preview"] = _preview_text(error_message)
            _append_conversation_turn(turn_payload)
            end_agentops_trace(
                trace_context,
                end_state=TraceEndState.FAILURE,
                end_state_reason=str(exc),
            )
            trace_finalized = True
            if response_started:
                await response_message.stream_token(f"\n\n{error_message}")
                await response_message.update()
                if not processing_removed:
                    await processing_message.remove()
            else:
                processing_message.content = error_message
                processing_message.actions = _build_adk_debug_controls()
                await processing_message.update()
            current_state, session_state = await _load_latest_session_and_response_state(
                chatbot_qa_agent=chatbot_qa_agent,
                user_id=user_id,
                session_id=session_id,
            )
            await _refresh_adk_debug_sidebar(result=None, session_state=session_state, current_state=current_state)
            return

        if result is None:
            fallback_message = (
                "AgentX chưa trả về nội dung. Bạn kiểm tra lại cấu hình và các service phụ trợ rồi thử lại nhé."
            )
            turn_payload["status"] = "empty_response"
            turn_payload["assistant_message"] = fallback_message
            turn_payload["summary"]["response_length"] = len(fallback_message)
            turn_payload["summary"]["response_preview"] = _preview_text(fallback_message)
            _append_conversation_turn(turn_payload)
            end_agentops_trace(
                trace_context,
                end_state=TraceEndState.FAILURE,
                end_state_reason="Empty response returned from AgentX",
            )
            trace_finalized = True
            if response_started:
                await response_message.stream_token(f"\n\n{fallback_message}")
                await response_message.update()
                if not processing_removed:
                    await processing_message.remove()
            else:
                processing_message.content = fallback_message
                processing_message.actions = _build_adk_debug_controls()
                await processing_message.update()
            current_state, session_state = await _load_latest_session_and_response_state(
                chatbot_qa_agent=chatbot_qa_agent,
                user_id=user_id,
                session_id=session_id,
            )
            await _refresh_adk_debug_sidebar(result=None, session_state=session_state, current_state=current_state)
            return

        response_text = _build_response_text(result)
        attachment_elements = _build_attachment_elements(result)
        serialized_result = _serialize_chatbot_qa_response(result)
        turn_payload["status"] = "success"
        turn_payload["assistant_message"] = response_text
        turn_payload["result"] = serialized_result
        turn_payload["summary"].update(_build_turn_result_summary(serialized_result, response_text))
        _append_conversation_turn(turn_payload)
        end_agentops_trace(trace_context, end_state=TraceEndState.SUCCESS)
        trace_finalized = True

        if response_started:
            response_message.content = response_text
            response_message.actions = [_build_export_action(), *_build_adk_debug_controls()]
            await response_message.update()
            if attachment_elements:
                await cl.Message(content="Hình ảnh liên quan", elements=attachment_elements).send()
            current_state, session_state = await _load_latest_session_and_response_state(
                chatbot_qa_agent=chatbot_qa_agent,
                user_id=user_id,
                session_id=session_id,
            )
            await _refresh_adk_debug_sidebar(result=result, session_state=session_state, current_state=current_state)
            return

        if not processing_removed:
            await processing_message.remove()

        await cl.Message(
            content=response_text,
            elements=attachment_elements or None,
            actions=[_build_export_action(), *_build_adk_debug_controls()],
        ).send()
        current_state, session_state = await _load_latest_session_and_response_state(
            chatbot_qa_agent=chatbot_qa_agent,
            user_id=user_id,
            session_id=session_id,
        )
        await _refresh_adk_debug_sidebar(result=result, session_state=session_state, current_state=current_state)
    finally:
        if not trace_finalized:
            end_agentops_trace(
                trace_context,
                end_state=TraceEndState.INDETERMINATE,
                end_state_reason="Chainlit message flow exited unexpectedly",
            )
        reset_observability_context(context_token)
