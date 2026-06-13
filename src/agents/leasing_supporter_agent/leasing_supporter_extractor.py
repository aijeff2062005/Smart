import io
import json
import logging
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.agents.baselines import AgentConfig, BaseAgent
from src.agents.baselines.base_runtime import BaseRuntime
from src.agents.baselines.session_service import get_or_create_session
from src.agents.callbacks.conversation_memory import (
    apply_execution_inputs_to_state,
    consume_query_memory_reuse_flag,
    log_unit_memory_resolution,
    resolve_unit_execution_inputs,
    set_query_memory_reuse_flag,
)
from src.agents.callbacks.logging_callbacks import LoggingUtils
from src.agents.callbacks.routing_callbacks import (
    apply_normalized_query,
    build_json_content,
    find_matching_routing_unit,
    has_intent_routing_output,
    should_skip_downstream_response,
)
from src.agents.prompt_utils import build_static_instruction_template_context
from src.agents.structured_outputs.intent_routing_agent import PrimaryIntent
from src.agents.structured_outputs.leasing_supporter_agent import LeasingSupporterInfo, LeasingSupporterOutput
from src.constants import (
    DEFAULT_LEASING_SUPPORTER_CLARIFICATION_MESSAGE,
    LEASING_SUPPORTER_EXTRACTOR_APP_NAME,
    LEASING_SUPPORTER_EXTRACTOR_MODEL_NAME,
    LEASING_SUPPORTER_OUTPUT_STATE_KEY,
    MODEL_PURPOSE_REASONING,
)
from src.utils.logging_utils import preview_text

logger = logging.getLogger(__name__)


