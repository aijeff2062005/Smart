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
    build_listing_reference_query_context,
    consume_query_memory_reuse_flag,
    find_candidate_for_listing_reference,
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
from src.agents.prompt_utils import build_state_toon_instruction_provider, build_static_instruction_template_context
from src.agents.structured_outputs.buyer_matching_agent import BuyerMatchingFilters, BuyerMatchingQueryPlan
from src.agents.structured_outputs.intent_routing_agent import InteractionMode, PrimaryIntent
from src.configs.config import get_settings
from src.constants import (
    BUYER_MATCHING_ATTACHMENTS_STATE_KEY,
    BUYER_MATCHING_PROCESS_RESULT_STATE_KEY,
    BUYER_MATCHING_QUERY_APP_NAME,
    BUYER_MATCHING_QUERY_MODEL_NAME,
    BUYER_MATCHING_QUERY_PLAN_STATE_KEY,
    DEFAULT_BUYER_MATCHING_CLARIFICATION_MESSAGE,
    MODEL_PURPOSE_REASONING,
    ListingType,
)
from src.schemas import PropertyDetailProcessResult, PropertyDetailSemanticResolution
from src.services import (
    BASE_SEARCH_OUTPUT_FIELDS,
    PropertyDetailMilvusQueryService,
    PropertyDetailSemanticResolverService,
    PropertyQueryProcessResolver,
)
from src.utils.file_utils import read_markdown_file
from src.utils.logging_utils import preview_text, summarize_process_result, summarize_query_plan
from src.utils.attachment_utils import build_attachments, extract_attachment_urls_from_semantic_candidates
from src.utils.property_filter_normalization_utils import apply_contextual_filter_defaults

logger = logging.getLogger(__name__)
FALLBACK_SEMANTIC_QUERY = "buyer_matching_clarification_required"


