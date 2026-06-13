from difflib import SequenceMatcher
from typing import Any


def extract_event_text(event: Any) -> str | None:
    """Return the combined text parts from an ADK event when available."""
    if not event.content or not event.content.parts:
        return None

    text = "".join(
        part.text for part in event.content.parts if isinstance(getattr(part, "text", None), str) and part.text
    )
    if not text:
        return None
    return text


def is_streaming_text_event(event: Any) -> bool:
    """Return whether an ADK event should be emitted as realtime text."""
    is_final_response = getattr(event, "is_final_response", None)
    return not (callable(is_final_response) and is_final_response())


def _common_prefix_length(previous_text: str, current_text: str) -> int:
    common_prefix_length = 0
    for previous_char, current_char in zip(previous_text, current_text, strict=False):
        if previous_char != current_char:
            break
        common_prefix_length += 1
    return common_prefix_length


def compute_text_delta(previous_text: str, current_text: str) -> tuple[str, str]:
    """
    Compute the next delta to stream.

    Some runtimes emit cumulative text snapshots while others emit token deltas.
    This helper supports both styles and keeps the accumulated text in sync.
    """
    if not current_text:
        return "", previous_text

    if current_text.startswith(previous_text):
        return current_text[len(previous_text) :], current_text

    if previous_text.startswith(current_text):
        return "", previous_text

    similarity_ratio = SequenceMatcher(a=previous_text, b=current_text).ratio()
    common_prefix_length = _common_prefix_length(previous_text, current_text)

    # Some streaming runtimes occasionally resend a revised cumulative snapshot
    # after correcting earlier tokens. We cannot retract already streamed text,
    # so avoid appending the whole answer again and just replace the buffer.
    if len(current_text) >= len(previous_text) * 0.8 and (
        common_prefix_length >= max(20, min(len(previous_text), len(current_text)) // 2) or similarity_ratio >= 0.85
    ):
        return "", current_text

    return current_text, f"{previous_text}{current_text}"
