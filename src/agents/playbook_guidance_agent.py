"""
PlaybookGuidanceAgent — LLM-powered agent that transforms a raw playbook
answer hint into a luxury-toned Vietnamese real-estate advisory response.
"""

import io
import logging
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import uuid4

from google.adk.agents.callback_context import CallbackContext

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.agents.baselines import AgentConfig, BaseAgent
from src.agents.baselines.base_runtime import BaseRuntime
from src.agents.callbacks.routing_callbacks import build_text_content
from src.agents.prompt_utils import build_state_toon_instruction_provider
from src.constants import (
    MODEL_PURPOSE_RESPONSE,
    PLAYBOOK_ANSWER_GUIDANCE_STATE_KEY,
    PLAYBOOK_GUIDANCE_AGENT_APP_NAME,
    PLAYBOOK_GUIDANCE_MODEL_NAME,
    PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY,
)
from src.services.customer_info_service import CustomerInfoService
from src.utils.file_utils import read_markdown_file
from src.utils.streaming_utils import compute_text_delta, extract_event_text

logger = logging.getLogger(__name__)


class PlaybookGuidanceAgent(BaseAgent):
    """
    Agent that reads ``playbook_answer_guidance`` from session state and
    rewrites it into a luxury real-estate advisory message using an LLM.

    If no guidance is present in the state the model call is skipped entirely
    and an empty response is returned so that downstream agents can safely
    ignore this branch.
    """

    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseRuntime | None = None
        self._streaming_runtime: BaseRuntime | None = None
        base_path = Path(__file__).parent / "prompts"
        instruction_template = read_markdown_file(base_path / "instructions" / f"{PLAYBOOK_GUIDANCE_MODEL_NAME}.md")

        config = AgentConfig(
            model_name=PLAYBOOK_GUIDANCE_MODEL_NAME,
            model_purpose=MODEL_PURPOSE_RESPONSE,
            description_path=base_path / "descriptions" / f"{PLAYBOOK_GUIDANCE_MODEL_NAME}.md",
            static_instruction_path=base_path / "static_instructions" / f"{PLAYBOOK_GUIDANCE_MODEL_NAME}.md",
            instruction_path=base_path / "instructions" / f"{PLAYBOOK_GUIDANCE_MODEL_NAME}.md",
            instruction_provider=build_state_toon_instruction_provider(
                instruction_template,
                payload_extractors={
                    "{playbook_answer_guidance?}": PLAYBOOK_ANSWER_GUIDANCE_STATE_KEY,
                    "{playbook_cta_buttons?}": CustomerInfoService.build_playbook_cta_prompt_context_from_state,
                },
            ),
            temperature=0.35,
            top_p=0.8,
            top_k=20,
            max_output_tokens=800,
            presence_penalty=0.1,
            enable_thinking=False,
            structured_output_key=PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY,
            before_agent_callback=[self._before_agent_callback],
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )

        super().__init__(config)

    def _before_agent_callback(
        self,
        callback_context: CallbackContext,
    ):
        callback_context.state[PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY] = None

        guidance = callback_context.state.get(PLAYBOOK_ANSWER_GUIDANCE_STATE_KEY)
        if not isinstance(guidance, str) or not guidance.strip():
            logger.info("No playbook answer guidance in state — skipping PlaybookGuidanceAgent model call.")
            callback_context.state[PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY] = ""
            return build_text_content("")

        return None

    def _get_runtime(self, streaming: bool = False) -> BaseRuntime:
        runtime = self._streaming_runtime if streaming else self._runtime
        if runtime is None:
            runtime = BaseRuntime(
                app_name=PLAYBOOK_GUIDANCE_AGENT_APP_NAME,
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
        message: str,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> str | None:
        """
        Run the agent and return the luxury-toned guidance response.
        """
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())

        try:
            raw_output: str | None = None

            async for event in self._get_runtime().run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
            ):
                if event.is_final_response():
                    raw_output = extract_event_text(event)

            return raw_output.strip() if raw_output and raw_output.strip() else None

        except Exception as exc:
            logger.exception("Error in PlaybookGuidanceAgent.process_message: %s", exc)
            return None

    async def stream_message(
        self,
        message: str,
        on_text_delta: Callable[[str], Awaitable[None]],
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> str | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())

        try:
            full_text = ""

            async for event in self._get_runtime(streaming=True).run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
            ):
                event_text = extract_event_text(event)
                if event_text is None:
                    continue

                delta_text, full_text = compute_text_delta(full_text, event_text)
                if delta_text:
                    await on_text_delta(delta_text)

            return full_text.strip() if full_text and full_text.strip() else None

        except Exception as exc:
            logger.exception("Error in PlaybookGuidanceAgent.stream_message: %s", exc)
            return None


async def test():
    agent = PlaybookGuidanceAgent(
        enable_exact_caching=False,
        enable_tracing=False,
    )

    print("Playbook Guidance Agent Test — Type your message (empty line to exit):")
    USER_ID = str(uuid4())
    SESSION_ID = str(uuid4())

    while True:
        message = input("> User: ").strip()
        if not message:
            break

        agent_output = await agent.process_message(
            message,
            user_id=USER_ID,
            session_id=SESSION_ID,
        )
        if not agent_output:
            print("No output from agent.")
            continue

        print("\n======= PLAYBOOK GUIDANCE OUTPUT =======")
        print(agent_output)
        print("======================================\n")


if __name__ == "__main__":
    import asyncio

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

    asyncio.run(test())
