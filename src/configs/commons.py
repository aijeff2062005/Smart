from enum import StrEnum


class Role(StrEnum):
    USER = "user"
    SYSTEM = "system"


class TraceEndState(StrEnum):
    """End states for AgentOps traces and sessions."""

    SUCCESS = "Success"
    FAILURE = "Failure"
    INDETERMINATE = "Indeterminate"
    SHUTDOWN = "Shutdown"


class AgentOpsTag:
    """Constants for AgentOps default tags."""

    LITELLM = "litellm"
    GOOGLE_ADK = "google-adk"
    HTTP_REQUEST = "http-request"
