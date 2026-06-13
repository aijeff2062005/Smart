import io
import json
import logging
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.agents.baselines import AgentConfig, BaseAgent
from src.agents.baselines.base_runtime import BaseRuntime
from src.agents.callbacks.conversation_memory import (
    apply_execution_inputs_to_state,
    log_unit_memory_resolution,
    resolve_unit_execution_inputs,
)
from src.agents.callbacks.routing_callbacks import (
    apply_normalized_query,
    build_text_content,
    find_matching_routing_unit,
    has_intent_routing_output,
)
from src.agents.prompt_utils import build_state_toon_instruction_provider
from src.agents.structured_outputs.intent_routing_agent import PrimaryIntent
from src.agents.structured_outputs.selling_supporter_agent import SellingSupporterOutput
from src.constants import (
    MODEL_PURPOSE_RESPONSE,
    SELLING_SUPPORTER_OUTPUT_STATE_KEY,
    SELLING_SUPPORTER_RESPONSE_APP_NAME,
    SELLING_SUPPORTER_RESPONSE_MODEL_NAME,
    SELLING_SUPPORTER_RESPONSE_STATE_KEY,
)
from src.utils.file_utils import read_markdown_file
from src.utils.streaming_utils import extract_event_text

logger = logging.getLogger(__name__)


class SellingSupporterResponseAgent(BaseAgent):
    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseRuntime | None = None
        self._streaming_runtime: BaseRuntime | None = None

        base_path = Path(__file__).parent.parent / "prompts"
        instruction_template = read_markdown_file(
            base_path / "instructions" / f"{SELLING_SUPPORTER_RESPONSE_MODEL_NAME}.md"
        )

        config = AgentConfig(
            model_name=SELLING_SUPPORTER_RESPONSE_MODEL_NAME,
            model_purpose=MODEL_PURPOSE_RESPONSE,
            description_path=base_path / "descriptions" / f"{SELLING_SUPPORTER_RESPONSE_MODEL_NAME}.md",
            static_instruction_path=base_path / "static_instructions" / f"{SELLING_SUPPORTER_RESPONSE_MODEL_NAME}.md",
            instruction_path=base_path / "instructions" / f"{SELLING_SUPPORTER_RESPONSE_MODEL_NAME}.md",
            instruction_provider=build_state_toon_instruction_provider(
                instruction_template,
                payload_extractors={
                    "{selling_supporter_output?}": (
                        lambda state: SellingSupporterResponseAgent._build_selling_output_context(
                            state.get(SELLING_SUPPORTER_OUTPUT_STATE_KEY)
                        )
                    ),
                },
                toon_options_by_placeholder={
                    "{selling_supporter_output?}": {"delimiter": "\t"},
                },
            ),
            temperature=0.35,
            top_p=0.8,
            top_k=20,
            max_output_tokens=900,
            presence_penalty=0.1,
            enable_thinking=False,
            structured_output_key=SELLING_SUPPORTER_RESPONSE_STATE_KEY,
            before_agent_callback=[self._before_agent_callback],
            before_model_callback=[self._before_model_callback],
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )

        super().__init__(config)

    @staticmethod
    def _build_selling_output_context(payload: Any) -> dict[str, Any] | None:
        if payload is None:
            return None
        if isinstance(payload, SellingSupporterOutput):
            return payload.model_dump(mode="json")
        if isinstance(payload, dict):
            return payload
        try:
            return SellingSupporterOutput.model_validate(payload).model_dump(mode="json")
        except Exception:
            return None

    def _before_agent_callback(
        self,
        callback_context: CallbackContext,
    ):
        callback_context.state[SELLING_SUPPORTER_RESPONSE_STATE_KEY] = None
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.SELLING_SUPPORTER)
        if routing_unit is None:
            if not has_intent_routing_output(callback_context.state):
                return None
            callback_context.state[SELLING_SUPPORTER_RESPONSE_STATE_KEY] = ""
            return build_text_content("")

        execution_inputs = resolve_unit_execution_inputs(routing_unit, callback_context.state)
        log_unit_memory_resolution(
            callback_context,
            routing_unit=routing_unit,
            execution_inputs=execution_inputs,
            stage="selling_supporter_response",
        )
        apply_execution_inputs_to_state(
            callback_context.state,
            primary_intent=PrimaryIntent.SELLING_SUPPORTER,
            execution_inputs=execution_inputs,
        )
        return None

    def _before_model_callback(
        self,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ):
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.SELLING_SUPPORTER)
        if routing_unit is not None:
            apply_normalized_query(llm_request, routing_unit)

    def _get_runtime(self, streaming: bool = False) -> BaseRuntime:
        runtime = self._streaming_runtime if streaming else self._runtime
        if runtime is None:
            runtime = BaseRuntime(
                app_name=SELLING_SUPPORTER_RESPONSE_APP_NAME,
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
        selling_output: SellingSupporterOutput | dict[str, Any] | None = None,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> str | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())
        state_updates = None
        if selling_output is not None:
            if isinstance(selling_output, SellingSupporterOutput):
                state_updates = {SELLING_SUPPORTER_OUTPUT_STATE_KEY: selling_output.model_dump(mode="json")}
            else:
                state_updates = {SELLING_SUPPORTER_OUTPUT_STATE_KEY: selling_output}

        try:
            final_response: str | None = None
            async for event in self._get_runtime().run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
                state_updates=state_updates,
            ):
                if event.is_final_response():
                    final_response = extract_event_text(event)
            return final_response.strip() if final_response and final_response.strip() else None
        except Exception:
            logger.exception("Selling supporter response process_message failed.")
            return None


async def test() -> None:
    agent = SellingSupporterResponseAgent(enable_exact_caching=False, enable_tracing=False)
    user_id = str(uuid4())
    session_id = str(uuid4())
    latest_output: dict[str, Any] | None = None

    print(
        "Selling Supporter Response Agent Test - Paste structured output JSON when needed. Empty user message to exit."
    )
    while True:
        output_input = input("Structured output JSON (optional, Enter to reuse current): ").strip()
        if output_input:
            latest_output = json.loads(output_input)

        message = input("> User: ").strip()
        if not message:
            break

        response = await agent.process_message(
            message=message,
            selling_output=latest_output,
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