class BuyerMatchingAgent(BaseAgent[BuyerMatchingQueryPlan]):
    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseRuntime | None = None
        self._streaming_runtime: BaseRuntime | None = None
        self._resolver_service: PropertyDetailSemanticResolverService | None = None
        self._process_resolver: PropertyQueryProcessResolver | None = None

        base_path = Path(__file__).parent.parent / "prompts"

        config = AgentConfig[BuyerMatchingQueryPlan](
            model_name=BUYER_MATCHING_QUERY_MODEL_NAME,
            model_purpose=MODEL_PURPOSE_REASONING,
            description_path=base_path / "descriptions" / f"{BUYER_MATCHING_QUERY_MODEL_NAME}.md",
            static_instruction_path=base_path / "static_instructions" / f"{BUYER_MATCHING_QUERY_MODEL_NAME}.md",
            instruction_path=base_path / "instructions" / f"{BUYER_MATCHING_QUERY_MODEL_NAME}.md",
            temperature=0.2,
            top_p=0.8,
            top_k=20,
            max_output_tokens=1024,
            enable_thinking=False,
            structured_output=BuyerMatchingQueryPlan,
            structured_output_key=BUYER_MATCHING_QUERY_MODEL_NAME,
            static_instruction_template_context=build_static_instruction_template_context(
                schema_model=BuyerMatchingQueryPlan,
                output_key=BUYER_MATCHING_QUERY_MODEL_NAME,
            ),
            instruction_provider=build_state_toon_instruction_provider(
                read_markdown_file(base_path / "instructions" / f"{BUYER_MATCHING_QUERY_MODEL_NAME}.md"),
                payload_extractors={
                    "{listing_reference_context?}": (
                        lambda state: build_listing_reference_query_context(
                            state,
                            primary_intent=PrimaryIntent.BUYER_MATCHING,
                        )
                    ),
                },
                toon_options_by_placeholder={
                    "{listing_reference_context?}": {"delimiter": "\t"},
                },
            ),
            before_model_callback=[self._before_model_callback],
            before_agent_callback=[self._before_agent_callback],
            after_model_callback=[self._after_model_callback],
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        BaseAgent.__init__(self, config)

    def _get_runtime(self):
        if self._runtime is None:
            from src.agents.baselines.base_runtime import BaseRuntime

            self._runtime = BaseRuntime(
                app_name=BUYER_MATCHING_QUERY_APP_NAME,
                root_agent=self,
                streaming=False,
            )
        return self._runtime

    def _get_resolver_service(self) -> PropertyDetailSemanticResolverService:
        if self._resolver_service is None:
            settings = get_settings()
            self._resolver_service = PropertyDetailSemanticResolverService(
                query_service=PropertyDetailMilvusQueryService(
                    candidate_limit=settings.rag_buyer_matching_candidate_limit,
                    semantic_score_threshold=settings.rag_buyer_matching_semantic_score_threshold,
                    output_fields=BASE_SEARCH_OUTPUT_FIELDS,
                )
            )
        return self._resolver_service

    def _get_process_resolver(self) -> PropertyQueryProcessResolver:
        if self._process_resolver is None:
            self._process_resolver = PropertyQueryProcessResolver(
                resolver_service=self._get_resolver_service(),
                fallback_semantic_query=FALLBACK_SEMANTIC_QUERY,
                default_clarification_message=DEFAULT_BUYER_MATCHING_CLARIFICATION_MESSAGE,
                error_log_message="Buyer-matching resolver failed; using fallback process result.",
            )
        return self._process_resolver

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

    def _build_generic_fallback_process_result(self) -> PropertyDetailProcessResult:
        return PropertyDetailProcessResult(
            semantic_resolution=PropertyDetailSemanticResolution(
                semantic_query=FALLBACK_SEMANTIC_QUERY,
                filters={},
                milvus_filter_expr=None,
                clarification_question=DEFAULT_BUYER_MATCHING_CLARIFICATION_MESSAGE,
                candidates=[],
            )
        )

    def _build_skipped_query_plan(self) -> BuyerMatchingQueryPlan:
        return BuyerMatchingQueryPlan(
            semantic_query=FALLBACK_SEMANTIC_QUERY,
            filters=BuyerMatchingFilters(),
            clarification_question=None,
        )

    def _before_agent_callback(
        self,
        callback_context: CallbackContext,
    ):
        set_query_memory_reuse_flag(
            callback_context.state,
            PrimaryIntent.BUYER_MATCHING,
            False,
        )
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.BUYER_MATCHING)
        if routing_unit is None:
            if not has_intent_routing_output(callback_context.state):
                return None

            skipped_payload = self._build_skipped_query_plan().model_dump(mode="json")
            callback_context.state[BUYER_MATCHING_QUERY_MODEL_NAME] = BuyerMatchingQueryPlan.model_validate(
                skipped_payload
            ).model_dump(mode="json", exclude_none=True)
            callback_context.state[BUYER_MATCHING_QUERY_PLAN_STATE_KEY] = None
            callback_context.state[BUYER_MATCHING_ATTACHMENTS_STATE_KEY] = []
            callback_context.state[BUYER_MATCHING_PROCESS_RESULT_STATE_KEY] = None
            return build_json_content(skipped_payload)

        execution_inputs = resolve_unit_execution_inputs(routing_unit, callback_context.state)
        log_unit_memory_resolution(
            callback_context,
            routing_unit=routing_unit,
            execution_inputs=execution_inputs,
            stage="buyer_matching_query",
        )
        if execution_inputs.should_skip_query:
            apply_execution_inputs_to_state(
                callback_context.state,
                primary_intent=PrimaryIntent.BUYER_MATCHING,
                execution_inputs=execution_inputs,
            )
            set_query_memory_reuse_flag(
                callback_context.state,
                PrimaryIntent.BUYER_MATCHING,
                True,
            )
            skipped_payload = execution_inputs.query_plan or self._build_skipped_query_plan().model_dump(mode="json")
            callback_context.state[BUYER_MATCHING_QUERY_MODEL_NAME] = BuyerMatchingQueryPlan.model_validate(
                skipped_payload
            ).model_dump(mode="json", exclude_none=True)
            return build_json_content(skipped_payload)

        return None

    def _before_model_callback(
        self,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ) -> LlmResponse | None:
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.BUYER_MATCHING)
        if routing_unit is None:
            return None

        apply_normalized_query(llm_request, routing_unit)
        return None

    def _resolve_process_result(
        self,
        plan: BuyerMatchingQueryPlan,
        *,
        interaction_mode: InteractionMode | None = None,
        candidate_payload: dict[str, Any] | None = None,
    ) -> PropertyDetailProcessResult:
        process_result, _ = self._resolve_process_result_with_mode(
            plan,
            interaction_mode=interaction_mode,
            candidate_payload=candidate_payload,
        )
        return process_result

    def _resolve_process_result_with_mode(
        self,
        plan: BuyerMatchingQueryPlan,
        *,
        interaction_mode: InteractionMode | None = None,
        candidate_payload: dict[str, Any] | None = None,
    ) -> tuple[PropertyDetailProcessResult, str]:
        return self._get_process_resolver().resolve(
            plan,
            allow_exact_reference=(interaction_mode == InteractionMode.DIRECT_ANSWER),
            candidate_payload=candidate_payload,
        )

    @staticmethod
    def _build_process_result_attachments(process_result: PropertyDetailProcessResult) -> list[dict[str, Any]]:
        return build_attachments(
            extract_attachment_urls_from_semantic_candidates(process_result.semantic_resolution.candidates),
        )

    def _after_model_callback(
        self,
        callback_context: CallbackContext,
        llm_response: LlmResponse,
    ) -> None:
        if getattr(llm_response, "partial", False):
            return

        if should_skip_downstream_response(callback_context.state):
            callback_context.state[BUYER_MATCHING_QUERY_PLAN_STATE_KEY] = None
            callback_context.state[BUYER_MATCHING_ATTACHMENTS_STATE_KEY] = []
            callback_context.state[BUYER_MATCHING_PROCESS_RESULT_STATE_KEY] = None
            return

        consume_query_memory_reuse_flag(callback_context.state, PrimaryIntent.BUYER_MATCHING)

        raw_output = self._extract_response_text(llm_response)
        if not raw_output:
            process_result = self._build_generic_fallback_process_result()
            callback_context.state[BUYER_MATCHING_ATTACHMENTS_STATE_KEY] = []
            callback_context.state[BUYER_MATCHING_PROCESS_RESULT_STATE_KEY] = process_result.model_dump(mode="json")
            metadata = LoggingUtils.extract_context_metadata(callback_context)
            logger.info(
                "Buyer-matching query pipeline | stage=empty_raw_output | user_id=%s | session_id=%s | "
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
            logger.exception("Failed to parse buyer-matching query plan; using generic fallback.")
            process_result = self._build_generic_fallback_process_result()
            callback_context.state[BUYER_MATCHING_ATTACHMENTS_STATE_KEY] = []
            callback_context.state[BUYER_MATCHING_PROCESS_RESULT_STATE_KEY] = process_result.model_dump(mode="json")
            return

        metadata = LoggingUtils.extract_context_metadata(callback_context)
        routing_unit = find_matching_routing_unit(callback_context.state, PrimaryIntent.BUYER_MATCHING)
        apply_contextual_filter_defaults(
            query_plan,
            state=callback_context.state,
            query_text=getattr(routing_unit, "normalized_user_query", None),
        )
        query_plan.filters.listing_type = ListingType.SALE
        logger.info(
            "Buyer-matching query pipeline | stage=parsed_query_plan | user_id=%s | session_id=%s | "
            "raw_output=%s | query_plan=%s",
            metadata["user_id"],
            metadata["session_id"],
            preview_text(raw_output),
            summarize_query_plan(query_plan),
        )

        candidate_payload = None
        if query_plan.reference_listing_id is not None:
            candidate_payload = find_candidate_for_listing_reference(
                callback_context.state,
                listing_id=query_plan.reference_listing_id,
                preferred_intent=PrimaryIntent.BUYER_MATCHING,
            )

        process_result, resolution_mode = self._resolve_process_result_with_mode(
            query_plan,
            interaction_mode=routing_unit.interaction_mode if routing_unit is not None else None,
            candidate_payload=candidate_payload,
        )
        callback_context.state[BUYER_MATCHING_QUERY_PLAN_STATE_KEY] = query_plan.model_dump(mode="json")
        callback_context.state[BUYER_MATCHING_ATTACHMENTS_STATE_KEY] = self._build_process_result_attachments(
            process_result
        )
        callback_context.state[BUYER_MATCHING_PROCESS_RESULT_STATE_KEY] = process_result.model_dump(mode="json")
        logger.info(
            "Buyer-matching query pipeline | stage=resolved_process_result | user_id=%s | session_id=%s | "
            "resolution_mode=%s | interaction_mode=%s | reference_requested=%s | "
            "reference_candidate_found=%s | reference_listing_id=%s | query_plan=%s | process_result=%s",
            metadata["user_id"],
            metadata["session_id"],
            resolution_mode,
            routing_unit.interaction_mode.value if routing_unit is not None else "-",
            bool(query_plan.reference_listing_id is not None),
            candidate_payload is not None,
            query_plan.reference_listing_id or "-",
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
                app_name=BUYER_MATCHING_QUERY_APP_NAME,
                user_id=user_id,
                session_id=session_id,
            )
            if not session:
                return self._build_generic_fallback_process_result().model_dump(mode="json")

            process_result_payload = session.state.get(BUYER_MATCHING_PROCESS_RESULT_STATE_KEY)
            if not process_result_payload:
                if has_intent_routing_output(session.state) and not find_matching_routing_unit(
                    session.state,
                    PrimaryIntent.BUYER_MATCHING,
                ):
                    return None
                return self._build_generic_fallback_process_result().model_dump(mode="json")
            return process_result_payload
        except Exception:
            logger.exception("Buyer-matching query process_message failed.")
            return None


async def test() -> None:
    agent = BuyerMatchingAgent(enable_exact_caching=False, enable_tracing=False)
    user_id = str(uuid4())
    session_id = str(uuid4())

    print("Buyer Matching Query Agent Test - Type your message (empty line to exit):")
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

        print("\n======= BUYER MATCHING QUERY RESULT =======")
        print(json.dumps(response, ensure_ascii=False, indent=2))
        print("==========================================\n")


if __name__ == "__main__":
    import asyncio

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

    asyncio.run(test())
