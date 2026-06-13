import io
import json
import logging
import sys
from collections.abc import Awaitable, Callable, Set
from pathlib import Path
from typing import Any
from uuid import uuid4

from google.adk.events.event import Event
from google.adk.events.event_actions import EventActions

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.agents.baselines.base_sequential_agent import BaseSequentialAgent, SequentialAgentConfig
from src.agents.baselines.base_sequential_runtime import BaseSequentialRuntime
from src.agents.baselines.session_service import (
    append_event_with_session_retry,
    get_or_create_session,
    get_session_lock,
)
from src.agents.callbacks.conversation_memory import build_updated_conversation_unit_memory
from src.agents.callbacks.orchestration_state import (
    build_response_extra_data_from_state,
    build_unit_responses_from_state,
)
from src.agents.structured_outputs.chatbot_qa import ChatbotQAResponse
from src.agents.structured_outputs.intent_routing_agent import IntentRoutingOutput, PrimaryIntent
from src.configs.commons import Role
from src.constants import (
    BUYER_MATCHING_RESPONSE_MODEL_NAME,
    CHATBOT_QA_AGENT_APP_NAME,
    CONVERSATION_UNIT_MEMORY_STATE_KEY,
    GENERAL_CONVERSATION_MODEL_NAME,
    INTENT_ROUTING_OUTPUT_STATE_KEY,
    LEASING_SUPPORTER_RESPONSE_MODEL_NAME,
    MARKET_INSIGHT_RESPONSE_MODEL_NAME,
    OUT_OF_SCOPE_MODEL_NAME,
    PROPERTY_DETAIL_RESPONSE_MODEL_NAME,
    RENTING_MATCHING_RESPONSE_MODEL_NAME,
    RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY,
    RESPONSE_COMPOSER_MODEL_NAME,
    SELLING_SUPPORTER_RESPONSE_MODEL_NAME,
)
from src.utils.streaming_utils import compute_text_delta, extract_event_text

if __package__ in (None, ""):
    from src.agents.domain_parallel_agent import DomainParallelAgent
    from src.agents.intent_routing_agent import IntentRoutingAgent
else:
    from .domain_parallel_agent import DomainParallelAgent
    from .intent_routing_agent import IntentRoutingAgent

logger = logging.getLogger(__name__)


