import logging
from collections.abc import Mapping
from pathlib import Path
from typing import Any
from uuid import uuid4

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from src.agents.baselines import AgentConfig, BaseAgent
from src.agents.baselines.base_sequential_agent import BaseSequentialAgent, SequentialAgentConfig
from src.agents.baselines.base_sequential_runtime import BaseSequentialRuntime
from src.agents.baselines.session_service import get_or_create_session
from src.agents.playbook_guidance_agent import PlaybookGuidanceAgent
from src.agents.prompt_utils import (
    build_state_toon_instruction_provider,
    build_static_instruction_template_context,
)
from src.constants import (
    CUSTOMER_INFO_COLLECTOR_AGENT_APP_NAME,
    CUSTOMER_INFO_COLLECTOR_MODEL_NAME,
    CUSTOMER_INFO_EXTRACTION_RESULT_STATE_KEY,
    MODEL_PURPOSE_REASONING,
    PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY,
    SEGMENT_SIGNAL_DETECTION_RESULT_STATE_KEY,
    SEGMENT_SIGNAL_DETECTOR_MODEL_NAME,
)
from src.schemas.customer_info import (
    CollectorStateSnapshot,
    CustomerInfoExtractionResult,
    SegmentSignalExtractionResult,
)
from src.services.customer_info_service import CustomerInfoService
from src.services.playbook_dmn_service import PlaybookDMNService
from src.services.segment_dmn_service import SegmentDMNService
from src.services.stage_detector_service import StageDetectorService
from src.utils.file_utils import read_markdown_file
from src.utils.logging_utils import preview_text

logger = logging.getLogger(__name__)


class _CustomerInfoPatchAgent(BaseAgent[CustomerInfoExtractionResult]):
    """Collect customer-info patches from the latest turn."""

    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._stage_detector_service = StageDetectorService()
        base_path = Path(__file__).parent / "prompts"
        instruction_template = read_markdown_file(
            base_path / "instructions" / f"{CUSTOMER_INFO_COLLECTOR_MODEL_NAME}.md"
        )

        config = AgentConfig[CustomerInfoExtractionResult](
            model_name=CUSTOMER_INFO_COLLECTOR_MODEL_NAME,
            model_purpose=MODEL_PURPOSE_REASONING,
            description_path=base_path / "descriptions" / f"{CUSTOMER_INFO_COLLECTOR_MODEL_NAME}.md",
            static_instruction_path=base_path / "static_instructions" / f"{CUSTOMER_INFO_COLLECTOR_MODEL_NAME}.md",
            instruction_path=base_path / "instructions" / f"{CUSTOMER_INFO_COLLECTOR_MODEL_NAME}.md",
            instruction_provider=build_state_toon_instruction_provider(
                instruction_template,
                payload_extractors={
                    "{current_known_customer_info?}": lambda state: CustomerInfoService.normalize_customer_info(
                        state.get(CustomerInfoService.CUSTOMER_INFO_STATE_KEY)
                    ),
                },
            ),
            temperature=0.1,
            top_p=0.8,
            top_k=20,
            max_output_tokens=1200,
            enable_thinking=False,
            structured_output=CustomerInfoExtractionResult,
            structured_output_key=CUSTOMER_INFO_EXTRACTION_RESULT_STATE_KEY,
            static_instruction_template_context=build_static_instruction_template_context(
                schema_model=CustomerInfoExtractionResult,
                output_key=CUSTOMER_INFO_EXTRACTION_RESULT_STATE_KEY,
            ),
            after_model_callback=[self._after_model_callback],
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )

        super().__init__(config)

    def _parse_response_payload(self, llm_response: LlmResponse) -> CustomerInfoExtractionResult | None:
        raw_content = getattr(llm_response, "content", None)
        parts = getattr(raw_content, "parts", None) or []
        if not parts:
            return None

        raw_output = getattr(parts[0], "text", None)
        if not isinstance(raw_output, str) or not raw_output.strip():
            return None

        try:
            return self.parse_structured_output(raw_output)
        except Exception:
            logger.exception("Failed to parse customer-info collector structured output.")
            return None

    def _after_model_callback(
        self,
        callback_context: CallbackContext,
        llm_response: LlmResponse,
    ) -> None:
        if getattr(llm_response, "partial", False):
            return

        extraction_result = self._parse_response_payload(llm_response)
        callback_context.state[CUSTOMER_INFO_EXTRACTION_RESULT_STATE_KEY] = (
            extraction_result.model_dump(mode="json") if extraction_result is not None else None
        )

        CustomerInfoService.merge_extraction_result_into_state(
            state=callback_context.state,
            extraction_result=extraction_result,
        )
        current_stage = self._stage_detector_service.detect_stage(
            payload=CustomerInfoService.build_stage_detector_payload_from_state(callback_context.state),
            current_stage=CustomerInfoService.get_current_stage_from_state(callback_context.state),
        )
        CustomerInfoService.set_current_stage_in_state(
            callback_context.state,
            current_stage=current_stage,
        )
        CustomerInfoService.set_current_status_in_state(
            callback_context.state,
            current_status=self._stage_detector_service.resolve_status_for_stage(current_stage),
        )


