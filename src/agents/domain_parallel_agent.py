import io
import json
import logging
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.agents.baselines.base_parallel_agent import BaseParallelAgent, ParallelAgentConfig
from src.agents.baselines.base_parallel_runtime import BaseParallelRuntime
from src.agents.baselines.session_service import get_or_create_session
from src.agents.callbacks.orchestration_state import build_unit_responses_from_state
from src.agents.structured_outputs.intent_routing_agent import IntentRoutingOutput
from src.constants import (
    DOMAIN_PARALLEL_AGENT_APP_NAME,
    INTENT_ROUTING_OUTPUT_STATE_KEY,
)

if __package__ in (None, ""):
    from src.agents.buyer_matching_agent import BuyerMatchingAgent
    from src.agents.general_conversation_agent import GeneralConversationAgent
    from src.agents.leasing_supporter_agent import LeasingSupporterAgent
    from src.agents.market_insight_agent import MarketInsightAgent
    from src.agents.out_of_scope_agent import OutOfScopeAgent
    from src.agents.property_detail_agent import PropertyDetailAgent
    from src.agents.renting_matching_agent import RentingMatchingAgent
    from src.agents.selling_supporter_agent import SellingSupporterAgent
else:
    from .buyer_matching_agent import BuyerMatchingAgent
    from .general_conversation_agent import GeneralConversationAgent
    from .leasing_supporter_agent import LeasingSupporterAgent
    from .market_insight_agent import MarketInsightAgent
    from .out_of_scope_agent import OutOfScopeAgent
    from .property_detail_agent import PropertyDetailAgent
    from .renting_matching_agent import RentingMatchingAgent
    from .selling_supporter_agent import SellingSupporterAgent

logger = logging.getLogger(__name__)


