import logging
import re
from pathlib import Path

import litellm

from src.configs.config import get_settings
from src.schemas.broker_question_classifier import (
    AuthRequiredReason,
    BrokerModule,
    BrokerQuestionClassification,
)
from src.utils.file_utils import read_markdown_file

_PROMPT_PATH = (
    Path(__file__).resolve().parents[1] / "agents" / "prompts" / "static_instructions" / "broker_question_classifier.md"
)
_SYSTEM_PROMPT = read_markdown_file(_PROMPT_PATH)

logger = logging.getLogger(__name__)

_LEAD_OR_CUSTOMER_HISTORY_PATTERNS = (
    re.compile(r"\bkhách hàng\b.*\b(danh sách|thông tin|lịch sử|nào)\b", re.IGNORECASE),
    re.compile(r"\b(ai|khách hàng)\b.*\b(quan tâm|đang quan tâm)\b", re.IGNORECASE),
)
_BROKER_INVENTORY_PATTERNS = (
    re.compile(r"\b(agent|sales|môi giới)\b.*\b(có|đang có)\b.*\b(căn|sản phẩm|inventory|rổ hàng|giỏ hàng)\b", re.IGNORECASE),
    re.compile(r"\b(rổ hàng|giỏ hàng|inventory|hàng tồn kho)\b", re.IGNORECASE),
)
_DETAILED_VALUATION_PATTERNS = (
    re.compile(r"\b(định giá|giá bao nhiêu|ước giá)\b", re.IGNORECASE),
    re.compile(r"\b(đường|phường|quận|huyện|thành phố|tp\.?)\b", re.IGNORECASE),
)


def _normalize_question_text(question: str) -> str:
    return question.strip()


def _is_obviously_blocked_customer_group_2(question: str) -> bool:
    normalized = _normalize_question_text(question)
    if not normalized:
        return False

    if any(pattern.search(normalized) for pattern in _LEAD_OR_CUSTOMER_HISTORY_PATTERNS):
        return True
    if any(pattern.search(normalized) for pattern in _BROKER_INVENTORY_PATTERNS):
        return True
    if all(pattern.search(normalized) for pattern in _DETAILED_VALUATION_PATTERNS):
        return True
    return False


def _apply_access_policy_post_processing(
    question: str,
    result: BrokerQuestionClassification,
) -> BrokerQuestionClassification:
    normalized_question = _normalize_question_text(question)

    auth_required = bool(result.auth_required) or result.module != BrokerModule.OTHERS
    if result.auth_required:
        auth_required_reason = result.auth_required_reason
    else:
        auth_required_reason = AuthRequiredReason.BROKER_MODULE if result.module != BrokerModule.OTHERS else AuthRequiredReason.NONE

    if not auth_required and _is_obviously_blocked_customer_group_2(normalized_question):
        auth_required = True
        auth_required_reason = AuthRequiredReason.CUSTOMER_GROUP_2

    return result.model_copy(
        update={
            "auth_required": auth_required,
            "auth_required_reason": auth_required_reason,
        }
    )


def _build_customer_group_2_fallback(question: str) -> BrokerQuestionClassification | None:
    if not _is_obviously_blocked_customer_group_2(question):
        return None

    return BrokerQuestionClassification(
        module=BrokerModule.OTHERS,
        confidence="medium",
        reasoning="Câu hỏi thuộc nhóm dữ liệu nhạy cảm nên cần đăng nhập.",
        auth_required=True,
        auth_required_reason=AuthRequiredReason.CUSTOMER_GROUP_2,
    )


async def classify_broker_question(
    question: str,
) -> BrokerQuestionClassification | None:
    """
    Classify a broker question into one of the 6 broker modules (or OTHERS).
    Returns None when the LLM call fails or the output cannot be parsed.
    """
    if not question or not question.strip():
        return None

    settings = get_settings()
    model_name = settings.llm.get_model_name("broker_question_classifier")

    if not model_name or not model_name.strip():
        logger.warning("Broker question classifier model is not configured.")
        return None

    try:
        response = await litellm.acompletion(
            model=model_name.strip(),
            api_base=settings.llm.base_url,
            api_key=settings.llm.api_key,
            custom_llm_provider="openai",
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": f'Input: "{question.strip()}"'},
            ],
            num_retries=2,
            response_format=BrokerQuestionClassification,
            temperature=0.0,
        )
    except Exception as exc:
        logger.exception("Broker question classification request failed: %s", exc)
        return _build_customer_group_2_fallback(question)

    content = response.choices[0].message.content
    if not content:
        return _build_customer_group_2_fallback(question)

    try:
        parsed = BrokerQuestionClassification.model_validate_json(content)
        return _apply_access_policy_post_processing(question, parsed)
    except Exception as exc:
        logger.exception("Failed to parse broker question classification output: %s", exc)
        return _build_customer_group_2_fallback(question)


async def is_broker_module_question(question: str) -> bool:
    """
    Return True if the question maps to one of the 6 broker modules,
    False if it is OTHERS or the classification fails.
    """
    result = await classify_broker_question(question)
    if result is None:
        return False
    return result.module != BrokerModule.OTHERS
