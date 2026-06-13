"""
OutOfScopeAgent — LLM-powered fallback agent that politely refuses unsupported
requests and redirects the user back to supported real-estate topics.
"""

import io
import logging
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import uuid4

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.agents.baselines import AgentConfig, BaseAgent
from src.agents.baselines.base_runtime import BaseRuntime
from src.agents.callbacks.routing_callbacks import (
    apply_normalized_query,
    build_text_content,
    find_matching_routing_unit,
    has_intent_routing_output,
)
from src.agents.structured_outputs.intent_routing_agent import PrimaryIntent
from src.constants import (
    AUTH_REQUIRED_RESPONSE_TEXT,
    AUTH_REQUIRED_STATE_KEY,
    MODEL_PURPOSE_RESPONSE,
    OUT_OF_SCOPE_AGENT_APP_NAME,
    OUT_OF_SCOPE_MODEL_NAME,
    OUT_OF_SCOPE_RESPONSE_STATE_KEY,
)
from src.utils.anonymous_access_utils import set_login_button_in_state
from src.utils.streaming_utils import compute_text_delta, extract_event_text

logger = logging.getLogger(__name__)


class OutOfScopeAgent(BaseAgent):
    """
    Agent that handles unsupported user requests with a plain text response.
    """

    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseRuntime | None = None
        self._streaming_runtime: BaseRuntime | None = None
        base_path = Path(__file__).parent / "prompts"

        config = AgentConfig(
            model_name=OUT_OF_SCOPE_MODEL_NAME,
            model_purpose=MODEL_PURPOSE_RESPONSE,
            description_path=base_path / "descriptions" / f"{OUT_OF_SCOPE_MODEL_NAME}.md",
            static_instruction_path=base_path / "static_instructions" / f"{OUT_OF_SCOPE_MODEL_NAME}.md",
            temperature=0.4,
            top_p=0.8,
            top_k=20,
            max_output_tokens=500,
            presence_penalty=0.2,
            enable_thinking=False,
            structured_output_key=OUT_OF_SCOPE_RESPONSE_STATE_KEY,
            before_agent_callback=[self._before_agent_callback],
            before_model_callback=[self._before_model_callback],
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )

        super().__init__(config)

    def _before_agent_callback(
        self,
        callback_context: CallbackContext,
    ):
        callback_context.state[OUT_OF_SCOPE_RESPONSE_STATE_KEY] = None
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.OUT_OF_SCOPE)

        if routing_unit is not None and bool(callback_context.state.get(AUTH_REQUIRED_STATE_KEY)):
            message = AUTH_REQUIRED_RESPONSE_TEXT
            set_login_button_in_state(callback_context.state)
            callback_context.state[OUT_OF_SCOPE_RESPONSE_STATE_KEY] = message
            return build_text_content(message)

        if routing_unit is None and has_intent_routing_output(callback_context.state):
            callback_context.state[OUT_OF_SCOPE_RESPONSE_STATE_KEY] = ""
            return build_text_content("")

        return None

    def _before_model_callback(
        self,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ):
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.OUT_OF_SCOPE)
        if routing_unit is not None:
            apply_normalized_query(llm_request, routing_unit)

    def _get_runtime(self, streaming: bool = False) -> BaseRuntime:
        runtime = self._streaming_runtime if streaming else self._runtime
        if runtime is None:
            runtime = BaseRuntime(
                app_name=OUT_OF_SCOPE_AGENT_APP_NAME,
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
        Run the agent and return the out-of-scope response directly.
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
            logger.exception("Error in OutOfScopeAgent.process_message: %s", exc)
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
            logger.exception("Error in OutOfScopeAgent.stream_message: %s", exc)
            return None


async def test():
    out_of_scope_agent = OutOfScopeAgent(
        enable_exact_caching=False,
        enable_tracing=False,
    )

    print("Out of Scope Agent Test — Type your question (empty line to exit):")
    USER_ID = str(uuid4())
    SESSION_ID = str(uuid4())

    while True:
        message = input("> User: ").strip()
        if not message:
            break

        agent_output = await out_of_scope_agent.process_message(
            message,
            user_id=USER_ID,
            session_id=SESSION_ID,
        )
        if not agent_output:
            print("No output from agent.")
            continue

        print("\n======= OUT OF SCOPE OUTPUT =======")
        print(agent_output)
        print("======================================\n")


if __name__ == "__main__":
    import asyncio

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

    asyncio.run(test())
