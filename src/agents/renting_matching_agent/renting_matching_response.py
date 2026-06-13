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
from src.constants import (
    MODEL_PURPOSE_RESPONSE,
    RENTING_MATCHING_PROCESS_RESULT_STATE_KEY,
    RENTING_MATCHING_RESPONSE_APP_NAME,
    RENTING_MATCHING_RESPONSE_MODEL_NAME,
    RENTING_MATCHING_RESPONSE_STATE_KEY,
)
from src.schemas import PropertyDetailProcessResult
from src.schemas.property_detail import build_property_process_result_response_context
from src.utils.file_utils import read_markdown_file
from src.utils.streaming_utils import extract_event_text

logger = logging.getLogger(__name__)


class RentingMatchingResponseAgent(BaseAgent):
    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseRuntime | None = None
        self._streaming_runtime: BaseRuntime | None = None

        base_path = Path(__file__).parent.parent / "prompts"
        instruction_template = read_markdown_file(
            base_path / "instructions" / f"{RENTING_MATCHING_RESPONSE_MODEL_NAME}.md"
        )

        config = AgentConfig(
            model_name=RENTING_MATCHING_RESPONSE_MODEL_NAME,
            model_purpose=MODEL_PURPOSE_RESPONSE,
            description_path=base_path / "descriptions" / f"{RENTING_MATCHING_RESPONSE_MODEL_NAME}.md",
            static_instruction_path=base_path / "static_instructions" / f"{RENTING_MATCHING_RESPONSE_MODEL_NAME}.md",
            instruction_path=base_path / "instructions" / f"{RENTING_MATCHING_RESPONSE_MODEL_NAME}.md",
            instruction_provider=build_state_toon_instruction_provider(
                instruction_template,
                payload_extractors={
                    "{renting_matching_process_result?}": (
                        lambda state: build_property_process_result_response_context(
                            state.get(RENTING_MATCHING_PROCESS_RESULT_STATE_KEY)
                        )
                    ),
                },
                toon_options_by_placeholder={
                    "{renting_matching_process_result?}": {"delimiter": "\t"},
                },
            ),
            temperature=0.5,
            top_p=0.8,
            top_k=20,
            max_output_tokens=1200,
            presence_penalty=0.2,
            enable_thinking=False,
            structured_output_key=RENTING_MATCHING_RESPONSE_STATE_KEY,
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
        callback_context.state[RENTING_MATCHING_RESPONSE_STATE_KEY] = None
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.RENTING_MATCHING)
        if routing_unit is None:
            if not has_intent_routing_output(callback_context.state):
                return None
            callback_context.state[RENTING_MATCHING_RESPONSE_STATE_KEY] = ""
            return build_text_content("")

        execution_inputs = resolve_unit_execution_inputs(routing_unit, callback_context.state)
        log_unit_memory_resolution(
            callback_context,
            routing_unit=routing_unit,
            execution_inputs=execution_inputs,
            stage="renting_matching_response",
        )
        apply_execution_inputs_to_state(
            callback_context.state,
            primary_intent=PrimaryIntent.RENTING_MATCHING,
            execution_inputs=execution_inputs,
        )
        return None

    def _before_model_callback(
        self,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ):
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.RENTING_MATCHING)
        if routing_unit is not None:
            apply_normalized_query(llm_request, routing_unit)

    def _get_runtime(self, streaming: bool = False) -> BaseRuntime:
        runtime = self._streaming_runtime if streaming else self._runtime
        if runtime is None:
            runtime = BaseRuntime(
                app_name=RENTING_MATCHING_RESPONSE_APP_NAME,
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
        process_result: PropertyDetailProcessResult | dict[str, Any] | None = None,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> str | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())
        state_updates = None
        if process_result is not None:
            if isinstance(process_result, PropertyDetailProcessResult):
                state_updates = {RENTING_MATCHING_PROCESS_RESULT_STATE_KEY: process_result.model_dump(mode="json")}
            else:
                state_updates = {RENTING_MATCHING_PROCESS_RESULT_STATE_KEY: process_result}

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
            logger.exception("Renting-matching response process_message failed.")
            return None


async def test() -> None:
    agent = RentingMatchingResponseAgent(enable_exact_caching=False, enable_tracing=False)
    user_id = str(uuid4())
    session_id = str(uuid4())
    latest_process_result: dict[str, Any] | None = None

    print("Renting Matching Response Agent Test - Paste resolved JSON when needed. Empty user message to exit.")
    while True:
        process_result_input = input("Resolved JSON (optional, Enter to reuse current): ").strip()
        if process_result_input:
            latest_process_result = json.loads(process_result_input)

        message = input("> User: ").strip()
        if not message:
            break

        response = await agent.process_message(
            message=message,
            process_result=latest_process_result,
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
