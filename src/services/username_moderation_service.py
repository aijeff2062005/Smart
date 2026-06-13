from pathlib import Path

import litellm

from src.configs.config import get_settings
from src.schemas.username_moderation import ModerationResponse
from src.utils.file_utils import read_markdown_file

_PROMPT_PATH = (
    Path(__file__).resolve().parents[1] / "agents" / "prompts" / "static_instructions" / "username_moderation.md"
)
_MODERATION_SYSTEM_PROMPT = read_markdown_file(_PROMPT_PATH)


async def moderate_username_service(username: str) -> ModerationResponse:
    prompt = f'Input: "{username}"'
    settings = get_settings()
    model_name = settings.llm.get_model_name("username_moderation")

    if not model_name or not model_name.strip():
        raise ValueError("LLM username moderation model is not configured.")

    response = await litellm.acompletion(
        model=model_name.strip(),
        api_base=settings.llm.base_url,
        api_key=settings.llm.api_key,
        custom_llm_provider="openai",
        messages=[
            {"role": "system", "content": _MODERATION_SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        num_retries=2,
        response_format=ModerationResponse,
    )

    content = response.choices[0].message.content
    if not content:
        return ModerationResponse(
            is_valid_username=False,
            reason="Username is invalid or violates content policy.",
        )

    return ModerationResponse.model_validate_json(content)
