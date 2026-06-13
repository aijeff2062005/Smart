import logging
from collections.abc import Awaitable, Callable, Mapping, Set
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from google.adk.events.event import Event
from google.adk.events.event_actions import EventActions
from google.adk.agents.callback_context import CallbackContext

from src.agents.baselines.base_parallel_agent import BaseParallelAgent, ParallelAgentConfig
from src.agents.baselines.base_sequential_agent import BaseSequentialAgent, SequentialAgentConfig
from src.agents.baselines.base_sequential_runtime import BaseSequentialRuntime
from src.agents.baselines.session_service import (
    append_event_with_session_retry,
    get_or_create_session,
    get_session_lock,
)
from src.agents.chatbot_qa_agent import ChatbotQAAgent
from src.agents.customer_info_collector_agent import CustomerInfoCollectorAgent
from src.agents.response_composer_agent import ResponseComposerAgent
from src.agents.structured_outputs.chatbot_qa import ChatbotQAResponse
from src.agents.structured_outputs.intent_routing_agent import IntentRoutingOutput
from src.configs.commons import Role
from src.constants import (
    AGENT_X_AGENT_APP_NAME,
    ANONYMOUS_LAST_FREE_TURN_WARNING_TEXT,
    BUYER_MATCHING_PROCESS_RESULT_STATE_KEY,
    BUYER_MATCHING_ATTACHMENTS_STATE_KEY,
    CHATBOT_QA_AGENT_APP_NAME,
    INTENT_ROUTING_OUTPUT_STATE_KEY,
    INTERESTED_PROPERTY_IDS_STATE_KEY,
    PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY,
    PROPERTY_DETAIL_ATTACHMENTS_STATE_KEY,
    PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY,
    RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY,
    RESPONSE_COMPOSER_MODEL_NAME,
)
from src.schemas.customer_info import AgentXResponseStateSnapshot, CustomerInfoResponse
from src.services.customer_info_service import CustomerInfoService
from src.services.greeting_service import GreetingService
from src.services.session_greeting_orchestrator import GreetingDecision, SessionGreetingOrchestrator
from src.utils.anonymous_access_utils import build_finalize_anonymous_quota_state_delta
from src.utils.property_filter_normalization_utils import extract_budget_value_from_text
from src.utils.streaming_utils import compute_text_delta, extract_event_text, is_streaming_text_event

logger = logging.getLogger(__name__)


class AgentXParallelFanoutAgent(BaseParallelAgent):
    """Parallel fanout for AgentX first stage: ChatbotQA + CustomerInfoCollector."""

    def __init__(
        self,
        chatbot_qa_agent: ChatbotQAAgent,
        customer_info_collector_agent: CustomerInfoCollectorAgent,
    ):
        self._chatbot_qa_agent = chatbot_qa_agent
        self._customer_info_collector_agent = customer_info_collector_agent
        super().__init__(
            ParallelAgentConfig(
                name=self.__class__.__name__,
                agents=[
                    self._chatbot_qa_agent,
                    self._customer_info_collector_agent,
                ],
            )
        )

    def refresh_prompt_resources(self) -> None:
        self._chatbot_qa_agent.refresh_prompt_resources()
        self._customer_info_collector_agent.refresh_prompt_resources()


