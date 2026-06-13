import hashlib
import json
import logging
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse

from src.agents.callbacks.utils import CallbackCommonUtils
from src.utils.redis_utils import RedisUtils

logger = logging.getLogger(__name__)


class ExactCachingUtils:
    """Utilities dedicated to exact caching callbacks."""

    CACHE_KEY_STATE_FIELD = "cache_key"
    CACHE_TTL_SECONDS = 86400

    @staticmethod
    def short_cache_key(cache_key: str) -> str:
        if not cache_key:
            return "-"
        return cache_key[:12]

    @staticmethod
    def serialize_response(response: LlmResponse) -> str:
        try:
            return response.model_dump_json()
        except Exception as exc:
            logger.warning("Failed to serialize response for caching: %s", exc)
            return ""

    @staticmethod
    def deserialize_response(cached_str: str) -> LlmResponse | None:
        try:
            if isinstance(cached_str, bytes):
                cached_str = cached_str.decode("utf-8")

            return LlmResponse.model_validate_json(cached_str)
        except Exception as exc:
            logger.warning("Failed to deserialize cached response: %s", exc)
            return None

    @staticmethod
    def normalize_input(input_message: str) -> str:
        if not input_message:
            return ""
        return " ".join(input_message.strip().lower().split())

    @staticmethod
    def normalize_context(context: Any) -> Any:
        try:
            return json.loads(json.dumps(context, sort_keys=True, default=str))
        except Exception:
            return str(context)

    @staticmethod
    def extract_request_text(request: LlmRequest) -> str:
        try:
            contents = CallbackCommonUtils.safe_getattr(request, "contents", [])
            if not contents:
                return ""

            last_content = contents[-1]
            parts = CallbackCommonUtils.safe_getattr(last_content, "parts", [])
            texts = []
            for part in parts:
                text = CallbackCommonUtils.safe_getattr(part, "text", None)
                if text:
                    texts.append(text)

            return " ".join(texts)
        except Exception:
            return ""

    @staticmethod
    def build_cache_payload(request: LlmRequest, context: CallbackContext) -> dict[str, Any]:
        input_message = ExactCachingUtils.extract_request_text(request)
        return {
            "agent_name": CallbackCommonUtils.safe_getattr(context, "agent_name", ""),
            "instruction": CallbackCommonUtils.safe_getattr(context, "instruction", ""),
            "input_message": ExactCachingUtils.normalize_input(input_message),
            "model_name": CallbackCommonUtils.safe_getattr(request, "model_name", ""),
            "temperature": CallbackCommonUtils.safe_getattr(request, "temperature", 0.0),
        }

    @staticmethod
    def hash_payload(payload: dict[str, Any]) -> str:
        payload_json = json.dumps(
            payload,
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        )
        return hashlib.sha256(payload_json.encode("utf-8")).hexdigest()

    @staticmethod
    def generate_cache_key(request: LlmRequest, context: CallbackContext) -> str:
        payload = ExactCachingUtils.build_cache_payload(request, context)
        cache_hash = ExactCachingUtils.hash_payload(payload)
        logger.debug(
            "Generated cache key | agent=%s | digest=%s",
            CallbackCommonUtils.safe_getattr(context, "agent_name", "-"),
            ExactCachingUtils.short_cache_key(cache_hash),
        )
        return cache_hash


def exact_cache_lookup(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
) -> LlmResponse | None:
    """Lookup Redis cache before calling the LLM."""
    cache_key = ExactCachingUtils.generate_cache_key(llm_request, callback_context)
    callback_context.state[ExactCachingUtils.CACHE_KEY_STATE_FIELD] = cache_key
    cached_response_str = RedisUtils.get_cache(cache_key)

    if cached_response_str:
        logger.debug("Cache HIT | key=%s", ExactCachingUtils.short_cache_key(cache_key))
        cached_response = ExactCachingUtils.deserialize_response(cached_response_str)

        if cached_response:
            setattr(callback_context, "skip_model", True)
            return cached_response

        logger.warning("Cached value exists but failed to deserialize.")
    else:
        logger.debug("Cache MISS | key=%s", ExactCachingUtils.short_cache_key(cache_key))

    return None


def exact_cache_store(
    callback_context: CallbackContext,
    llm_response: LlmResponse,
) -> None:
    """Store completed LLM response in Redis."""
    if getattr(llm_response, "partial", False):
        return

    cache_key = callback_context.state.get(ExactCachingUtils.CACHE_KEY_STATE_FIELD)
    if not cache_key:
        logger.warning("Cache key missing in context.state.")
        return

    serialized_response = ExactCachingUtils.serialize_response(llm_response)
    if not serialized_response:
        logger.warning("Serialization failed, skipping cache.")
        return

    try:
        RedisUtils.set_cache(
            cache_key,
            serialized_response,
            ttl=ExactCachingUtils.CACHE_TTL_SECONDS,
        )
        logger.debug("Response cached | key=%s", ExactCachingUtils.short_cache_key(cache_key))
    except Exception as exc:
        logger.warning("Failed to store response in cache: %s", exc)
