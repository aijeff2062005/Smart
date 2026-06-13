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
from src.agents.prompt_utils import (
    build_instruction_template_context,
    build_static_instruction_template_context,
)
from src.agents.structured_outputs.intent_routing_agent import PrimaryIntent
from src.agents.structured_outputs.market_insight_agent import MarketInsightQueryPlan
from src.constants import (
    DEFAULT_MARKET_INSIGHT_CLARIFICATION_MESSAGE,
    MARKET_INSIGHT_PROCESS_RESULT_STATE_KEY,
    MARKET_INSIGHT_QUERY_APP_NAME,
    MARKET_INSIGHT_QUERY_MODEL_NAME,
    MARKET_INSIGHT_QUERY_PLAN_STATE_KEY,
    MODEL_PURPOSE_REASONING,
)
from src.schemas import MarketInsightProcessResult, MarketInsightSemanticResolution
from src.services import MarketInsightSemanticResolverService
from src.utils.logging_utils import preview_text, summarize_process_result, summarize_query_plan

logger = logging.getLogger(__name__)
FALLBACK_SEMANTIC_QUERY = "market_insight_clarification_required"


class MarketInsightAgent(BaseAgent[MarketInsightQueryPlan]):
    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseRuntime | None = None
        self._streaming_runtime: BaseRuntime | None = None
        self._resolver_service: MarketInsightSemanticResolverService | None = None

        base_path = Path(__file__).parent.parent / "prompts"

        config = AgentConfig[MarketInsightQueryPlan](
            model_name=MARKET_INSIGHT_QUERY_MODEL_NAME,
            model_purpose=MODEL_PURPOSE_REASONING,
            description_path=base_path / "descriptions" / f"{MARKET_INSIGHT_QUERY_MODEL_NAME}.md",
            static_instruction_path=base_path / "static_instructions" / f"{MARKET_INSIGHT_QUERY_MODEL_NAME}.md",
            instruction_path=base_path / "instructions" / f"{MARKET_INSIGHT_QUERY_MODEL_NAME}.md",
            temperature=0.2,
            top_p=0.8,
            top_k=20,
            max_output_tokens=1024,
            enable_thinking=False,
            structured_output=MarketInsightQueryPlan,
            structured_output_key=MARKET_INSIGHT_QUERY_MODEL_NAME,
            static_instruction_template_context=build_static_instruction_template_context(
                schema_model=MarketInsightQueryPlan,
                output_key=MARKET_INSIGHT_QUERY_MODEL_NAME,
            ),
            instruction_template_context=build_instruction_template_context(
                include_runtime_time_context=True,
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
                app_name=MARKET_INSIGHT_QUERY_APP_NAME,
                root_agent=self,
                streaming=False,
            )
        return self._runtime

    def _get_resolver_service(self) -> MarketInsightSemanticResolverService:
        if self._resolver_service is None:
            self._resolver_service = MarketInsightSemanticResolverService()
        return self._resolver_service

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

    def _build_generic_fallback_process_result(self) -> MarketInsightProcessResult:
        return MarketInsightProcessResult(
            semantic_resolution=MarketInsightSemanticResolution(
                semantic_query=FALLBACK_SEMANTIC_QUERY,
                alternate_queries=[],
                clarification_question=DEFAULT_MARKET_INSIGHT_CLARIFICATION_MESSAGE,
                candidates=[],
            )
        )

    @staticmethod
    def _resolve_semantic_query(value: str | None) -> str:
        if value and value.strip():
            return value.strip()
        return FALLBACK_SEMANTIC_QUERY

    def _build_skipped_query_plan(self) -> MarketInsightQueryPlan:
        return MarketInsightQueryPlan(
            semantic_query=FALLBACK_SEMANTIC_QUERY,
            analysis_goal=None,
            target_locations=[],
            target_segments=[],
            target_periods=[],
            focus_metrics=[],
            alternate_queries=[],
            clarification_question=None,
        )

    def _before_agent_callback(
        self,
        callback_context: CallbackContext,
    ):
        set_query_memory_reuse_flag(
            callback_context.state,
            PrimaryIntent.MARKET_INSIGHT,
            False,
        )
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.MARKET_INSIGHT)
        if routing_unit is None:
            if not has_intent_routing_output(callback_context.state):
                return None

            skipped_payload = self._build_skipped_query_plan().model_dump(mode="json")
            callback_context.state[MARKET_INSIGHT_QUERY_MODEL_NAME] = MarketInsightQueryPlan.model_validate(
                skipped_payload
            ).model_dump(mode="json", exclude_none=True)
            callback_context.state[MARKET_INSIGHT_QUERY_PLAN_STATE_KEY] = None
            callback_context.state[MARKET_INSIGHT_PROCESS_RESULT_STATE_KEY] = None
            return build_json_content(skipped_payload)

        execution_inputs = resolve_unit_execution_inputs(routing_unit, callback_context.state)
        log_unit_memory_resolution(
            callback_context,
            routing_unit=routing_unit,
            execution_inputs=execution_inputs,
            stage="market_insight_query",
        )
        if execution_inputs.should_skip_query:
            apply_execution_inputs_to_state(
                callback_context.state,
                primary_intent=PrimaryIntent.MARKET_INSIGHT,
                execution_inputs=execution_inputs,
            )
            set_query_memory_reuse_flag(
                callback_context.state,
                PrimaryIntent.MARKET_INSIGHT,
                True,
            )
            skipped_payload = execution_inputs.query_plan or self._build_skipped_query_plan().model_dump(mode="json")
            callback_context.state[MARKET_INSIGHT_QUERY_MODEL_NAME] = MarketInsightQueryPlan.model_validate(
                skipped_payload
            ).model_dump(mode="json", exclude_none=True)
            return build_json_content(skipped_payload)

        return None

    def _before_model_callback(
        self,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ) -> LlmResponse | None:
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.MARKET_INSIGHT)
        if routing_unit is None:
            return None

        apply_normalized_query(llm_request, routing_unit)
        return None

    def _build_fallback_process_result(
        self,
        plan: MarketInsightQueryPlan,
    ) -> MarketInsightProcessResult:
        resolution = MarketInsightSemanticResolution(
            semantic_query=self._resolve_semantic_query(plan.semantic_query),
            alternate_queries=plan.alternate_queries,
            clarification_question=(plan.clarification_question or DEFAULT_MARKET_INSIGHT_CLARIFICATION_MESSAGE),
            candidates=[],
        )
        return MarketInsightProcessResult(semantic_resolution=resolution)

    def _resolve_process_result(
        self,
        plan: MarketInsightQueryPlan,
    ) -> MarketInsightProcessResult:
        try:
            return self._get_resolver_service().resolve(plan)
        except Exception:
            logger.exception("Market-insight resolver failed; using fallback process result.")
            return self._build_fallback_process_result(plan)

    def _after_model_callback(
        self,
        callback_context: CallbackContext,
        llm_response: LlmResponse,
    ) -> None:
        if getattr(llm_response, "partial", False):
            return

        if should_skip_downstream_response(callback_context.state):
            callback_context.state[MARKET_INSIGHT_QUERY_PLAN_STATE_KEY] = None
            callback_context.state[MARKET_INSIGHT_PROCESS_RESULT_STATE_KEY] = None
            return

        consume_query_memory_reuse_flag(callback_context.state, PrimaryIntent.MARKET_INSIGHT)

        raw_output = self._extract_response_text(llm_response)
        if not raw_output:
            process_result = self._build_generic_fallback_process_result()
            callback_context.state[MARKET_INSIGHT_PROCESS_RESULT_STATE_KEY] = process_result.model_dump(mode="json")
            metadata = LoggingUtils.extract_context_metadata(callback_context)
            logger.info(
                "Market-insight query pipeline | stage=empty_raw_output | user_id=%s | session_id=%s | "
                "raw_output=%s | process_result=%s",
                metadata["user_id"],
                metadata["session_id"],
                preview_text(raw_output),
                summarize_process_result(process_result),
            )
            return

        try:
            query_plan = self.parse_structured_output(raw_output)
        except Exception:
            logger.exception("Failed to parse market-insight query plan; using generic fallback.")
            process_result = self._build_generic_fallback_process_result()
            callback_context.state[MARKET_INSIGHT_PROCESS_RESULT_STATE_KEY] = process_result.model_dump(mode="json")
            return

        metadata = LoggingUtils.extract_context_metadata(callback_context)
        logger.info(
            "Market-insight query pipeline | stage=parsed_query_plan | user_id=%s | session_id=%s | "
            "raw_output=%s | query_plan=%s",
            metadata["user_id"],
            metadata["session_id"],
            preview_text(raw_output),
            summarize_query_plan(query_plan),
        )

        process_result = self._resolve_process_result(query_plan)
        callback_context.state[MARKET_INSIGHT_QUERY_PLAN_STATE_KEY] = query_plan.model_dump(mode="json")
        callback_context.state[MARKET_INSIGHT_PROCESS_RESULT_STATE_KEY] = process_result.model_dump(mode="json")
        logger.info(
            "Market-insight query pipeline | stage=resolved_process_result | user_id=%s | session_id=%s | "
            "query_plan=%s | process_result=%s",
            metadata["user_id"],
            metadata["session_id"],
            summarize_query_plan(query_plan),
            summarize_process_result(process_result),
        )
        return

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
                app_name=MARKET_INSIGHT_QUERY_APP_NAME,
                user_id=user_id,
                session_id=session_id,
            )
            if not session:
                return self._build_generic_fallback_process_result().model_dump(mode="json")

            process_result_payload = session.state.get(MARKET_INSIGHT_PROCESS_RESULT_STATE_KEY)
            if not process_result_payload:
                if has_intent_routing_output(session.state) and not find_matching_routing_unit(
                    session.state,
                    PrimaryIntent.MARKET_INSIGHT,
                ):
                    return None
                return self._build_generic_fallback_process_result().model_dump(mode="json")
            return process_result_payload
        except Exception:
            logger.exception("Market-insight query process_message failed.")
            return None


async def test() -> None:
    agent = MarketInsightAgent(enable_exact_caching=False, enable_tracing=False)
    user_id = str(uuid4())
    session_id = str(uuid4())

    print("Market Insight Query Agent Test - Type your message (empty line to exit):")
    while True:
        message = input("> User: ").strip()
        if not message:
            break

        response = await agent.process_message(
            message=message,
            user_id=user_id,
            session_id=session_id,
        )
        if response is None:
            print("No resolved structured data returned.\n")
            continue

        print("\n======= MARKET INSIGHT QUERY RESULT =======")
        print(json.dumps(response, ensure_ascii=False, indent=2))
        print("==========================================\n")


if __name__ == "__main__":
    import asyncio

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

    asyncio.run(test())