class AgentX(BaseSequentialAgent):
    """Root orchestrator: sequential(parallel(QA + collector) -> ResponseComposer)."""

    def __init__(
        self,
        chatbot_qa_agent: ChatbotQAAgent | None = None,
        customer_info_collector_agent: CustomerInfoCollectorAgent | None = None,
        response_composer_agent: ResponseComposerAgent | None = None,
        greeting_service: GreetingService | None = None,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseSequentialRuntime | None = None
        self._streaming_runtime: BaseSequentialRuntime | None = None
        self._chatbot_qa_agent = chatbot_qa_agent or ChatbotQAAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._customer_info_collector_agent = customer_info_collector_agent or CustomerInfoCollectorAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._response_composer_agent = response_composer_agent or ResponseComposerAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._greeting_service = greeting_service or GreetingService()
        self._parallel_fanout_agent = AgentXParallelFanoutAgent(
            chatbot_qa_agent=self._chatbot_qa_agent,
            customer_info_collector_agent=self._customer_info_collector_agent,
        )

        super().__init__(
            SequentialAgentConfig(
                name=self.__class__.__name__,
                agents=[
                    self._parallel_fanout_agent,
                    self._response_composer_agent,
                ],
                after_agent_callback=[self._after_agent_callback],
            )
        )

    def refresh_prompt_resources(self) -> None:
        self._parallel_fanout_agent.refresh_prompt_resources()
        self._response_composer_agent.refresh_prompt_resources()

    def _get_runtime(self, streaming: bool = False) -> BaseSequentialRuntime:
        runtime = self._streaming_runtime if streaming else self._runtime
        if runtime is None:
            runtime = BaseSequentialRuntime(
                app_name=AGENT_X_AGENT_APP_NAME,
                session_app_name=CHATBOT_QA_AGENT_APP_NAME,
                root_agent=self,
                streaming=streaming,
                enable_backlog_batching=not streaming,
            )
            if streaming:
                self._streaming_runtime = runtime
            else:
                self._runtime = runtime
        return runtime

    @staticmethod
    def _build_agent_response(session_state: dict[str, Any]) -> ChatbotQAResponse | None:
        return ChatbotQAAgent._build_agent_response(session_state)

    @staticmethod
    def _resolve_streaming_authors(
        routing_output: IntentRoutingOutput | None,
        *,
        has_playbook_guidance: bool = False,
    ) -> Set[str] | None:
        if routing_output is None or not routing_output.routing_units:
            return None
        if routing_output.skip_downstream_response:
            return {RESPONSE_COMPOSER_MODEL_NAME} if has_playbook_guidance else None

        return {RESPONSE_COMPOSER_MODEL_NAME}

    async def _load_session_state(
        self,
        *,
        user_id: str,
        session_id: str,
        streaming: bool = False,
    ) -> dict[str, Any]:
        session = await get_or_create_session(
            self._get_runtime(streaming=streaming).session_service,
            app_name=CHATBOT_QA_AGENT_APP_NAME,
            user_id=user_id,
            session_id=session_id,
        )
        return dict(getattr(session, "state", {}) or {}) if session is not None else {}

    @staticmethod
    def _extract_candidate_ids_from_process_result(process_result_payload: Any) -> list[str]:
        if not isinstance(process_result_payload, Mapping):
            return []

        semantic_resolution = process_result_payload.get("semantic_resolution")
        if not isinstance(semantic_resolution, Mapping):
            return []

        candidates = semantic_resolution.get("candidates")
        if not isinstance(candidates, list):
            return []

        resolved_ids: list[str] = []
        seen_ids: set[str] = set()
        for candidate in candidates:
            if not isinstance(candidate, Mapping):
                continue
            raw_id = candidate.get("id")
            if raw_id is None:
                continue
            candidate_id = str(raw_id).strip()
            if not candidate_id or candidate_id in seen_ids:
                continue
            seen_ids.add(candidate_id)
            resolved_ids.append(candidate_id)
        return resolved_ids

    @classmethod
    def _resolve_interested_property_ids(cls, session_state: Mapping[str, Any]) -> list[str]:
        buyer_ids = cls._extract_candidate_ids_from_process_result(
            session_state.get(BUYER_MATCHING_PROCESS_RESULT_STATE_KEY)
        )
        if buyer_ids:
            return buyer_ids

        property_detail_ids = cls._extract_candidate_ids_from_process_result(
            session_state.get(PROPERTY_DETAIL_PROCESS_RESULT_STATE_KEY)
        )
        if property_detail_ids:
            return property_detail_ids

        return []

    @classmethod
    def _build_response_customer_info(cls, session_state: Mapping[str, Any]) -> CustomerInfoResponse | None:
        customer_info = CustomerInfoService.normalize_customer_info(session_state.get("customer_info"))
        if customer_info is None:
            return None

        return CustomerInfoResponse(
            name=customer_info.name,
            phone=customer_info.phone,
            email=customer_info.email,
            budget=extract_budget_value_from_text(customer_info.budget),
            purpose=customer_info.purpose,
            location=customer_info.location,
            timeline=customer_info.timeline,
        )

    @staticmethod
    def _build_response_state(session_state: dict[str, Any]) -> dict[str, Any]:
        snapshot = CustomerInfoService.build_state_snapshot_from_mapping(session_state)
        response_snapshot = AgentXResponseStateSnapshot(
            customer_info=AgentX._build_response_customer_info(session_state),
            current_stage=snapshot.current_stage,
            current_status=snapshot.current_status,
            latest_segments=snapshot.latest_segments,
            interested_property_id=AgentX._resolve_interested_property_ids(session_state),
        )
        response_state = response_snapshot.model_dump(mode="json")
        for key in ("customer_info", "current_stage", "current_status", "latest_segments"):
            if response_state.get(key) is None:
                response_state.pop(key, None)
        return response_state

    async def _persist_interested_property_ids(
        self,
        *,
        session_state: dict[str, Any],
        user_id: str,
        session_id: str,
        streaming: bool = False,
    ) -> None:
        interested_property_ids = self._resolve_interested_property_ids(session_state)
        if session_state.get(INTERESTED_PROPERTY_IDS_STATE_KEY) == interested_property_ids:
            return

        state_event = Event(
            author=Role.USER,
            actions=EventActions(
                state_delta={
                    INTERESTED_PROPERTY_IDS_STATE_KEY: interested_property_ids,
                }
            ),
        )
        try:
            async with get_session_lock(
                app_name=CHATBOT_QA_AGENT_APP_NAME,
                user_id=user_id,
                session_id=session_id,
            ):
                await append_event_with_session_retry(
                    self._get_runtime(streaming=streaming).session_service,
                    app_name=CHATBOT_QA_AGENT_APP_NAME,
                    user_id=user_id,
                    session_id=session_id,
                    event=state_event,
                )
        except Exception:
            logger.exception(
                "Failed to persist interested_property_id state | user_id=%s | session_id=%s",
                user_id,
                session_id,
            )
            return

        session_state[INTERESTED_PROPERTY_IDS_STATE_KEY] = interested_property_ids

    @staticmethod
    def _append_last_free_turn_warning(response_text: str | None) -> str:
        base_text = (response_text or "").strip()
        if not base_text:
            return ANONYMOUS_LAST_FREE_TURN_WARNING_TEXT
        if ANONYMOUS_LAST_FREE_TURN_WARNING_TEXT in base_text:
            return base_text
        return f"{base_text}\n\n{ANONYMOUS_LAST_FREE_TURN_WARNING_TEXT}"

    def _after_agent_callback(self, callback_context: CallbackContext) -> None:
        if self._build_agent_response(callback_context.state) is None:
            return

        quota_state_delta, is_last_free_turn = build_finalize_anonymous_quota_state_delta(
            callback_context.state,
            now=datetime.now(UTC),
        )
        if quota_state_delta is None:
            return

        callback_context.state.update(quota_state_delta)
        if not is_last_free_turn:
            return

        callback_context.state[RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY] = self._append_last_free_turn_warning(
            callback_context.state.get(RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY)
        )

    async def get_response_state(
        self,
        *,
        user_id: str,
        session_id: str,
    ) -> dict[str, Any]:
        session_state = await self._load_session_state(user_id=user_id, session_id=session_id)
        return self._build_response_state(session_state)

    async def update_state(
        self,
        *,
        user_id: str,
        session_id: str,
        state_delta: dict[str, Any],
    ) -> dict[str, Any]:
        if not state_delta:
            return await self.get_response_state(user_id=user_id, session_id=session_id)

        state_event = Event(
            author=Role.USER,
            actions=EventActions(state_delta=state_delta),
        )
        try:
            async with get_session_lock(
                app_name=CHATBOT_QA_AGENT_APP_NAME,
                user_id=user_id,
                session_id=session_id,
            ):
                await append_event_with_session_retry(
                    self._get_runtime().session_service,
                    app_name=CHATBOT_QA_AGENT_APP_NAME,
                    user_id=user_id,
                    session_id=session_id,
                    event=state_event,
                )
        except Exception:
            logger.exception("Failed to update state | user_id=%s | session_id=%s", user_id, session_id)
            raise

        return await self.get_response_state(user_id=user_id, session_id=session_id)

    async def resolve_first_contact_greeting(
        self,
        *,
        user_id: str,
        session_id: str,
        customer_info: dict[str, Any] | None = None,
        local_timestamp: datetime | None = None,
    ) -> GreetingDecision:
        orchestrator = SessionGreetingOrchestrator(
            session_service=self._get_runtime().session_service,
            app_name=CHATBOT_QA_AGENT_APP_NAME,
            greeting_service=self._greeting_service,
        )
        return await orchestrator.resolve_first_contact(
            user_id=user_id,
            session_id=session_id,
            customer_info=customer_info,
            local_timestamp=local_timestamp,
        )

    async def get_first_contact_greeting(
        self,
        *,
        user_id: str,
        session_id: str,
        customer_info: dict[str, Any] | None = None,
        local_timestamp: datetime | None = None,
    ) -> str | None:
        decision = await self.resolve_first_contact_greeting(
            user_id=user_id,
            session_id=session_id,
            customer_info=customer_info,
            local_timestamp=local_timestamp,
        )
        return decision.message if decision.should_greet else None

    async def process_message(
        self,
        *,
        message: str,
        user_id: str | None = None,
        session_id: str | None = None,
        state_updates: dict[str, Any] | None = None,
    ) -> ChatbotQAResponse | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())

        try:
            async for _event in self._get_runtime().run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
                state_updates=state_updates,
            ):
                continue

            session_state = await self._load_session_state(user_id=user_id, session_id=session_id)
            await self._persist_interested_property_ids(
                session_state=session_state,
                user_id=user_id,
                session_id=session_id,
            )
            agent_response = self._build_agent_response(session_state)
            logger.info(
                "AgentX sequential flow done | user_id=%s | session_id=%s | session_app_name=%s | "
                "has_routing=%s | has_extra_data=%s | has_playbook_guidance=%s | "
                "property_detail_attachment_count=%s | buyer_matching_attachment_count=%s | final_attachment_count=%s",
                user_id,
                session_id,
                CHATBOT_QA_AGENT_APP_NAME,
                INTENT_ROUTING_OUTPUT_STATE_KEY in session_state,
                "extra_data" in session_state,
                PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY in session_state,
                len(session_state.get(PROPERTY_DETAIL_ATTACHMENTS_STATE_KEY) or []),
                len(session_state.get(BUYER_MATCHING_ATTACHMENTS_STATE_KEY) or []),
                len(agent_response.extra_data.get("attachments", [])) if agent_response is not None else 0,
            )
            if agent_response is not None:
                await self._chatbot_qa_agent._persist_conversation_unit_memory(
                    session_state=session_state,
                    user_id=user_id,
                    session_id=session_id,
                )
            return agent_response
        except Exception:
            logger.exception(
                "AgentX process_message failed | user_id=%s | session_id=%s",
                user_id,
                session_id,
            )
            return None

    async def stream_message(
        self,
        *,
        message: str,
        on_text_delta: Callable[[str], Awaitable[None]],
        user_id: str | None = None,
        session_id: str | None = None,
        state_updates: dict[str, Any] | None = None,
    ) -> ChatbotQAResponse | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())

        try:
            full_text = ""
            allowed_authors: Set[str] | None = None

            async for event in self._get_runtime(streaming=True).run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
                state_updates=state_updates,
            ):
                if not is_streaming_text_event(event):
                    continue

                event_text = extract_event_text(event)
                if event_text is None:
                    continue

                # Resolve once routing/playbook is available in state.
                if allowed_authors is None:
                    session_state = await self._load_session_state(
                        user_id=user_id,
                        session_id=session_id,
                        streaming=True,
                    )
                    routing_payload = session_state.get(INTENT_ROUTING_OUTPUT_STATE_KEY)
                    routing_output = IntentRoutingOutput.model_validate(routing_payload) if routing_payload else None
                    playbook_guidance = session_state.get(PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY)
                    has_playbook_guidance = isinstance(playbook_guidance, str) and bool(playbook_guidance.strip())
                    allowed_authors = self._resolve_streaming_authors(
                        routing_output,
                        has_playbook_guidance=has_playbook_guidance,
                    )
                    if allowed_authors is None:
                        continue

                if getattr(event, "author", None) not in allowed_authors:
                    # Playbook guidance may be written slightly later; retry author resolution once.
                    session_state = await self._load_session_state(
                        user_id=user_id,
                        session_id=session_id,
                        streaming=True,
                    )
                    routing_payload = session_state.get(INTENT_ROUTING_OUTPUT_STATE_KEY)
                    routing_output = IntentRoutingOutput.model_validate(routing_payload) if routing_payload else None
                    playbook_guidance = session_state.get(PLAYBOOK_GUIDANCE_RESPONSE_STATE_KEY)
                    has_playbook_guidance = isinstance(playbook_guidance, str) and bool(playbook_guidance.strip())
                    refreshed_authors = self._resolve_streaming_authors(
                        routing_output,
                        has_playbook_guidance=has_playbook_guidance,
                    )
                    if refreshed_authors is not None:
                        allowed_authors = refreshed_authors
                    if getattr(event, "author", None) not in allowed_authors:
                        continue

                delta_text, full_text = compute_text_delta(full_text, event_text)
                if delta_text:
                    await on_text_delta(delta_text)

            session_state = await self._load_session_state(
                user_id=user_id,
                session_id=session_id,
                streaming=True,
            )
            await self._persist_interested_property_ids(
                session_state=session_state,
                user_id=user_id,
                session_id=session_id,
                streaming=True,
            )
            agent_response = self._build_agent_response(session_state)
            if agent_response is None:
                return None

            await self._chatbot_qa_agent._persist_conversation_unit_memory(
                session_state=session_state,
                user_id=user_id,
                session_id=session_id,
                streaming=True,
            )

            final_response = agent_response.final_response or ""
            if final_response.strip():
                if not full_text.strip():
                    await on_text_delta(final_response)
                elif final_response.startswith(full_text):
                    missing_text = final_response[len(full_text) :]
                    if missing_text:
                        await on_text_delta(missing_text)

            return agent_response
        except Exception:
            logger.exception(
                "AgentX stream_message failed | user_id=%s | session_id=%s",
                user_id,
                session_id,
            )
            return None
