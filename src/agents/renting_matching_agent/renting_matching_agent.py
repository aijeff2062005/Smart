import io
import logging
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.agents.baselines.base_sequential_agent import BaseSequentialAgent, SequentialAgentConfig
from src.agents.baselines.base_sequential_runtime import BaseSequentialRuntime
from src.agents.baselines.session_service import get_or_create_session
from src.agents.structured_outputs.renting_matching_agent import RentingMatchingQueryPlan
from src.constants import (
    RENTING_MATCHING_AGENT_APP_NAME,
    RENTING_MATCHING_QUERY_APP_NAME,
    RENTING_MATCHING_QUERY_PLAN_STATE_KEY,
)
from src.utils.streaming_utils import compute_text_delta, extract_event_text

if __package__ in (None, ""):
    from src.agents.renting_matching_agent.renting_matching_query import (
        RentingMatchingAgent as RentingMatchingQueryAgent,
    )
    from src.agents.renting_matching_agent.renting_matching_response import RentingMatchingResponseAgent
else:
    from .renting_matching_query import RentingMatchingAgent as RentingMatchingQueryAgent
    from .renting_matching_response import RentingMatchingResponseAgent

logger = logging.getLogger(__name__)


class RentingMatchingAgent(BaseSequentialAgent):
    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseSequentialRuntime | None = None
        self._streaming_runtime: BaseSequentialRuntime | None = None
        self._query_agent = RentingMatchingQueryAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._response_agent = RentingMatchingResponseAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )

        super().__init__(
            SequentialAgentConfig(
                name=self.__class__.__name__,
                agents=[self._query_agent, self._response_agent],
            )
        )

    def refresh_prompt_resources(self) -> None:
        self._query_agent.refresh_prompt_resources()
        self._response_agent.refresh_prompt_resources()

    def _get_runtime(self, streaming: bool = False) -> BaseSequentialRuntime:
        runtime = self._streaming_runtime if streaming else self._runtime
        if runtime is None:
            runtime = BaseSequentialRuntime(
                app_name=RENTING_MATCHING_AGENT_APP_NAME,
                root_agent=self,
                streaming=streaming,
            )
            if streaming:
                self._streaming_runtime = runtime
            else:
                self._runtime = runtime
        return runtime

    async def query_message(
        self,
        message: str,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> dict[str, Any] | None:
        return await self._query_agent.process_message(
            message=message,
            user_id=user_id,
            session_id=session_id,
        )

    async def understand_query(
        self,
        message: str,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> RentingMatchingQueryPlan | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())

        process_result = await self._query_agent.process_message(
            message=message,
            user_id=user_id,
            session_id=session_id,
        )
        if process_result is None:
            return None

        session = await get_or_create_session(
            self._query_agent._get_runtime().session_service,
            app_name=RENTING_MATCHING_QUERY_APP_NAME,
            user_id=user_id,
            session_id=session_id,
        )
        if not session:
            return None

        query_plan_payload = session.state.get(RENTING_MATCHING_QUERY_PLAN_STATE_KEY)
        if not query_plan_payload:
            return None
        return RentingMatchingQueryPlan.model_validate(query_plan_payload)

    async def process_message(
        self,
        message: str,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> str | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())

        try:
            final_response: str | None = None
            async for event in self._get_runtime().run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
            ):
                if event.is_final_response():
                    final_response = extract_event_text(event)
            return final_response.strip() if final_response and final_response.strip() else None
        except Exception:
            logger.exception("Renting-matching process_message failed.")
            return None

    async def stream_message(
        self,
        message: str,
        on_text_delta: Callable[[str], Awaitable[None]],
        on_stage_update: Callable[[str, str], Awaitable[None]] | None = None,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> str | None:
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())

        if on_stage_update is not None:
            await on_stage_update("renting_matching_querying", "Đang tìm các lựa chọn phù hợp...")

        try:
            full_text = ""
            async for event in self._get_runtime(streaming=True).run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
            ):
                event_text = extract_event_text(event)
                if event_text is None:
                    continue

                if on_stage_update is not None and event.is_final_response():
                    await on_stage_update("answering", "Đang sinh câu trả lời...")

                delta_text, full_text = compute_text_delta(full_text, event_text)
                if delta_text:
                    await on_text_delta(delta_text)
            return full_text.strip() if full_text and full_text.strip() else None
        except Exception:
            logger.exception("Renting-matching stream_message failed.")
            return None


async def test() -> None:
    agent = RentingMatchingAgent(enable_exact_caching=False, enable_tracing=False)
    user_id = str(uuid4())
    session_id = str(uuid4())

    print("Renting Matching Agent Test - Type your message (empty line to exit):")
    while True:
        message = input("> User: ").strip()
        if not message:
            break

        response = await agent.process_message(
            message=message,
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
