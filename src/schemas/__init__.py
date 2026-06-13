from typing import TYPE_CHECKING, Any

__all__ = [
    "AgentXResponseStateSnapshot",
    "ChatbotQATriggerRequest",
    "ChatbotQATriggerResponse",
    "CollectorStateSnapshot",
    "CustomerInfo",
    "CustomerInfoExtractionResult",
    "CustomerInfoResponse",
    "MarketInsightProcessResult",
    "MarketInsightSemanticCandidate",
    "MarketInsightSemanticResolution",
    "PropertyDetailProcessResult",
    "PropertyDetailSemanticCandidate",
    "PropertyDetailSemanticResolution",
    "SegmentSignalExtractionResult",
    "WebhookErrorResponse",
]


if TYPE_CHECKING:
    from .customer_info import (
        AgentXResponseStateSnapshot,
        CollectorStateSnapshot,
        CustomerInfo,
        CustomerInfoExtractionResult,
        CustomerInfoResponse,
        SegmentSignalExtractionResult,
    )
    from .market_insight import (
        MarketInsightProcessResult,
        MarketInsightSemanticCandidate,
        MarketInsightSemanticResolution,
    )
    from .property_detail import (
        PropertyDetailProcessResult,
        PropertyDetailSemanticCandidate,
        PropertyDetailSemanticResolution,
    )
    from .webhook import ChatbotQATriggerRequest, ChatbotQATriggerResponse, WebhookErrorResponse


def __getattr__(name: str) -> Any:
    if name in {
        "AgentXResponseStateSnapshot",
        "CollectorStateSnapshot",
        "CustomerInfo",
        "CustomerInfoResponse",
        "CustomerInfoExtractionResult",
        "SegmentSignalExtractionResult",
    }:
        from .customer_info import (
            AgentXResponseStateSnapshot,
            CollectorStateSnapshot,
            CustomerInfo,
            CustomerInfoExtractionResult,
            CustomerInfoResponse,
            SegmentSignalExtractionResult,
        )

        return {
            "AgentXResponseStateSnapshot": AgentXResponseStateSnapshot,
            "CollectorStateSnapshot": CollectorStateSnapshot,
            "CustomerInfo": CustomerInfo,
            "CustomerInfoResponse": CustomerInfoResponse,
            "CustomerInfoExtractionResult": CustomerInfoExtractionResult,
            "SegmentSignalExtractionResult": SegmentSignalExtractionResult,
        }[name]
    if name in {
        "ChatbotQATriggerRequest",
        "ChatbotQATriggerResponse",
        "WebhookErrorResponse",
    }:
        from .webhook import ChatbotQATriggerRequest, ChatbotQATriggerResponse, WebhookErrorResponse

        return {
            "ChatbotQATriggerRequest": ChatbotQATriggerRequest,
            "ChatbotQATriggerResponse": ChatbotQATriggerResponse,
            "WebhookErrorResponse": WebhookErrorResponse,
        }[name]
    if name in {
        "MarketInsightProcessResult",
        "MarketInsightSemanticCandidate",
        "MarketInsightSemanticResolution",
    }:
        from .market_insight import (
            MarketInsightProcessResult,
            MarketInsightSemanticCandidate,
            MarketInsightSemanticResolution,
        )

        return {
            "MarketInsightProcessResult": MarketInsightProcessResult,
            "MarketInsightSemanticCandidate": MarketInsightSemanticCandidate,
            "MarketInsightSemanticResolution": MarketInsightSemanticResolution,
        }[name]
    if name in {
        "PropertyDetailSemanticCandidate",
        "PropertyDetailSemanticResolution",
        "PropertyDetailProcessResult",
    }:
        from .property_detail import (
            PropertyDetailProcessResult,
            PropertyDetailSemanticCandidate,
            PropertyDetailSemanticResolution,
        )

        return {
            "PropertyDetailProcessResult": PropertyDetailProcessResult,
            "PropertyDetailSemanticCandidate": PropertyDetailSemanticCandidate,
            "PropertyDetailSemanticResolution": PropertyDetailSemanticResolution,
        }[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