class DomainParallelAgent(BaseParallelAgent):
    def __init__(
        self,
        buyer_matching_agent: BuyerMatchingAgent | None = None,
        renting_matching_agent: RentingMatchingAgent | None = None,
        property_detail_agent: PropertyDetailAgent | None = None,
        market_insight_agent: MarketInsightAgent | None = None,
        selling_supporter_agent: SellingSupporterAgent | None = None,
        leasing_supporter_agent: LeasingSupporterAgent | None = None,
        general_conversation_agent: GeneralConversationAgent | None = None,
        out_of_scope_agent: OutOfScopeAgent | None = None,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseParallelRuntime | None = None
        self._streaming_runtime: BaseParallelRuntime | None = None
        self._buyer_matching_agent = buyer_matching_agent or BuyerMatchingAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._renting_matching_agent = renting_matching_agent or RentingMatchingAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._property_detail_agent = property_detail_agent or PropertyDetailAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._market_insight_agent = market_insight_agent or MarketInsightAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._selling_supporter_agent = selling_supporter_agent or SellingSupporterAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._leasing_supporter_agent = leasing_supporter_agent or LeasingSupporterAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._general_conversation_agent = general_conversation_agent or GeneralConversationAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._out_of_scope_agent = out_of_scope_agent or OutOfScopeAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )

        super().__init__(
            ParallelAgentConfig(
                name=self.__class__.__name__,
                agents=[
                    self._buyer_matching_agent,
                    self._renting_matching_agent,
                    self._property_detail_agent,
                    self._market_insight_agent,
                    self._selling_supporter_agent,
                    self._leasing_supporter_agent,
                    self._general_conversation_agent,
                    self._out_of_scope_agent,
                ],
            )
        )

    def refresh_prompt_resources(self) -> None:
        self._buyer_matching_agent.refresh_prompt_resources()
        self._renting_matching_agent.refresh_prompt_resources()
        self._property_detail_agent.refresh_prompt_resources()
        self._market_insight_agent.refresh_prompt_resources()
        self._selling_supporter_agent.refresh_prompt_resources()
        self._leasing_supporter_agent.refresh_prompt_resources()
        self._general_conversation_agent.refresh_prompt_resources()
        self._out_of_scope_agent.refresh_prompt_resources()

    def _get_runtime(self, streaming: bool = False) -> BaseParallelRuntime:
        runtime = self._streaming_runtime if streaming else self._runtime
        if runtime is None:
            runtime = BaseParallelRuntime(
                app_name=DOMAIN_PARALLEL_AGENT_APP_NAME,
                root_agent=self,
                streaming=streaming,
            )
            if streaming:
                self._streaming_runtime = runtime
            else:
                self._runtime = runtime
        return runtime

    @staticmethod
    def _normalize_routing_output(
        routing_output: IntentRoutingOutput | dict[str, Any] | None,
    ) -> IntentRoutingOutput | None:
        if routing_output is None:
            return None
        if isinstance(routing_output, IntentRoutingOutput):
            return routing_output
        return IntentRoutingOutput.model_validate(routing_output)

    @staticmethod
    def _build_unit_outputs(
        routing_output: IntentRoutingOutput | None,
    ) -> list[dict[str, Any]]:
        if routing_output is None:
            return []
        if routing_output.skip_downstream_response:
            logger.info("DomainParallelAgent skipped downstream domain units by routing decision.")
            return []

        seen_intents: set[str] = set()
        unit_outputs: list[dict[str, Any]] = []
        for index, routing_unit in enumerate(routing_output.routing_units):
            intent_value = routing_unit.primary_intent.value
            if intent_value in seen_intents:
                logger.warning(
                    "DomainParallelAgent received duplicate routing intent `%s`; keeping the first unit and dropping later duplicates.",
                    intent_value,
                )
                continue
            seen_intents.add(intent_value)

            unit_outputs.append(
                {
                    "unit_index": index,
                    "primary_intent": intent_value,
                    "interaction_mode": routing_unit.interaction_mode.value,
                    "normalized_user_query": routing_unit.normalized_user_query,
                    "reasoning_brief": routing_unit.reasoning_brief,
                    "assistant_response": None,
                }
            )

        return unit_outputs

    async def process_message(
        self,
        message: str,
        routing_output: IntentRoutingOutput | dict[str, Any] | None = None,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> list[dict[str, Any]]:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())
        normalized_routing_output = self._normalize_routing_output(routing_output)
        unit_outputs = self._build_unit_outputs(normalized_routing_output)
        state_updates = None

        if normalized_routing_output is not None:
            state_updates = {
                INTENT_ROUTING_OUTPUT_STATE_KEY: normalized_routing_output.model_dump(mode="json"),
            }

        try:
            async for _event in self._get_runtime().run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
                state_updates=state_updates,
            ):
                continue

            session = await get_or_create_session(
                self._get_runtime().session_service,
                app_name=DOMAIN_PARALLEL_AGENT_APP_NAME,
                user_id=user_id,
                session_id=session_id,
            )
            session_state = session.state if session is not None else {}
            unit_responses = build_unit_responses_from_state(session_state)
            response_by_unit_index = {
                unit_response.unit_index: unit_response.assistant_response for unit_response in unit_responses
            }

            for unit_output in unit_outputs:
                assistant_response = response_by_unit_index.get(unit_output["unit_index"])
                if assistant_response:
                    unit_output["assistant_response"] = assistant_response

            return [unit_output for unit_output in unit_outputs if unit_output["assistant_response"]]
        except Exception:
            logger.exception("Domain parallel process_message failed.")
            return []


async def test() -> None:
    agent = DomainParallelAgent(
        enable_exact_caching=False,
        enable_tracing=False,
    )
    user_id = str(uuid4())
    session_id = str(uuid4())
    latest_routing_output: dict[str, Any] | None = None

    print("Domain Parallel Agent Test - Paste routing JSON when needed. Empty user message to exit.")
    while True:
        try:
            routing_output_input = input("Routing JSON (optional, Enter to reuse current): ").strip()
        except EOFError:
            break
        if routing_output_input:
            latest_routing_output = json.loads(routing_output_input)

        try:
            message = input("> User: ").strip()
        except EOFError:
            break
        if not message:
            break

        response = await agent.process_message(
            message=message,
            routing_output=latest_routing_output,
            user_id=user_id,
            session_id=session_id,
        )
        print("\n======= DOMAIN PARALLEL OUTPUT =======")
        print(json.dumps(response, ensure_ascii=False, indent=2))
        print("=====================================\n")


if __name__ == "__main__":
    import asyncio

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

    asyncio.run(test())
