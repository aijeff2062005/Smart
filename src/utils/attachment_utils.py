import json
from collections.abc import Mapping, Sequence
from pathlib import PurePosixPath
from typing import Any
from urllib.parse import unquote, urlparse

MAX_ATTACHMENTS_PER_RESPONSE = 5


def parse_image_urls(value: Any) -> list[str]:
    if value is None:
        return []

    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]

    text = str(value).strip()
    if not text:
        return []

    if text.startswith("{") and text.endswith("}"):
        inner = text[1:-1].strip()
        if not inner:
            return []
        return [item.strip() for item in inner.split(",") if item.strip()]

    if text.startswith("[") and text.endswith("]"):
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return [text]
        if isinstance(parsed, list):
            return [str(item).strip() for item in parsed if str(item).strip()]

    return [text]


def build_attachments(
    urls: list[str],
    *,
    max_attachments: int = MAX_ATTACHMENTS_PER_RESPONSE,
) -> list[dict[str, Any]]:
    attachments: list[dict[str, Any]] = []
    seen_urls: set[str] = set()

    for raw_url in urls:
        if len(attachments) >= max_attachments:
            break

        url = raw_url.strip()
        if not url or url in seen_urls:
            continue

        seen_urls.add(url)
        parsed_path = PurePosixPath(unquote(urlparse(url).path))
        file_name = parsed_path.name or url
        suffix = parsed_path.suffix.lstrip(".").upper()

        attachments.append(
            {
                "url": url,
                "size": 0,
                "file_name": file_name,
                "file_type": suffix,
            }
        )

    return attachments


def extract_attachment_urls_from_semantic_candidates(value: Any) -> list[str]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return []

    urls: list[str] = []
    for candidate in value:
        images = candidate.get("images") if isinstance(candidate, Mapping) else getattr(candidate, "images", None)
        if isinstance(images, list):
            urls.extend(image_url.strip() for image_url in images if isinstance(image_url, str) and image_url.strip())

    return urls