class LeasingSupporterExtractorAgent(BaseAgent[LeasingSupporterOutput]):
    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseRuntime | None = None
        base_path = Path(__file__).parent.parent / "prompts"

        config = AgentConfig[LeasingSupporterOutput](
            model_name=LEASING_SUPPORTER_EXTRACTOR_MODEL_NAME,
            model_purpose=MODEL_PURPOSE_REASONING,
            description_path=base_path / "descriptions" / f"{LEASING_SUPPORTER_EXTRACTOR_MODEL_NAME}.md",
            static_instruction_path=base_path / "static_instructions" / f"{LEASING_SUPPORTER_EXTRACTOR_MODEL_NAME}.md",
            instruction_path=base_path / "instructions" / f"{LEASING_SUPPORTER_EXTRACTOR_MODEL_NAME}.md",
            temperature=0.2,
            top_p=0.8,
            top_k=20,
            max_output_tokens=1024,
            enable_thinking=False,
            structured_output=LeasingSupporterOutput,
            structured_output_key=LEASING_SUPPORTER_EXTRACTOR_MODEL_NAME,
            static_instruction_template_context=build_static_instruction_template_context(
                schema_model=LeasingSupporterOutput,
                output_key=LEASING_SUPPORTER_EXTRACTOR_MODEL_NAME,
            ),
            before_model_callback=[self._before_model_callback],
            before_agent_callback=[self._before_agent_callback],
            after_model_callback=[self._after_model_callback],
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        super().__init__(config)

    def _get_runtime(self) -> BaseRuntime:
        if self._runtime is None:
            self._runtime = BaseRuntime(
                app_name=LEASING_SUPPORTER_EXTRACTOR_APP_NAME,
                root_agent=self,
                streaming=False,
            )
        return self._runtime

    @staticmethod
    def _extract_response_text(llm_response: LlmResponse) -> str:
        if not llm_response.content or not llm_response.content.parts:
            return ""
        text_parts: list[str] = []
        for part in llm_response.content.parts:
            text_value = getattr(part, "text", None)
            if isinstance(text_value, str):
                text_parts.append(text_value)
        return "\n".join(text_parts).strip()

    def _build_fallback_output(self) -> LeasingSupporterOutput:
        return LeasingSupporterOutput(
            info=LeasingSupporterInfo(),
            clarification_question=DEFAULT_LEASING_SUPPORTER_CLARIFICATION_MESSAGE,
        )

    def _build_skipped_output(self) -> LeasingSupporterOutput:
        return LeasingSupporterOutput(
            info=LeasingSupporterInfo(),
            clarification_question=None,
        )

    def _before_agent_callback(self, callback_context: CallbackContext):
        set_query_memory_reuse_flag(callback_context.state, PrimaryIntent.LEASING_SUPPORTER, False)
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.LEASING_SUPPORTER)
        if routing_unit is None:
            if not has_intent_routing_output(callback_context.state):
                return None
            skipped_payload = self._build_skipped_output().model_dump(mode="json")
            callback_context.state[LEASING_SUPPORTER_EXTRACTOR_MODEL_NAME] = LeasingSupporterOutput.model_validate(
                skipped_payload
            ).model_dump(mode="json", exclude_none=True)
            callback_context.state[LEASING_SUPPORTER_OUTPUT_STATE_KEY] = None
            return build_json_content(skipped_payload)

        execution_inputs = resolve_unit_execution_inputs(routing_unit, callback_context.state)
        log_unit_memory_resolution(
            callback_context,
            routing_unit=routing_unit,
            execution_inputs=execution_inputs,
            stage="leasing_supporter_extractor",
        )
        if execution_inputs.should_skip_query:
            apply_execution_inputs_to_state(
                callback_context.state,
                primary_intent=PrimaryIntent.LEASING_SUPPORTER,
                execution_inputs=execution_inputs,
            )
            set_query_memory_reuse_flag(callback_context.state, PrimaryIntent.LEASING_SUPPORTER, True)
            skipped_payload = execution_inputs.query_plan or self._build_skipped_output().model_dump(mode="json")
            callback_context.state[LEASING_SUPPORTER_EXTRACTOR_MODEL_NAME] = LeasingSupporterOutput.model_validate(
                skipped_payload
            ).model_dump(mode="json", exclude_none=True)
            return build_json_content(skipped_payload)
        return None

    def _before_model_callback(
        self,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ) -> LlmResponse | None:
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.LEASING_SUPPORTER)
        if routing_unit is None:
            return None
        apply_normalized_query(llm_request, routing_unit)
        return None

    def _after_model_callback(
        self,
        callback_context: CallbackContext,
        llm_response: LlmResponse,
    ) -> None:
        if getattr(llm_response, "partial", False):
            return
        if should_skip_downstream_response(callback_context.state):
            callback_context.state[LEASING_SUPPORTER_OUTPUT_STATE_KEY] = None
            return

        consume_query_memory_reuse_flag(callback_context.state, PrimaryIntent.LEASING_SUPPORTER)
        raw_output = self._extract_response_text(llm_response)
        if not raw_output:
            output = self._build_fallback_output()
            callback_context.state[LEASING_SUPPORTER_OUTPUT_STATE_KEY] = output.model_dump(mode="json")
            metadata = LoggingUtils.extract_context_metadata(callback_context)
            logger.info(
                "Leasing supporter extractor | stage=empty_raw_output | user_id=%s | session_id=%s | raw_output=%s",
                metadata["user_id"],
                metadata["session_id"],
                preview_text(raw_output),
            )
            return

        try:
            output = self.parse_structured_output(raw_output)
        except Exception:
            logger.exception("Failed to parse leasing supporter output; using fallback.")
            output = self._build_fallback_output()

        callback_context.state[LEASING_SUPPORTER_OUTPUT_STATE_KEY] = output.model_dump(mode="json")

    async def process_message(
        self,
        message: str,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> dict[str, Any] | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())
        try:
            async for event in self._get_runtime().run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
            ):
                if event.is_final_response():
                    break

            session = await get_or_create_session(
                self._get_runtime().session_service,
                app_name=LEASING_SUPPORTER_EXTRACTOR_APP_NAME,
                user_id=user_id,
                session_id=session_id,
            )
            if not session:
                return self._build_fallback_output().model_dump(mode="json")

            output_payload = session.state.get(LEASING_SUPPORTER_OUTPUT_STATE_KEY)
            if not output_payload:
                if has_intent_routing_output(session.state) and not find_matching_routing_unit(
                    session.state,
                    PrimaryIntent.LEASING_SUPPORTER,
                ):
                    return None
                return self._build_fallback_output().model_dump(mode="json")
            return output_payload
        except Exception:
            logger.exception("Leasing supporter extractor process_message failed.")
            return None


async def test() -> None:
    agent = LeasingSupporterExtractorAgent(enable_exact_caching=False, enable_tracing=False)
    user_id = str(uuid4())
    session_id = str(uuid4())

    print("Leasing Supporter Extractor Test - Type your message (empty line to exit):")
    while True:
        message = input("> User: ").strip()
        if not message:
            break

        response = await agent.process_message(message=message, user_id=user_id, session_id=session_id)
        if response is None:
            print("No structured output returned.\n")
            continue
        print("\n======= LEASING SUPPORTER OUTPUT =======")
        print(json.dumps(response, ensure_ascii=False, indent=2))
        print("========================================\n")


if __name__ == "__main__":
    import asyncio

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

    asyncio.run(test())
