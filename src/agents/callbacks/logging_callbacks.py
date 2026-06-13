"""
Built-in logging callbacks for BaseAgent lifecycle hooks.

These callbacks implement the observer pattern: they log information about
each step in the model/tool execution cycle but always return ``None`` so that
normal ADK flow is never interrupted.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext

from src.agents.callbacks.utils import CallbackCommonUtils
from src.configs import agentops_operation

logger = logging.getLogger(__name__)

TRACE_PREFIX = "[ADK_TRACE]"
MAX_TEXT_LENGTH = 180
MAX_PAYLOAD_LENGTH = 240


class LoggingUtils:
    """Utilities dedicated to logging callbacks."""

    IDENTIFIER_KEYS = (
        "id",
        "session_id",
        "user_id",
        "request_id",
        "trace_id",
        "name",
    )

    @staticmethod
    def truncate_text(value: Any, max_length: int = MAX_TEXT_LENGTH) -> str:
        if value is None:
            return ""

        text = str(value).replace("\n", "\\n")
        if len(text) <= max_length:
            return text

        return f"{text[:max_length]}..."

    @staticmethod
    def serialize_payload(payload: Any, max_length: int = MAX_PAYLOAD_LENGTH) -> str:
        try:
            rendered = json.dumps(payload, ensure_ascii=False, default=str, sort_keys=True)
        except Exception:
            rendered = repr(payload)

        return LoggingUtils.truncate_text(rendered, max_length=max_length)

    @staticmethod
    def extract_context_metadata(context: Any) -> dict[str, str]:
        state = CallbackCommonUtils.extract_state(context)
        metadata = {
            "agent": CallbackCommonUtils.extract_scalar_identifier(
                CallbackCommonUtils.safe_getattr(context, "agent_name")
                or CallbackCommonUtils.safe_getattr(context, "agent")
                or CallbackCommonUtils.extract_from_mapping(state, "agent_name", "agent"),
                "agent_name",
                "agent",
                "name",
                "id",
            ),
            "user_id": CallbackCommonUtils.extract_scalar_identifier(
                CallbackCommonUtils.safe_getattr(context, "user_id")
                or CallbackCommonUtils.safe_getattr(context, "user")
                or CallbackCommonUtils.extract_from_mapping(state, "user_id", "user"),
                "user_id",
                "user",
                "id",
            ),
            "session_id": CallbackCommonUtils.extract_scalar_identifier(
                CallbackCommonUtils.safe_getattr(context, "session_id")
                or CallbackCommonUtils.safe_getattr(context, "session")
                or CallbackCommonUtils.extract_from_mapping(state, "session_id", "session"),
                "session_id",
                "id",
            ),
            "invocation_id": CallbackCommonUtils.extract_scalar_identifier(
                CallbackCommonUtils.safe_getattr(context, "invocation_id")
                or CallbackCommonUtils.safe_getattr(context, "request_id")
                or CallbackCommonUtils.safe_getattr(context, "trace_id")
                or CallbackCommonUtils.extract_from_mapping(
                    state,
                    "invocation_id",
                    "request_id",
                    "trace_id",
                    "run_id",
                ),
                "invocation_id",
                "request_id",
                "trace_id",
                "run_id",
                "id",
            ),
        }

        try:
            from src.configs import get_observability_context

            observability_context = get_observability_context()
        except Exception:
            observability_context = {}

        metadata["request_id"] = observability_context.get("request_id")
        metadata["trace_name"] = observability_context.get("trace_name")

        normalized_metadata: dict[str, str] = {}
        for key, value in metadata.items():
            scalar_value = CallbackCommonUtils.extract_scalar_identifier(value, *LoggingUtils.IDENTIFIER_KEYS)
            normalized_metadata[key] = str(scalar_value) if scalar_value not in (None, "") else "-"

        return normalized_metadata

    @staticmethod
    def extract_text_parts(parts: Any) -> list[str]:
        if not isinstance(parts, Sequence) or isinstance(parts, (str, bytes)):
            return []

        texts: list[str] = []
        for part in parts:
            text = CallbackCommonUtils.safe_getattr(part, "text")
            if text:
                texts.append(str(text))
        return texts

    @staticmethod
    def extract_function_calls(parts: Any) -> list[str]:
        if not isinstance(parts, Sequence) or isinstance(parts, (str, bytes)):
            return []

        tool_calls: list[str] = []
        for part in parts:
            function_call = CallbackCommonUtils.safe_getattr(part, "function_call")
            if function_call and CallbackCommonUtils.safe_getattr(function_call, "name"):
                tool_calls.append(str(function_call.name))
        return tool_calls

    @staticmethod
    def extract_usage_metadata(llm_response: Any) -> dict[str, Any]:
        usage = CallbackCommonUtils.safe_getattr(llm_response, "usage_metadata")
        if usage is None:
            return {}

        return {
            "prompt_token_count": CallbackCommonUtils.safe_getattr(usage, "prompt_token_count"),
            "candidates_token_count": CallbackCommonUtils.safe_getattr(usage, "candidates_token_count"),
            "total_token_count": CallbackCommonUtils.safe_getattr(usage, "total_token_count"),
            "cached_content_token_count": CallbackCommonUtils.safe_getattr(usage, "cached_content_token_count"),
        }

    @staticmethod
    def sanitize_agentops_payload(payload: dict[str, Any]) -> dict[str, Any]:
        sanitized: dict[str, Any] = {}
        for key, value in payload.items():
            if value in (None, ""):
                continue

            if isinstance(value, str):
                sanitized[key] = LoggingUtils.truncate_text(value, MAX_PAYLOAD_LENGTH)
                continue

            if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
                sanitized[key] = list(value)
                continue

            sanitized[key] = value

        return sanitized


@agentops_operation(name="adk.before_model")
def _record_before_model_event(payload: dict[str, Any]) -> dict[str, Any]:
    return payload


@agentops_operation(name="adk.after_model")
def _record_after_model_event(payload: dict[str, Any]) -> dict[str, Any]:
    return payload


@agentops_operation(name="adk.before_tool")
def _record_before_tool_event(payload: dict[str, Any]) -> dict[str, Any]:
    return payload


@agentops_operation(name="adk.after_tool")
def _record_after_tool_event(payload: dict[str, Any]) -> dict[str, Any]:
    return payload


def _log_trace(event: str, context: Any, **fields: Any) -> None:
    metadata = LoggingUtils.extract_context_metadata(context)
    ordered_fields: list[tuple[str, Any]] = [
        ("event", event),
        ("agent", metadata["agent"]),
        ("user_id", metadata["user_id"]),
        ("session_id", metadata["session_id"]),
        ("invocation_id", metadata["invocation_id"]),
        ("request_id", metadata["request_id"]),
        ("trace_name", metadata["trace_name"]),
    ]

    for key, value in fields.items():
        ordered_fields.append((key, value))

    rendered_fields = []
    for key, value in ordered_fields:
        normalized = "-" if value in (None, "") else value
        rendered_fields.append(f"{key}={normalized}")

    logger.debug("%s %s", TRACE_PREFIX, " | ".join(rendered_fields))


def log_before_model(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
) -> LlmResponse | None:
    """Log the outgoing LLM request in a trace-friendly format."""
    try:
        contents = CallbackCommonUtils.safe_getattr(llm_request, "contents") or []
        last_content = contents[-1] if contents else None
        last_parts = CallbackCommonUtils.safe_getattr(last_content, "parts") or []

        text_fragments = LoggingUtils.extract_text_parts(last_parts)
        preview = LoggingUtils.truncate_text(" ".join(text_fragments), max_length=MAX_TEXT_LENGTH)

        metadata = LoggingUtils.extract_context_metadata(callback_context)
        model_name = CallbackCommonUtils.safe_getattr(llm_request, "model")

        _log_trace(
            "before_model",
            callback_context,
            model=model_name or "-",
            content_count=len(contents),
            last_part_count=len(last_parts) if isinstance(last_parts, Sequence) else 0,
            message_preview=preview or "-",
        )
        _record_before_model_event(
            LoggingUtils.sanitize_agentops_payload(
                {
                    "agent": metadata["agent"],
                    "user_id": metadata["user_id"],
                    "session_id": metadata["session_id"],
                    "invocation_id": metadata["invocation_id"],
                    "request_id": metadata["request_id"],
                    "trace_name": metadata["trace_name"],
                    "model": model_name,
                    "content_count": len(contents),
                    "last_part_count": len(last_parts) if isinstance(last_parts, Sequence) else 0,
                    "message_preview": preview,
                }
            )
        )
    except Exception as exc:
        logger.warning(
            "%s event=before_model_log_error | error=%s",
            TRACE_PREFIX,
            exc,
            exc_info=True,
        )

    return None


def log_after_model(
    callback_context: CallbackContext,
    llm_response: LlmResponse,
) -> LlmResponse | None:
    """Log the received LLM response in the same uniform format."""
    try:
        raw_content = CallbackCommonUtils.safe_getattr(llm_response, "content")
        parts = CallbackCommonUtils.safe_getattr(raw_content, "parts") or []
        metadata = LoggingUtils.extract_context_metadata(callback_context)
        model_name = CallbackCommonUtils.safe_getattr(
            llm_response, "model_version"
        ) or CallbackCommonUtils.safe_getattr(llm_response, "model")
        finish_reason = CallbackCommonUtils.safe_getattr(llm_response, "finish_reason")

        text_fragments = LoggingUtils.extract_text_parts(parts)
        response_preview = LoggingUtils.truncate_text(
            " ".join(text_fragments),
            max_length=MAX_TEXT_LENGTH,
        )
        tool_calls = LoggingUtils.extract_function_calls(parts)
        usage_metadata = LoggingUtils.extract_usage_metadata(llm_response)

        _log_trace(
            "after_model",
            callback_context,
            model=model_name or "-",
            response_part_count=len(parts) if isinstance(parts, Sequence) else 0,
            tool_call_count=len(tool_calls),
            tool_calls=",".join(tool_calls) if tool_calls else "-",
            finish_reason=finish_reason or "-",
            prompt_token_count=usage_metadata.get("prompt_token_count", "-"),
            candidates_token_count=usage_metadata.get("candidates_token_count", "-"),
            total_token_count=usage_metadata.get("total_token_count", "-"),
            response_preview=response_preview or "-",
        )
        _record_after_model_event(
            LoggingUtils.sanitize_agentops_payload(
                {
                    "agent": metadata["agent"],
                    "user_id": metadata["user_id"],
                    "session_id": metadata["session_id"],
                    "invocation_id": metadata["invocation_id"],
                    "request_id": metadata["request_id"],
                    "trace_name": metadata["trace_name"],
                    "model": model_name,
                    "response_part_count": len(parts) if isinstance(parts, Sequence) else 0,
                    "tool_call_count": len(tool_calls),
                    "tool_calls": tool_calls,
                    "finish_reason": str(finish_reason) if finish_reason else None,
                    "response_preview": response_preview,
                    **usage_metadata,
                    "error_code": CallbackCommonUtils.safe_getattr(llm_response, "error_code"),
                    "error_message": CallbackCommonUtils.safe_getattr(llm_response, "error_message"),
                }
            )
        )
    except Exception as exc:
        logger.warning(
            "%s event=after_model_log_error | error=%s",
            TRACE_PREFIX,
            exc,
            exc_info=True,
        )

    return None


def log_before_tool(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
) -> dict | None:
    """Log tool execution start with normalized context and arguments."""
    try:
        tool_name = CallbackCommonUtils.safe_getattr(tool, "name", repr(tool))
        metadata = LoggingUtils.extract_context_metadata(tool_context)

        _log_trace(
            "before_tool",
            tool_context,
            tool=tool_name,
            arg_keys=",".join(sorted(args.keys())) if args else "-",
            args_preview=LoggingUtils.serialize_payload(args),
        )
        _record_before_tool_event(
            LoggingUtils.sanitize_agentops_payload(
                {
                    "agent": metadata["agent"],
                    "user_id": metadata["user_id"],
                    "session_id": metadata["session_id"],
                    "invocation_id": metadata["invocation_id"],
                    "request_id": metadata["request_id"],
                    "trace_name": metadata["trace_name"],
                    "tool": tool_name,
                    "arg_keys": sorted(args.keys()) if args else [],
                    "args_preview": LoggingUtils.serialize_payload(args),
                }
            )
        )
    except Exception as exc:
        logger.warning(
            "%s event=before_tool_log_error | tool=%s | error=%s",
            TRACE_PREFIX,
            CallbackCommonUtils.safe_getattr(tool, "name", repr(tool)),
            exc,
            exc_info=True,
        )

    return None


def log_after_tool(
    tool: BaseTool,
    args: dict[str, Any],
    tool_context: ToolContext,
    tool_response: dict,
) -> dict | None:
    """Log tool execution result with the same trace fields as the start log."""
    try:
        tool_name = CallbackCommonUtils.safe_getattr(tool, "name", repr(tool))
        metadata = LoggingUtils.extract_context_metadata(tool_context)

        _log_trace(
            "after_tool",
            tool_context,
            tool=tool_name,
            arg_keys=",".join(sorted(args.keys())) if args else "-",
            response_type=type(tool_response).__name__,
            response_preview=LoggingUtils.serialize_payload(tool_response),
        )
        _record_after_tool_event(
            LoggingUtils.sanitize_agentops_payload(
                {
                    "agent": metadata["agent"],
                    "user_id": metadata["user_id"],
                    "session_id": metadata["session_id"],
                    "invocation_id": metadata["invocation_id"],
                    "request_id": metadata["request_id"],
                    "trace_name": metadata["trace_name"],
                    "tool": tool_name,
                    "arg_keys": sorted(args.keys()) if args else [],
                    "response_type": type(tool_response).__name__,
                    "response_preview": LoggingUtils.serialize_payload(tool_response),
                }
            )
        )
    except Exception as exc:
        logger.warning(
            "%s event=after_tool_log_error | tool=%s | error=%s",
            TRACE_PREFIX,
            CallbackCommonUtils.safe_getattr(tool, "name", repr(tool)),
            exc,
            exc_info=True,
        )

    return None
