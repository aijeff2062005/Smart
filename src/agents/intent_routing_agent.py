"""
IntentRoutingAgent — LLM-powered router that decomposes a Vietnamese
real-estate user message into one or more structured routing units.
"""

import io
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from google.adk.agents.callback_context import CallbackContext
from google.adk.tools.tool_context import ToolContext
from google.genai import types

from src.agents.baselines import AgentConfig, BaseAgent
from src.agents.baselines.base_runtime import BaseRuntime
from src.agents.baselines.session_service import get_or_create_session
from src.agents.prompt_utils import (
    build_instruction_template_context,
    build_static_instruction_template_context,
)
from src.agents.structured_outputs.intent_routing_agent import (
    IntentRoutingOutput,
    IntentRoutingUnit,
    InteractionMode,
    PrimaryIntent,
)
from src.constants import (
    ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY,
    INTENT_ROUTING_AGENT_APP_NAME,
    INTENT_ROUTING_MODEL_NAME,
    INTENT_ROUTING_OUTPUT_STATE_KEY,
    MODEL_PURPOSE_REASONING,
)
from src.services.broker_question_classifier_service import classify_broker_question
from src.utils.anonymous_access_utils import (
    clear_auth_required_in_state,
    is_anonymous_quota_exhausted,
    mark_anonymous_quota_pending_in_state,
    mark_auth_required_in_state,
    normalize_user_type,
    refresh_anonymous_quota_window_in_state,
    reset_anonymous_quota_in_state,
)

logger = logging.getLogger(__name__)


def get_fast_history(
    tool_context: ToolContext | CallbackContext,
    limit: int = 1,
    author_filter: str = "agent",
    agent_name: str | None = None,
) -> list[str]:
    """
    Get recent messages from conversation history.

    Args:
        tool_context: ToolContext with session events
        limit: Maximum number of messages to return
        author_filter:
            - "agent": Only return agent messages (author != "user")
            - "user": Only return user messages (author == "user")
            - "all": Return all messages regardless of author
        agent_name: Optional name of the specific agent to filter by.
                   If provided, overrides author_filter.

    Returns:
        List of message texts, in chronological order (oldest first)
    """
    history: list[str] = []
    logger.debug(
        "Debugging get_fast_history: limit=%s, filter=%s, agent_name=%s",
        limit,
        author_filter,
        agent_name,
    )

    session = getattr(tool_context, "session", None)
    events = getattr(session, "events", []) if session else []

    for event in reversed(events):
        content = getattr(event, "content", None)
        if not content:
            continue

        event_author = getattr(event, "author", None)
        if event_author is None:
            event_author = getattr(event, "role", "unknown")

        if agent_name:
            if event_author != agent_name:
                continue
        else:
            if author_filter == "agent" and event_author == "user":
                continue
            if author_filter == "user" and event_author != "user":
                continue

        parts = getattr(content, "parts", None) or []
        if parts:
            part = parts[0]
            if hasattr(part, "text") and part.text:
                history.append(part.text.strip())

        if len(history) == limit:
            break

    return list(reversed(history))