class SegmentSignalDetectorAgent(BaseAgent[SegmentSignalExtractionResult]):
    """Extract segment DMN enum signals from the latest turn and run segment/playbook DMNs."""

    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._segment_dmn_service = SegmentDMNService()
        self._playbook_dmn_service = PlaybookDMNService()
        base_path = Path(__file__).parent / "prompts"
        instruction_template = read_markdown_file(
            base_path / "instructions" / f"{SEGMENT_SIGNAL_DETECTOR_MODEL_NAME}.md"
        )

        config = AgentConfig[SegmentSignalExtractionResult](
            model_name=SEGMENT_SIGNAL_DETECTOR_MODEL_NAME,
            model_purpose=MODEL_PURPOSE_REASONING,
            description_path=base_path / "descriptions" / f"{SEGMENT_SIGNAL_DETECTOR_MODEL_NAME}.md",
            static_instruction_path=base_path / "static_instructions" / f"{SEGMENT_SIGNAL_DETECTOR_MODEL_NAME}.md",
            instruction_path=base_path / "instructions" / f"{SEGMENT_SIGNAL_DETECTOR_MODEL_NAME}.md",
            instruction_provider=build_state_toon_instruction_provider(
                instruction_template,
                payload_extractors={
                    "{current_purpose?}": lambda state: (
                        CustomerInfoService.build_segment_signal_prompt_context_from_state(state).get("current_purpose")
                    ),
                    "{current_segment_answers?}": lambda state: (
                        CustomerInfoService.build_segment_signal_prompt_context_from_state(state).get(
                            "current_segment_answers"
                        )
                    ),
                    "{current_segment_question?}": lambda state: (
                        CustomerInfoService.build_segment_signal_prompt_context_from_state(state).get(
                            "current_segment_question"
                        )
                    ),
                    "{current_answer_options?}": lambda state: (
                        CustomerInfoService.build_segment_signal_prompt_context_from_state(state).get(
                            "current_answer_options"
                        )
                    ),
                },
            ),
            temperature=0.0,
            top_p=0.8,
            top_k=20,
            max_output_tokens=1000,
            enable_thinking=False,
            structured_output=SegmentSignalExtractionResult,
            structured_output_key=SEGMENT_SIGNAL_DETECTION_RESULT_STATE_KEY,
            static_instruction_template_context=build_static_instruction_template_context(
                schema_model=SegmentSignalExtractionResult,
                output_key=SEGMENT_SIGNAL_DETECTION_RESULT_STATE_KEY,
            ),
            before_model_callback=[self._before_model_callback],
            after_model_callback=[self._after_model_callback],
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )

        super().__init__(config)

    def _parse_response_payload(self, llm_response: LlmResponse) -> SegmentSignalExtractionResult | None:
        raw_content = getattr(llm_response, "content", None)
        parts = getattr(raw_content, "parts", None) or []
        if not parts:
            return None

        raw_output = getattr(parts[0], "text", None)
        if not isinstance(raw_output, str) or not raw_output.strip():
            return None

        try:
            return self.parse_structured_output(raw_output)
        except Exception:
            logger.exception("Failed to parse segment-signal detector structured output.")
            return None

    @staticmethod
    def _store_segment_output(callback_context: CallbackContext, segment_output: dict[str, Any] | None) -> None:
        callback_context.state[CustomerInfoService.SEGMENT_OUTPUT_STATE_KEY] = segment_output or None
        if not isinstance(segment_output, dict):
            return

        segment_main = segment_output.get("main_segment") or segment_output.get("current_stage")
        segment_status = segment_output.get("sub_segment") or segment_output.get("current_status")
        if isinstance(segment_main, str) and segment_main.strip():
            callback_context.state[CustomerInfoService.SEGMENT_MAIN_STATE_KEY] = segment_main.strip().upper()
        if isinstance(segment_status, str) and segment_status.strip():
            callback_context.state[CustomerInfoService.SEGMENT_SUB_STATE_KEY] = segment_status.strip()
            callback_context.state[CustomerInfoService.SEGMENT_STATUS_STATE_KEY] = segment_status.strip()

    @staticmethod
    def _summarize_playbook_cta_hint(playbook_output: Any) -> tuple[int, str]:
        if not isinstance(playbook_output, Mapping):
            return 0, "-"

        normalized_cta_hint = CustomerInfoService.normalize_playbook_cta_hint(playbook_output.get("cta_hint"))
        if not normalized_cta_hint:
            return 0, "-"

        rendered_options: list[str] = []
        for index, option in enumerate(normalized_cta_hint):
            if not isinstance(option, Mapping):
                rendered_options.append(preview_text(option, max_length=80))
                continue

            option_id = option.get("option_id") or f"option_{index + 1}"
            option_label = option.get("name") or option.get("label") or option.get("text") or option.get("title")
            rendered_options.append(f"{preview_text(option_id, max_length=40)}:{preview_text(option_label)}")

        return len(normalized_cta_hint), "; ".join(rendered_options) if rendered_options else "-"

    def _run_segment_and_playbook_dmns(self, callback_context: CallbackContext) -> None:
        """Run segment & playbook DMN engines. Called in before_model_callback so
        the DMN results are always available — even when the LLM call is served
        from exact-cache and after_model_callback is skipped."""
        logger.info("SegmentSignalDetector: starting DMN calls")
        if CustomerInfoService.has_segment_detector_input_from_state(callback_context.state):
            segment_payload = CustomerInfoService.build_segment_detector_payload_from_state(callback_context.state)
            segment_output = self._segment_dmn_service.detect_segment(payload=segment_payload)
            self._store_segment_output(callback_context, segment_output)
            logger.info("SegmentSignalDetector: segment DMN done | output=%s", segment_output)

        playbook_output = self._playbook_dmn_service.detect_playbook(
            payload=CustomerInfoService.build_playbook_payload_from_state(callback_context.state),
        )
        CustomerInfoService.store_playbook_output_in_state(callback_context.state, playbook_output)
        stored_playbook_output = callback_context.state.get(CustomerInfoService.PLAYBOOK_OUTPUT_STATE_KEY)
        cta_count, cta_options = self._summarize_playbook_cta_hint(stored_playbook_output)
        logger.info(
            "SegmentSignalDetector: playbook DMN done | question_code=%s | answer_hint=%s | "
            "cta_count=%s | cta_options=%s",
            stored_playbook_output.get("question_code") if isinstance(stored_playbook_output, dict) else None,
            preview_text(
                stored_playbook_output.get("answer_hint") if isinstance(stored_playbook_output, dict) else None
            ),
            cta_count,
            cta_options,
        )

    def _before_model_callback(
        self,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ) -> None:
        """Always run DMN calls before the LLM model call.

        This ensures segment & playbook DMN results are written to state
        regardless of whether the LLM response comes from exact-cache or
        a fresh model invocation.
        """
        del llm_request  # unused
        try:
            self._run_segment_and_playbook_dmns(callback_context)
        except Exception:
            logger.exception("SegmentSignalDetector: DMN calls failed in before_model_callback")

    def _after_model_callback(
        self,
        callback_context: CallbackContext,
        llm_response: LlmResponse,
    ) -> None:
        if getattr(llm_response, "partial", False):
            return

        segment_signal_result = self._parse_response_payload(llm_response)
        callback_context.state[SEGMENT_SIGNAL_DETECTION_RESULT_STATE_KEY] = (
            segment_signal_result.model_dump(mode="json") if segment_signal_result is not None else None
        )
        CustomerInfoService.merge_segment_signal_result_into_state(
            state=callback_context.state,
            segment_signal_result=segment_signal_result,
        )
        try:
            # Recompute DMN outputs after the latest LLM-derived enums are merged into state.
            self._run_segment_and_playbook_dmns(callback_context)
        except Exception:
            logger.exception("SegmentSignalDetector: DMN calls failed in after_model_callback")


