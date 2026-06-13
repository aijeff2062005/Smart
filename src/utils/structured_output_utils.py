import json
from typing import Any, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def _extract_json_code_block(raw_output: str) -> str | None:
    fence_start = raw_output.find("```")
    while fence_start != -1:
        line_end = raw_output.find("\n", fence_start)
        if line_end == -1:
            return None
        fence_end = raw_output.find("```", line_end + 1)
        if fence_end == -1:
            return None
        candidate = raw_output[line_end + 1 : fence_end].strip()
        if candidate:
            return candidate
        fence_start = raw_output.find("```", fence_end + 3)
    return None


def _extract_balanced_json(raw_output: str) -> str | None:
    start_index = None
    opening = ""
    closing = ""

    for index, char in enumerate(raw_output):
        if char in "{[":
            start_index = index
            opening = char
            closing = "}" if char == "{" else "]"
            break

    if start_index is None:
        return None

    depth = 0
    in_string = False
    escaped = False

    for index in range(start_index, len(raw_output)):
        char = raw_output[index]

        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
            continue
        if char == opening:
            depth += 1
            continue
        if char == closing:
            depth -= 1
            if depth == 0:
                return raw_output[start_index : index + 1]

    return None


def _load_json_candidates(raw_output: str) -> list[Any]:
    candidates = [raw_output.strip()]

    code_block = _extract_json_code_block(raw_output)
    if code_block:
        candidates.append(code_block)

    balanced = _extract_balanced_json(raw_output)
    if balanced:
        candidates.append(balanced)

    loaded_payloads: list[Any] = []
    seen_candidates: set[str] = set()
    for candidate in candidates:
        normalized = candidate.strip()
        if not normalized or normalized in seen_candidates:
            continue
        seen_candidates.add(normalized)
        try:
            loaded_payloads.append(json.loads(normalized))
        except json.JSONDecodeError:
            continue
    return loaded_payloads


def _unwrap_payload(payload: Any, output_key: str | None) -> Any:
    if output_key and isinstance(payload, dict) and output_key in payload:
        return payload[output_key]
    return payload


def parse_structured_output[T: BaseModel](
    *,
    raw_output: str,
    schema_model: type[T],
    output_key: str | None = None,
) -> T:
    last_error: Exception | None = None
    for payload in _load_json_candidates(raw_output):
        try:
            return schema_model.model_validate(_unwrap_payload(payload, output_key))
        except Exception as exc:
            last_error = exc

    if last_error is not None:
        raise last_error

    return schema_model.model_validate_json(raw_output)
