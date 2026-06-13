"""
Centralized AgentOps observability configuration.

Provides lifecycle management for AgentOps initialization, trace management,
request-scoped observability context, and graceful shutdown.
"""

import logging
from contextvars import ContextVar, Token
from functools import wraps
from typing import Any

import agentops

from src.configs.commons import AgentOpsTag, TraceEndState
from src.configs.config import get_settings

logger = logging.getLogger(__name__)

_is_initialized = False
_observability_context: ContextVar[dict[str, str] | None] = ContextVar(
    "agentops_observability_context",
    default=None,
)


def initialize_agentops() -> None:
    """
    Initialize AgentOps SDK with project settings.

    Uses `auto_start_session=False` to support concurrent per-request traces
    in a REST server environment. Skips initialization if API key is not set.
    """
    global _is_initialized

    if _is_initialized:
        logger.debug("AgentOps already initialized, skipping.")
        return

    settings = get_settings()

    if not settings.agentops.api_key:
        logger.warning("AGENTOPS_API_KEY not set. AgentOps observability is disabled.")
        return

    agentops.init(
        api_key=settings.agentops.api_key,
        endpoint=settings.agentops.endpoint,
        app_url=settings.agentops.app_url,
        exporter_endpoint=settings.agentops.exporter_endpoint,
        default_tags=[AgentOpsTag.LITELLM, AgentOpsTag.GOOGLE_ADK],
        auto_start_session=False,
    )

    _is_initialized = True
    logger.info("AgentOps SDK initialized successfully (auto_start_session=False).")


def is_agentops_enabled() -> bool:
    """Return whether AgentOps is initialized and ready to emit telemetry."""
    return _is_initialized


def set_observability_context(**values: Any) -> Token:
    """Store request-scoped metadata for logs and AgentOps child operations."""
    current = dict(_observability_context.get() or {})
    for key, value in values.items():
        if value not in (None, ""):
            current[key] = str(value)
    return _observability_context.set(current)


def reset_observability_context(token: Token) -> None:
    """Restore the previous request-scoped observability context."""
    _observability_context.reset(token)


def get_observability_context() -> dict[str, str]:
    """Get the current request-scoped observability metadata."""
    return dict(_observability_context.get() or {})


def agentops_operation(name: str):
    """
    Runtime-safe decorator for AgentOps child operations.

    The wrapped function still executes normally when AgentOps is disabled.
    """

    def decorator(func):
        observed_func = agentops.operation(name=name)(func)

        @wraps(func)
        def wrapper(*args, **kwargs):
            if not _is_initialized:
                return func(*args, **kwargs)
            return observed_func(*args, **kwargs)

        return wrapper

    return decorator


def start_agentops_trace(
    name: str,
    tags: list[str] | None = None,
) -> Any | None:
    """
    Start a new AgentOps trace for a request or workflow.

    Args:
        name: Descriptive name for the trace (e.g., "chat_request", "admission_query").
        tags: Optional tags for categorization in the AgentOps dashboard.

    Returns:
        Trace context object to pass to `end_agentops_trace()`, or None if not initialized.
    """
    if not _is_initialized:
        return None

    try:
        trace_context = agentops.start_trace(name, tags=tags)
        logger.debug(f"Started AgentOps trace: {name}")
        return trace_context
    except Exception:
        logger.exception(f"Failed to start AgentOps trace: {name}")
        return None


def end_agentops_trace(
    trace_context: Any | None,
    end_state: TraceEndState = TraceEndState.SUCCESS,
    end_state_reason: str | None = None,
) -> None:
    """
    End an AgentOps trace.

    Args:
        trace_context: The trace context returned by `start_agentops_trace()`.
        end_state: Final state of the trace from `TraceEndState` enum.
        end_state_reason: Optional descriptive reason for the trace end state.
            Logged for debugging purposes (not sent to AgentOps SDK).
    """
    if trace_context is None:
        return

    try:
        agentops.end_trace(trace_context=trace_context, end_state=end_state.value)
        logger.debug(
            "Ended AgentOps trace with state: %s, reason: %s",
            end_state.value,
            end_state_reason,
        )
    except Exception:
        logger.exception("Failed to end AgentOps trace.")


def shutdown_agentops() -> None:
    """
    Gracefully shut down the AgentOps SDK.

    Ends all remaining active traces and flushes pending telemetry data.
    Should be called during application shutdown.
    """
    global _is_initialized

    if not _is_initialized:
        return

    try:
        agentops.end_all_sessions()
        _is_initialized = False
        logger.info("AgentOps SDK shut down gracefully.")
    except Exception:
        logger.exception("Error during AgentOps shutdown.")