class CustomerInfoCollectorAgent(BaseSequentialAgent):
    """Sequential collector: customer-info extraction first, segment-signal extraction second."""

    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseSequentialRuntime | None = None
        self._customer_info_patch_agent = _CustomerInfoPatchAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._segment_signal_detector_agent = SegmentSignalDetectorAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._playbook_guidance_agent = PlaybookGuidanceAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )

        self._stage_detector_service = self._customer_info_patch_agent._stage_detector_service
        self._segment_dmn_service = self._segment_signal_detector_agent._segment_dmn_service
        self._playbook_dmn_service = self._segment_signal_detector_agent._playbook_dmn_service
        self.instruction_provider = self._customer_info_patch_agent.instruction_provider

        super().__init__(
            SequentialAgentConfig(
                name=self.__class__.__name__,
                agents=[
                    self._customer_info_patch_agent,
                    self._segment_signal_detector_agent,
                    self._playbook_guidance_agent,
                ],
                before_agent_callback=[self._before_collector_callback],
            )
        )

    def _before_collector_callback(
        self,
        callback_context: CallbackContext,
    ) -> types.Content | None:
        """Skip the entire CustomerInfoCollector pipeline when qna_mode is active."""
        if callback_context.state.get("qna_mode", False):
            logger.info(
                "[CustomerInfoCollector] qna_mode=True → skipping all sub-agents "
                "(CustomerInfoPatch, SegmentSignalDetector, PlaybookGuidance)."
            )
            return types.Content(
                role="model",
                parts=[types.Part(text="CustomerInfoCollectorAgent skipped — qna_mode active.")],
            )
        return None

    def refresh_prompt_resources(self) -> None:
        self._customer_info_patch_agent.refresh_prompt_resources()
        self._segment_signal_detector_agent.refresh_prompt_resources()
        self._playbook_guidance_agent.refresh_prompt_resources()
        self.instruction_provider = self._customer_info_patch_agent.instruction_provider

    @staticmethod
    def _build_persisted_state_delta(state: dict[str, Any]) -> dict[str, Any]:
        public_state_keys = (
            CustomerInfoService.CUSTOMER_INFO_STATE_KEY,
            CustomerInfoService.HAS_PRODUCT_INQUIRY_STATE_KEY,
            CustomerInfoService.HAS_SCHEDULED_STATE_KEY,
            CustomerInfoService.HAS_COMMIT_SIGNAL_STATE_KEY,
            CustomerInfoService.CURRENT_STAGE_STATE_KEY,
            CustomerInfoService.CURRENT_STATUS_STATE_KEY,
            CustomerInfoService.PLAYBOOK_OUTPUT_STATE_KEY,
            CustomerInfoService.PLAYBOOK_LAST_QUESTION_CODE_STATE_KEY,
            CustomerInfoService.SEGMENT_MAIN_STATE_KEY,
            CustomerInfoService.SEGMENT_SUB_STATE_KEY,
            CustomerInfoService.SEGMENT_STATUS_STATE_KEY,
            CustomerInfoService.SEGMENT_OUTPUT_STATE_KEY,
            CustomerInfoService.SEGMENT_ANSWERS_STATE_KEY,
            *CustomerInfoService.SEGMENT_BOOLEAN_KEYS,
            PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY,
        )
        return {state_key: state.get(state_key) for state_key in public_state_keys if state_key in state}

    def _parse_response_payload(self, llm_response: LlmResponse) -> CustomerInfoExtractionResult | None:
        return self._customer_info_patch_agent._parse_response_payload(llm_response)

    def _after_model_callback(
        self,
        callback_context: CallbackContext,
        llm_response: LlmResponse,
    ) -> None:
        self._customer_info_patch_agent._after_model_callback(callback_context, llm_response)

    def _get_runtime(self) -> BaseSequentialRuntime:
        if self._runtime is None:
            self._runtime = BaseSequentialRuntime(
                app_name=CUSTOMER_INFO_COLLECTOR_AGENT_APP_NAME,
                root_agent=self,
                streaming=False,
            )
        return self._runtime

    @staticmethod
    def _build_state_snapshot(session_state: dict[str, Any]) -> CollectorStateSnapshot:
        return CustomerInfoService.build_state_snapshot_from_mapping(
            CustomerInfoCollectorAgent._build_persisted_state_delta(session_state)
        )

    async def collect_message(
        self,
        *,
        message: str,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> CollectorStateSnapshot | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())
        collector_session_id = CustomerInfoService.build_collector_session_id(session_id)

        try:
            async for _event in self._get_runtime().run_async(
                user_id=user_id,
                session_id=collector_session_id,
                message=message.strip(),
            ):
                continue

            session = await get_or_create_session(
                self._get_runtime().session_service,
                app_name=CUSTOMER_INFO_COLLECTOR_AGENT_APP_NAME,
                user_id=user_id,
                session_id=collector_session_id,
            )
            if session is None:
                logger.warning(
                    "Collector session unavailable | user_id=%s | session_id=%s",
                    user_id,
                    collector_session_id,
                )
                return None

            return self._build_state_snapshot(dict(getattr(session, "state", {}) or {}))
        except Exception as exc:
            logger.exception("Error in CustomerInfoCollectorAgent.collect_message: %s", exc)
            return None
