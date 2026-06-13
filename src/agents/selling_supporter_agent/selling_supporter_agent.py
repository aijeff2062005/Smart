import io
import logging
import sys
from pathlib import Path
from uuid import uuid4

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.agents.baselines.base_sequential_agent import BaseSequentialAgent, SequentialAgentConfig
from src.agents.baselines.base_sequential_runtime import BaseSequentialRuntime
from src.agents.baselines.session_service import get_or_create_session
from src.agents.callbacks.routing_callbacks import find_matching_routing_unit, has_intent_routing_output
from src.agents.structured_outputs.intent_routing_agent import PrimaryIntent
from src.agents.structured_outputs.selling_supporter_agent import SellingSupporterInfo, SellingSupporterOutput
from src.constants import (
    DEFAULT_SELLING_SUPPORTER_CLARIFICATION_MESSAGE,
    SELLING_SUPPORTER_AGENT_APP_NAME,
    SELLING_SUPPORTER_EXTRACTOR_APP_NAME,
    SELLING_SUPPORTER_OUTPUT_STATE_KEY,
)

if __package__ in (None, ""):
    from src.agents.selling_supporter_agent.selling_supporter_extractor import SellingSupporterExtractorAgent
    from src.agents.selling_supporter_agent.selling_supporter_response import SellingSupporterResponseAgent
else:
    from .selling_supporter_extractor import SellingSupporterExtractorAgent
    from .selling_supporter_response import SellingSupporterResponseAgent

logger = logging.getLogger(__name__)


class SellingSupporterAgent(BaseSequentialAgent):
    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseSequentialRuntime | None = None
        self._streaming_runtime: BaseSequentialRuntime | None = None
        self._extractor_agent = SellingSupporterExtractorAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._response_agent = SellingSupporterResponseAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )

        super().__init__(
            SequentialAgentConfig(
                name=self.__class__.__name__,
                agents=[self._extractor_agent, self._response_agent],
            )
        )

    def refresh_prompt_resources(self) -> None:
        self._extractor_agent.refresh_prompt_resources()
        self._response_agent.refresh_prompt_resources()

    def _get_runtime(self, streaming: bool = False) -> BaseSequentialRuntime:
        runtime = self._streaming_runtime if streaming else self._runtime
        if runtime is None:
            runtime = BaseSequentialRuntime(
                app_name=SELLING_SUPPORTER_AGENT_APP_NAME,
                root_agent=self,
                streaming=streaming,
            )
            if streaming:
                self._streaming_runtime = runtime
            else:
                self._runtime = runtime
        return runtime

    @staticmethod
    def _build_fallback_output() -> dict:
        return SellingSupporterOutput(
            info=SellingSupporterInfo(),
            clarification_question=DEFAULT_SELLING_SUPPORTER_CLARIFICATION_MESSAGE,
        ).model_dump(mode="json")

    async def process_message(
        self,
        message: str,
        user_id: str | None = None,
        session_id: str | None = None,
    ):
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
                self._extractor_agent._get_runtime().session_service,
                app_name=SELLING_SUPPORTER_EXTRACTOR_APP_NAME,
                user_id=user_id,
                session_id=session_id,
            )
            if session is None:
                return self._build_fallback_output()

            output_payload = session.state.get(SELLING_SUPPORTER_OUTPUT_STATE_KEY)
            if output_payload is None:
                if has_intent_routing_output(session.state) and not find_matching_routing_unit(
                    session.state,
                    PrimaryIntent.SELLING_SUPPORTER,
                ):
                    return None
                return self._build_fallback_output()
            return output_payload
        except Exception:
            logger.exception("Selling-supporter process_message failed.")
            return None


async def test() -> None:
    agent = SellingSupporterAgent(enable_exact_caching=False, enable_tracing=False)
    user_id = str(uuid4())
    session_id = str(uuid4())

    print("Selling Supporter Agent Test - Type your message (empty line to exit):")
    while True:
        message = input("> User: ").strip()
        if not message:
            break

        response = await agent.process_message(message=message, user_id=user_id, session_id=session_id)
        print(f"\nAssistant: {response or '[no response]'}\n")


if __name__ == "__main__":
    import asyncio

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

    asyncio.run(test())
