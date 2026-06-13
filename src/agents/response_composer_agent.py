"""
ResponseComposerAgent — LLM-powered final answer composer that turns multiple
downstream unit answers into one coherent user-facing response.
"""

import io
import json
import logging
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

from google.adk.agents.callback_context import CallbackContext

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.agents.baselines import AgentConfig, BaseAgent
from src.agents.baselines.base_runtime import BaseRuntime
from src.agents.callbacks.orchestration_state import build_unit_responses_from_state
from src.agents.callbacks.routing_callbacks import build_text_content, has_intent_routing_output
from src.agents.prompt_utils import build_state_toon_instruction_provider
from src.agents.structured_outputs.chatbot_qa import ChatbotQAUnitResponse
from src.constants import (
    MODEL_PURPOSE_RESPONSE,
    PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY,
    RESPONSE_COMPOSER_AGENT_APP_NAME,
    RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY,
    RESPONSE_COMPOSER_MODEL_NAME,
    RESPONSE_COMPOSER_UNIT_RESPONSES_STATE_KEY,
)
from src.services.customer_info_service import CustomerInfoService
from src.utils.file_utils import read_markdown_file
from src.utils.streaming_utils import compute_text_delta, extract_event_text

logger = logging.getLogger(__name__)


class ResponseComposerAgent(BaseAgent):
    """Compose multiple downstream unit outputs into one final Vietnamese reply."""

    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseRuntime | None = None
        self._streaming_runtime: BaseRuntime | None = None
        base_path = Path(__file__).parent / "prompts"
        instruction_template = read_markdown_file(base_path / "instructions" / f"{RESPONSE_COMPOSER_MODEL_NAME}.md")

        config = AgentConfig(
            model_name=RESPONSE_COMPOSER_MODEL_NAME,
            model_purpose=MODEL_PURPOSE_RESPONSE,
            description_path=base_path / "descriptions" / f"{RESPONSE_COMPOSER_MODEL_NAME}.md",
            static_instruction_path=base_path / "static_instructions" / f"{RESPONSE_COMPOSER_MODEL_NAME}.md",
            instruction_path=base_path / "instructions" / f"{RESPONSE_COMPOSER_MODEL_NAME}.md",
            instruction_provider=build_state_toon_instruction_provider(
                instruction_template,
                payload_extractors={
                    "{response_composer_unit_responses?}": lambda state: self._build_response_context(
                        self._load_unit_responses_from_state(state)
                    ),
                    "{playbook_guidance_response?}": PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY,
                    "{playbook_cta_buttons?}": CustomerInfoService.build_playbook_cta_prompt_context_from_state,
                },
                toon_options_by_placeholder={
                    "{response_composer_unit_responses?}": {"delimiter": "\t"},
                },
            ),
            temperature=0.35,
            top_p=0.8,
            top_k=20,
            max_output_tokens=1400,
            presence_penalty=0.1,
            enable_thinking=False,
            structured_output_key=RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY,
            before_agent_callback=[self._before_agent_callback],
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )

        super().__init__(config)

    @staticmethod
    def _build_response_context(unit_responses: list[ChatbotQAUnitResponse]) -> list[dict[str, str | int]]:
        return [
            {
                **unit.to_routing_summary(),
                "assistant_response": unit.assistant_response,
            }
            for unit in unit_responses
        ]

    @staticmethod
    def _load_unit_responses_from_state(state: Any) -> list[ChatbotQAUnitResponse]:
        payload = state.get(RESPONSE_COMPOSER_UNIT_RESPONSES_STATE_KEY)
        if isinstance(payload, list) and payload:
            first_item = payload[0]
            if isinstance(first_item, dict) and "routing_unit" not in first_item:
                return build_unit_responses_from_state(state)
            try:
                return [ChatbotQAUnitResponse.model_validate(item) for item in payload]
            except Exception:
                logger.exception("Failed to parse response composer unit responses from session state.")

        return build_unit_responses_from_state(state)

    def _before_agent_callback(
        self,
        callback_context: CallbackContext,
    ):
        callback_context.state[RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY] = None

        unit_responses = self._load_unit_responses_from_state(callback_context.state)
        callback_context.state[RESPONSE_COMPOSER_UNIT_RESPONSES_STATE_KEY] = self._build_response_context(
            unit_responses
        )

        playbook_guidance = callback_context.state.get(PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY)
        has_playbook_guidance = isinstance(playbook_guidance, str) and playbook_guidance.strip()

        if len(unit_responses) >= 2:
            return None

        if len(unit_responses) == 1:
            # If there is playbook guidance, we must compose (blend unit + guidance).
            if has_playbook_guidance:
                return None

            # Ép Composer chạy LLM để viết lại câu này thay vì in thẳng ra!
            if unit_responses[0].assistant_response == "Vui lòng đăng nhập để có thể xem được thông tin này.":
                return None

            callback_context.state[RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY] = unit_responses[0].assistant_response
            return build_text_content(unit_responses[0].assistant_response)

        if has_playbook_guidance:
            return None

        if has_intent_routing_output(callback_context.state):
            callback_context.state[RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY] = ""
            return build_text_content("")

        return None

    def _get_runtime(self, streaming: bool = False) -> BaseRuntime:
        runtime = self._streaming_runtime if streaming else self._runtime
        if runtime is None:
            runtime = BaseRuntime(
                app_name=RESPONSE_COMPOSER_AGENT_APP_NAME,
                root_agent=self,
                streaming=streaming,
            )
            if streaming:
                self._streaming_runtime = runtime
            else:
                self._runtime = runtime
        return runtime

    async def process_message(
        self,
        *,
        message: str,
        unit_responses: list[ChatbotQAUnitResponse],
        playbook_guidance_response: str | None = None,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> str | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())
        state_updates = {
            RESPONSE_COMPOSER_UNIT_RESPONSES_STATE_KEY: [
                unit_response.model_dump(mode="json") for unit_response in unit_responses
            ],
            PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY: playbook_guidance_response,
        }

        try:
            raw_output: str | None = None

            async for event in self._get_runtime().run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
                state_updates=state_updates,
            ):
                if event.is_final_response():
                    raw_output = extract_event_text(event)

            return raw_output.strip() if raw_output and raw_output.strip() else None

        except Exception as exc:
            logger.exception("Error in ResponseComposerAgent.process_message: %s", exc)
            return None

    async def stream_message(
        self,
        *,
        message: str,
        unit_responses: list[ChatbotQAUnitResponse],
        on_text_delta: Callable[[str], Awaitable[None]],
        playbook_guidance_response: str | None = None,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> str | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())
        state_updates = {
            RESPONSE_COMPOSER_UNIT_RESPONSES_STATE_KEY: [
                unit_response.model_dump(mode="json") for unit_response in unit_responses
            ],
            PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY: playbook_guidance_response,
        }

        try:
            full_text = ""

            async for event in self._get_runtime(streaming=True).run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
                state_updates=state_updates,
            ):
                event_text = extract_event_text(event)
                if event_text is None:
                    continue

                delta_text, full_text = compute_text_delta(full_text, event_text)
                if delta_text:
                    await on_text_delta(delta_text)

            return full_text.strip() if full_text and full_text.strip() else None

        except Exception as exc:
            logger.exception("Error in ResponseComposerAgent.stream_message: %s", exc)
            return None


async def test():
    response_composer_agent = ResponseComposerAgent(
        enable_exact_caching=False,
        enable_tracing=False,
    )
    user_id = str(uuid4())
    session_id = str(uuid4())
    latest_unit_responses: list[ChatbotQAUnitResponse] = []

    print("Response Composer Agent Test - Paste unit responses JSON when needed. Empty user message to exit.")
    while True:
        try:
            unit_responses_input = input("Unit responses JSON (optional, Enter to reuse current): ").strip()
        except EOFError:
            break
        if unit_responses_input:
            latest_unit_responses = [
                ChatbotQAUnitResponse.model_validate(item) for item in json.loads(unit_responses_input)
            ]

        try:
            message = input("> User: ").strip()
        except EOFError:
            break
        if not message:
            break

        response = await response_composer_agent.process_message(
            message=message,
            unit_responses=latest_unit_responses,
            user_id=user_id,
            session_id=session_id,
        )
        print(f"\nAssistant: {response or '[no response]'}\n")


if __name__ == "__main__":
    import asyncio

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

    asyncio.run(test())
