from collections.abc import Mapping
from typing import Any


class CallbackCommonUtils:
    """Shared helpers for ADK callback modules."""

    @staticmethod
    def safe_getattr(obj: Any, attr: str, default: Any = None) -> Any:
        """Read an attribute defensively for SDK objects with dynamic properties."""
        try:
            return getattr(obj, attr, default)
        except Exception:
            return default

    @staticmethod
    def extract_from_mapping(mapping: Any, *keys: str) -> Any:
        """Return the first non-empty value from a mapping-like object."""
        if not isinstance(mapping, Mapping):
            return None

        for key in keys:
            value = mapping.get(key)
            if value not in (None, ""):
                return value

        return None

    @staticmethod
    def extract_state(context: Any) -> Mapping[str, Any]:
        """Best-effort extraction of state metadata from ADK callback/tool context."""
        for attr_name in ("state", "_state", "session_state"):
            state = CallbackCommonUtils.safe_getattr(context, attr_name)
            if isinstance(state, Mapping):
                return state
        return {}

    @staticmethod
    def extract_scalar_identifier(value: Any, *keys: str) -> Any:
        """
        Best-effort extraction of a scalar identifier from SDK objects.

        Some ADK objects expose rich session/user objects where a field such as
        ``session_id`` may unexpectedly contain the whole session model. This
        helper extracts a compact identifier instead of stringifying the entire
        object graph into logs.
        """
        if value in (None, ""):
            return None

        if isinstance(value, (str, int, float, bool)):
            return value

        if isinstance(value, Mapping):
            nested = CallbackCommonUtils.extract_from_mapping(value, *keys)
            if nested not in (None, ""):
                return CallbackCommonUtils.extract_scalar_identifier(nested, *keys)
            return None

        for key in keys:
            nested = CallbackCommonUtils.safe_getattr(value, key)
            if nested not in (None, ""):
                return CallbackCommonUtils.extract_scalar_identifier(nested, *keys)

        return None
