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
from src.agents.structured_outputs.property_detail_agent import PropertyDetailQueryPlan
from src.constants import (
    PROPERTY_DETAIL_AGENT_APP_NAME,
    PROPERTY_DETAIL_QUERY_APP_NAME,
    PROPERTY_DETAIL_QUERY_PLAN_STATE_KEY,
)
from src.utils.streaming_utils import compute_text_delta, extract_event_text

if __package__ in (None, ""):
    from src.agents.property_detail_agent.property_detail_query import (
        PropertyDetailAgent as PropertyDetailQueryAgent,
    )
    from src.agents.property_detail_agent.property_detail_response import PropertyDetailResponseAgent
else:
    from .property_detail_query import PropertyDetailAgent as PropertyDetailQueryAgent
    from .property_detail_response import PropertyDetailResponseAgent

logger = logging.getLogger(__name__)


class PropertyDetailAgent(BaseSequentialAgent):
    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseSequentialRuntime | None = None
        self._streaming_runtime: BaseSequentialRuntime | None = None
        self._query_agent = PropertyDetailQueryAgent(
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
        )
        self._response_agent = PropertyDetailResponseAgent(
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

    @staticmethod
    def _build_debug_payload(
        plan: PropertyDetailQueryPlan | dict[str, Any],
        process_result: Any,
    ) -> dict[str, Any]:
        normalized_plan = plan.model_dump(mode="json") if hasattr(plan, "model_dump") else plan
        records: list[dict[str, Any]] = []
        semantic_resolution = getattr(process_result, "semantic_resolution", None)
        candidates = getattr(semantic_resolution, "candidates", []) if semantic_resolution is not None else []

        for candidate in candidates or []:
            nearby_amenities = getattr(candidate, "nearby_amenities", []) or []
            preview: list[dict[str, Any]] = []
            for amenity in nearby_amenities:
                pois = getattr(amenity, "pois", []) or []
                closest_poi = pois[0] if pois else None
                preview.append(
                    {
                        "category": getattr(amenity, "category", None),
                        "label": getattr(amenity, "label", None),
                        "count": getattr(amenity, "count", None),
                        "closest_poi": getattr(closest_poi, "name", None),
                        "closest_distance_m": getattr(closest_poi, "distance_m", None),
                    }
                )

            records.append(
                {
                    "id": getattr(candidate, "id", None),
                    "nearby_amenities_count": len(nearby_amenities),
                    "nearby_amenities_preview": preview,
                }
            )

        return {
            "query_plan": normalized_plan,
            "semantic_candidates": {
                "records": records,
            },
        }

    def _get_runtime(self, streaming: bool = False) -> BaseSequentialRuntime:
        runtime = self._streaming_runtime if streaming else self._runtime
        if runtime is None:
            runtime = BaseSequentialRuntime(
                app_name=PROPERTY_DETAIL_AGENT_APP_NAME,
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
    ) -> PropertyDetailQueryPlan | None:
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
            app_name=PROPERTY_DETAIL_QUERY_APP_NAME,
            user_id=user_id,
            session_id=session_id,
        )
        if not session:
            return None

        query_plan_payload = session.state.get(PROPERTY_DETAIL_QUERY_PLAN_STATE_KEY)
        if not query_plan_payload:
            return None
        return PropertyDetailQueryPlan.model_validate(query_plan_payload)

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
            logger.exception("Property-detail process_message failed.")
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
            await on_stage_update("property_querying", "Đang truy vấn property...")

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
            logger.exception("Property-detail stream_message failed.")
            return None


async def test() -> None:
    agent = PropertyDetailAgent(enable_exact_caching=False, enable_tracing=False)
    user_id = str(uuid4())
    session_id = str(uuid4())

    print("Property Detail Agent Test - Type your message (empty line to exit):")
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