class IntentRoutingAgent(BaseAgent[IntentRoutingOutput]):
    """
    Agent that determines one or more routing units for a user message.

    Output is a single ``IntentRoutingOutput`` object containing:
    - routing_units[]
      - primary_intent
      - interaction_mode
      - normalized_user_query
      - reasoning_brief
    """

    @staticmethod
    def _build_blocked_routing_output(question: str, *, reason: str) -> IntentRoutingOutput:
        if reason == "quota_exhausted":
            reasoning_brief = "Hệ thống chặn do anonymous user đã hết quota câu hỏi miễn phí."
        else:
            reasoning_brief = "Hệ thống chặn do câu hỏi thuộc nhóm yêu cầu đăng nhập."

        return IntentRoutingOutput(
            skip_downstream_response=False,
            routing_units=[
                IntentRoutingUnit(
                    primary_intent=PrimaryIntent.OUT_OF_SCOPE,
                    interaction_mode=InteractionMode.STANDALONE_QUERY,
                    normalized_user_query=question or "[Bypass] Vui lòng đăng nhập để xem thông tin này.",
                    reasoning_brief=reasoning_brief,
                )
            ],
        )

    def __init__(
        self,
        enable_exact_caching: bool = False,
        enable_tracing: bool = True,
    ):
        self._runtime: BaseRuntime | None = None
        base_path = Path(__file__).parent / "prompts"

        config = AgentConfig[IntentRoutingOutput](
            model_name=INTENT_ROUTING_MODEL_NAME,
            model_purpose=MODEL_PURPOSE_REASONING,
            description_path=base_path / "descriptions" / f"{INTENT_ROUTING_MODEL_NAME}.md",
            static_instruction_path=base_path / "static_instructions" / f"{INTENT_ROUTING_MODEL_NAME}.md",
            instruction_path=base_path / "instructions" / f"{INTENT_ROUTING_MODEL_NAME}.md",
            temperature=0.3,
            top_p=0.8,
            top_k=20,
            max_output_tokens=1024,
            enable_thinking=False,
            structured_output=IntentRoutingOutput,
            structured_output_key=INTENT_ROUTING_OUTPUT_STATE_KEY,
            static_instruction_template_context=build_static_instruction_template_context(
                schema_model=IntentRoutingOutput,
                output_key=INTENT_ROUTING_OUTPUT_STATE_KEY,
            ),
            instruction_template_context=build_instruction_template_context(
                include_runtime_time_context=True,
            ),
            enable_exact_caching=enable_exact_caching,
            enable_tracing=enable_tracing,
            before_agent_callback=[self._before_routing_callback],
        )

        super().__init__(config)

    async def _before_routing_callback(self, callback_context: CallbackContext) -> types.Content | None:
        recent_user_messages = get_fast_history(callback_context, limit=1, author_filter="user")
        question = recent_user_messages[-1] if recent_user_messages else ""
        clear_auth_required_in_state(callback_context.state)
        callback_context.state[ANONYMOUS_GROUP1_QUOTA_PENDING_STATE_KEY] = False

        user_type = normalize_user_type(callback_context.state.get("user_type"))
        if user_type == "sales":
            reset_anonymous_quota_in_state(callback_context.state)
            return None

        if not question.strip():
            return None

        access_policy = await classify_broker_question(question)
        if access_policy is not None and access_policy.auth_required:
            logger.info(
                "Bypass LLM Routing: blocked anonymous question | reason=%s | question=%s",
                access_policy.auth_required_reason.value,
                question,
            )
            mark_auth_required_in_state(
                callback_context.state,
                reason=access_policy.auth_required_reason.value,
            )
            blocked_output = self._build_blocked_routing_output(
                question,
                reason=access_policy.auth_required_reason.value,
            )
            callback_context.state[INTENT_ROUTING_OUTPUT_STATE_KEY] = blocked_output.model_dump(mode="json")
            return types.Content(role="model", parts=[types.Part.from_text(text=blocked_output.model_dump_json())])

        current_time = datetime.now(UTC)
        refresh_anonymous_quota_window_in_state(callback_context.state, now=current_time)
        if is_anonymous_quota_exhausted(callback_context.state, now=current_time):
            logger.info("Bypass LLM Routing: anonymous quota exhausted | question=%s", question)
            mark_auth_required_in_state(callback_context.state, reason="quota_exhausted")
            blocked_output = self._build_blocked_routing_output(question, reason="quota_exhausted")
            callback_context.state[INTENT_ROUTING_OUTPUT_STATE_KEY] = blocked_output.model_dump(mode="json")
            return types.Content(role="model", parts=[types.Part.from_text(text=blocked_output.model_dump_json())])

        mark_anonymous_quota_pending_in_state(callback_context.state, now=current_time)
        return None

    def _get_runtime(self) -> BaseRuntime:
        if self._runtime is None:
            self._runtime = BaseRuntime(
                app_name=INTENT_ROUTING_AGENT_APP_NAME,
                root_agent=self,
                streaming=False,
            )
        return self._runtime

    async def process_message(
        self,
        message: str,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> IntentRoutingOutput | None:
        """
        Run the agent and return the structured routing decision directly.
        Accepts optional user_id and session_id so callers can preserve context.
        """
        user_id = user_id or str(uuid4())
        session_id = session_id or str(uuid4())

        try:
            async for event in self._get_runtime().run_async(
                user_id=user_id,
                session_id=session_id,
                message=message,
                state_updates={"current_user_question": message},
            ):
                if event.is_final_response():
                    break

            session = await get_or_create_session(
                self._get_runtime().session_service,
                app_name=INTENT_ROUTING_AGENT_APP_NAME,
                user_id=user_id,
                session_id=session_id,
            )
            if not session:
                return None

            routing_payload = session.state.get(INTENT_ROUTING_OUTPUT_STATE_KEY)
            if not routing_payload:
                return None

            return IntentRoutingOutput.model_validate(routing_payload)

        except Exception as exc:
            logger.exception("Error in IntentRoutingAgent.process_message: %s", exc)
            return None


async def test():
    intent_routing_agent = IntentRoutingAgent(enable_exact_caching=False, enable_tracing=False)

    print("Intent Routing Agent Test — Type your question (empty line to exit):")
    USER_ID = str(uuid4())
    SESSION_ID = str(uuid4())

    while True:
        message = input("> User: ").strip()
        if not message:
            break

        agent_output = await intent_routing_agent.process_message(
            message,
            user_id=USER_ID,
            session_id=SESSION_ID,
        )
        if not agent_output:
            print("No structured output from agent.")
            continue

        print("\n======= INTENT ROUTING OUTPUT =======")
        print(agent_output.model_dump_json(indent=2, ensure_ascii=False))
        print("======================================\n")


if __name__ == "__main__":
    import asyncio

    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

    asyncio.run(test())