class ChatbotQAAgent(BaseSequentialAgent):
    def __init__(
        self,
        intent_routing_agent: IntentRoutingAgent | None = None,
        domain_parallel_agent: DomainParallelAgent | None = None,
        response_composer_agent: Any | None = None,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseSequentialRuntime | None = None
        self._streaming_runtime: BaseSequentialRuntime | None = None
        self._response_composer_agent = response_composer_agent
        self._intent_routing_agent = intent_routing_agent or IntentRoutingAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._domain_parallel_agent = domain_parallel_agent or DomainParallelAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )

        super().__init__(
            SequentialAgentConfig(
                name=self.__class__.__name__,
                agents=[
                    self._intent_routing_agent,
                    self._domain_parallel_agent,
                ],
            )
        )

    def refresh_prompt_resources(self) -> None:
        self._intent_routing_agent.refresh_prompt_resources()
        self._domain_parallel_agent.refresh_prompt_resources()
        if self._response_composer_agent is not None:
            self._response_composer_agent.refresh_prompt_resources()

    def _get_runtime(self, streaming: bool = False) -> BaseSequentialRuntime:
        runtime = self._streaming_runtime if streaming else self._runtime
        if runtime is None:
            runtime = BaseSequentialRuntime(
                app_name=CHATBOT_QA_AGENT_APP_NAME,
                root_agent=self,
                streaming=streaming,
            )
            if streaming:
                self._streaming_runtime = runtime
            else:
                self._runtime = runtime
        return runtime

    @staticmethod
    def _join_unit_responses(unit_responses: list[str]) -> str | None:
        combined = "\n\n".join(response.strip() for response in unit_responses if response.strip())
        return combined or None

    @staticmethod
    def _build_agent_response(session_state: dict[str, Any]) -> ChatbotQAResponse | None:
        unit_responses = build_unit_responses_from_state(session_state)
        final_response = session_state.get(RESPONSE_COMPOSER_FINAL_RESPONSE_STATE_KEY)

        if not isinstance(final_response, str) or not final_response.strip():
            if not unit_responses:
                return None
            final_response = ChatbotQAAgent._join_unit_responses(
                [unit_response.assistant_response for unit_response in unit_responses]
            )

        return ChatbotQAResponse(
            extra_data=build_response_extra_data_from_state(session_state),
            unit_responses=unit_responses,
            final_response=final_response,
        )

    @staticmethod
    def _resolve_streaming_authors(
        routing_output: IntentRoutingOutput | None,
    ) -> Set[str] | None:
        if routing_output is None or not routing_output.routing_units:
            return None
        if routing_output.skip_downstream_response:
            return None

        if len(routing_output.routing_units) >= 2:
            return {RESPONSE_COMPOSER_MODEL_NAME}

        primary_intent = routing_output.routing_units[0].primary_intent
        if primary_intent == PrimaryIntent.BUYER_MATCHING:
            return {BUYER_MATCHING_RESPONSE_MODEL_NAME}
        if primary_intent == PrimaryIntent.RENTING_MATCHING:
            return {RENTING_MATCHING_RESPONSE_MODEL_NAME}
        if primary_intent == PrimaryIntent.PROPERTY_DETAIL:
            return {PROPERTY_DETAIL_RESPONSE_MODEL_NAME}
        if primary_intent == PrimaryIntent.MARKET_INSIGHT:
            return {MARKET_INSIGHT_RESPONSE_MODEL_NAME}
        if primary_intent == PrimaryIntent.GENERAL_CONVERSATION:
            return {GENERAL_CONVERSATION_MODEL_NAME}
        if primary_intent == PrimaryIntent.OUT_OF_SCOPE:
            return {OUT_OF_SCOPE_MODEL_NAME}
        if primary_intent == PrimaryIntent.SELLING_SUPPORTER:
            return {SELLING_SUPPORTER_RESPONSE_MODEL_NAME}
        if primary_intent == PrimaryIntent.LEASING_SUPPORTER:
            return {LEASING_SUPPORTER_RESPONSE_MODEL_NAME}
        return None

    async def _load_routing_output(
        self,
        *,
        user_id: str,
        session_id: str,
        streaming: bool = False,
    ) -> IntentRoutingOutput | None:
        session = await get_or_create_session(
            self._get_runtime(streaming=streaming).session_service,
            app_name=CHATBOT_QA_AGENT_APP_NAME,
            user_id=user_id,
            session_id=session_id,
        )
        if session is None:
            return None

        routing_payload = session.state.get(INTENT_ROUTING_OUTPUT_STATE_KEY)
        if not routing_payload:
            return None

        return IntentRoutingOutput.model_validate(routing_payload)

    async def _persist_conversation_unit_memory(
        self,
        *,
        session_state: dict[str, Any],
        user_id: str,
        session_id: str,
        streaming: bool = False,
    ) -> None:
        unit_responses = build_unit_responses_from_state(session_state)
        if not unit_responses:
            return

        updated_memory = build_updated_conversation_unit_memory(session_state, unit_responses)
        current_memory = session_state.get(CONVERSATION_UNIT_MEMORY_STATE_KEY)
        updated_payload = updated_memory.model_dump(mode="json")
        if current_memory == updated_payload:
            return

        state_event = Event(
            # Use USER as a neutral/session-safe author for synthetic state events.
            # ADK runner warns on unknown authors like "system" when replaying session history.
            author=Role.USER,
            actions=EventActions(
                state_delta={
                    CONVERSATION_UNIT_MEMORY_STATE_KEY: updated_payload,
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
                "Failed to persist conversation unit memory | user_id=%s | session_id=%s",
                user_id,
                session_id,
            )

    async def process_message(
        self,
        message: str,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> ChatbotQAResponse | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())

        try:
            async for _event in self._get_runtime().run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
            ):
                continue

            session = await get_or_create_session(
                self._get_runtime().session_service,
                app_name=CHATBOT_QA_AGENT_APP_NAME,
                user_id=user_id,
                session_id=session_id,
            )
            if session is None:
                return None

            agent_response = self._build_agent_response(session.state)
            if agent_response is not None:
                await self._persist_conversation_unit_memory(
                    session_state=dict(session.state),
                    user_id=user_id,
                    session_id=session_id,
                )
            return agent_response
        except Exception:
            logger.exception("ChatbotQAAgent process_message failed.")
            return None

    async def process_message_with_debug(
        self,
        message: str,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> dict[str, Any] | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())

        try:
            async for _event in self._get_runtime().run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
            ):
                continue

            session = await get_or_create_session(
                self._get_runtime().session_service,
                app_name=CHATBOT_QA_AGENT_APP_NAME,
                user_id=user_id,
                session_id=session_id,
            )
            if session is None:
                return None

            routing_payload = session.state.get(INTENT_ROUTING_OUTPUT_STATE_KEY)
            routing_output = None
            if routing_payload:
                routing_output = IntentRoutingOutput.model_validate(routing_payload)

            agent_response = self._build_agent_response(session.state)
            unit_responses = agent_response.unit_responses if agent_response is not None else []
            final_response = agent_response.final_response if agent_response is not None else None

            if agent_response is not None:
                await self._persist_conversation_unit_memory(
                    session_state=dict(session.state),
                    user_id=user_id,
                    session_id=session_id,
                )

            return {
                "routing_output": routing_output.model_dump(mode="json") if routing_output is not None else None,
                "unit_responses": [unit_response.model_dump(mode="json") for unit_response in unit_responses],
                "final_response": final_response,
            }
        except Exception:
            logger.exception("ChatbotQAAgent process_message failed.")
            return None

    async def stream_message(
        self,
        message: str,
        on_text_delta: Callable[[str], Awaitable[None]],
        user_id: str | None = None,
        session_id: str | None = None,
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
            ):
                event_text = extract_event_text(event)
                if event_text is None:
                    continue

                if allowed_authors is None:
                    routing_output = await self._load_routing_output(
                        user_id=user_id,
                        session_id=session_id,
                        streaming=True,
                    )
                    allowed_authors = self._resolve_streaming_authors(routing_output)
                    if allowed_authors is None:
                        continue

                if getattr(event, "author", None) not in allowed_authors:
                    continue

                delta_text, full_text = compute_text_delta(full_text, event_text)
                if delta_text:
                    await on_text_delta(delta_text)

            session = await get_or_create_session(
                self._get_runtime(streaming=True).session_service,
                app_name=CHATBOT_QA_AGENT_APP_NAME,
                user_id=user_id,
                session_id=session_id,
            )
            if session is None:
                return None

            agent_response = self._build_agent_response(session.state)
            if agent_response is None:
                return None

            await self._persist_conversation_unit_memory(
                session_state=dict(session.state),
                user_id=user_id,
                session_id=session_id,
                streaming=True,
            )

            if not full_text.strip():
                final_response = agent_response.final_response or ""
                if final_response.strip():
                    await on_text_delta(final_response)

            return agent_response
        except Exception:
            logger.exception("ChatbotQAAgent stream_message failed.")
            return None


async def test() -> None:
    agent = ChatbotQAAgent(enable_exact_caching=False, enable_tracing=False)
    user_id = str(uuid4())
    session_id = str(uuid4())

    print("ChatbotQA Agent Test - Type your message (empty line to exit):")
    while True:
        try:
            message = input("> User: ").strip()
        except EOFError:
            break
        if not message:
            break

        response = await agent.process_message_with_debug(
            message=message,
            user_id=user_id,
            session_id=session_id,
        )
        print("\n======= CHATBOT_QA OUTPUT =======")
        print(json.dumps(response, ensure_ascii=False, indent=2))
        print("=================================\n")


if __name__ == "__main__":
    import asyncio

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

    asyncio.run(test())
