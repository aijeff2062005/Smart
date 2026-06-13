import asyncio
import logging
from collections import deque
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from typing import Any

from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.agents.run_config import RunConfig, StreamingMode
from google.adk.apps.app import App
from google.adk.events.event import Event
from google.adk.events.event_actions import EventActions
from google.adk.plugins import ReflectAndRetryToolPlugin
from google.adk.runners import Runner
from google.genai import types

from src.agents.baselines.base_agent import AgentProtocol
from src.agents.baselines.session_service import (
    append_event_with_session_retry,
    get_gg_adk_session_service,
    get_or_create_session,
    get_session_lock,
)
from src.agents.context_compaction_agent import ContextCompactionAgent
from src.configs.commons import Role

logger = logging.getLogger(__name__)

# Maximum number of messages allowed in queue per session
MAX_QUEUE_SIZE = 5


@dataclass
class QueuedMessage:
    message: str
    queue: asyncio.Queue
    role: Role = Role.USER
    state_updates: dict[str, Any] | None = None
    kwargs: dict[str, Any] = field(default_factory=dict)


class SessionQueue:
    """Manages message queue for a specific session."""

    def __init__(self, max_size: int = MAX_QUEUE_SIZE):
        # Store queued messages and their continuous responses
        self.queue: deque[QueuedMessage] = deque()
        self.max_size = max_size
        self.lock = asyncio.Lock()
        self.is_processing = False

    def add_message(
        self,
        message: str,
        queue: asyncio.Queue,
        role: Role = Role.USER,
        state_updates: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> bool:
        """
        Add message to queue.

        Returns:
            True if message was added, False if queue is full.
        """
        if len(self.queue) >= self.max_size:
            logger.warning(
                f"Queue limit reached ({self.max_size}). Message ignored. "
                f"Please wait for current processing to complete."
            )
            return False
        self.queue.append(
            QueuedMessage(
                message=message,
                queue=queue,
                role=role,
                state_updates=state_updates,
                kwargs=kwargs,
            )
        )
        return True

    def get_all_pending_messages(self) -> list[QueuedMessage]:
        """Get and clear all pending messages."""
        messages = list(self.queue)
        self.queue.clear()
        return messages

    def has_pending_messages(self) -> bool:
        """Check if there are pending messages."""
        return len(self.queue) > 0


class BaseRuntime:
    """
    A base runtime for executing ADK agents with message queuing support.

    This class handles the complexity of ADK App and Runner initialization,
    providing a simplified interface for running agents with automatic message batching.
    """

    def __init__(
        self,
        app_name: str,
        root_agent: AgentProtocol,
        session_service: Any | None = None,
        session_app_name: str | None = None,
        context_compaction_agent: ContextCompactionAgent | None = None,
        streaming: bool = False,
        message_separator: str = "\n\n---\n\n",
        enable_backlog_batching: bool = True,
    ):
        """
        Initializes the runtime.

        Args:
            app_name: The runtime/application label for this agent.
            root_agent: The root agent to execute.
            session_service: Optional session service. Defaults to the shared PostgreSQL-backed ADK session service.
            session_app_name: Optional ADK session namespace override. Defaults to the runtime app name.
            context_compaction_agent: Optional context compaction factory for ADK event summarization.
            streaming: Whether to enable streaming mode.
            message_separator: Separator used when combining multiple messages.
            enable_backlog_batching: Whether to queue and merge pending messages while another turn is running.
        """
        self.runtime_name = app_name
        self.session_app_name = session_app_name or app_name
        self.root_agent = root_agent
        self.message_separator = message_separator
        self.enable_backlog_batching = enable_backlog_batching
        self.context_compaction_agent = context_compaction_agent or ContextCompactionAgent()
        events_compaction_config = self.context_compaction_agent.build_events_compaction_config()

        # Initialize App
        self.app = App(
            name=app_name,
            root_agent=root_agent.agent,
            plugins=[
                ReflectAndRetryToolPlugin(max_retries=3),
            ],
            events_compaction_config=events_compaction_config,
            context_cache_config=ContextCacheConfig(
                min_tokens=2048,
                ttl_seconds=600,
                cache_intervals=5,
            ),
        )

        # Initialize Runner
        self.session_service = session_service or get_gg_adk_session_service()
        self.runner = Runner(
            app=self.app,
            app_name=self.session_app_name,
            session_service=self.session_service,
        )
        self.run_config = RunConfig(
            response_modalities=["TEXT"],
            streaming_mode=StreamingMode.SSE if streaming else StreamingMode.NONE,
        )

        # Session queues: {session_key: SessionQueue}
        self._session_queues: dict[str, SessionQueue] = {}

        logger.info(
            "Initialized BaseRuntime | runtime_name=%s | session_app_name=%s | context_compaction=%s",
            self.runtime_name,
            self.session_app_name,
            bool(events_compaction_config),
        )

    @staticmethod
    def _summarize_state(state: Any) -> str:
        if state in (None, ""):
            return "-"
        if isinstance(state, dict):
            return f"keys={sorted(state.keys())} size={len(state)}"
        return type(state).__name__

    @staticmethod
    def _preview_message(message: str, max_length: int = 80) -> str:
        normalized = " ".join(message.split())
        if len(normalized) <= max_length:
            return normalized
        return f"{normalized[:max_length]}..."

    def _get_session_key(
        self,
        user_id: str,
        session_id: str,
    ) -> str:
        """Generate unique key for session."""
        return f"{user_id}:{session_id}"

    def _get_or_create_queue(
        self,
        user_id: str,
        session_id: str,
    ) -> SessionQueue:
        """Get or create queue for session."""
        session_key = self._get_session_key(user_id, session_id)
        if session_key not in self._session_queues:
            self._session_queues[session_key] = SessionQueue()
        return self._session_queues[session_key]

    async def _ensure_session_async(
        self,
        user_id: str,
        session_id: str,
    ):
        """Ensures a session exists asynchronously."""
        session = await get_or_create_session(
            self.session_service,
            app_name=self.session_app_name,
            user_id=user_id,
            session_id=session_id,
        )
        if not session:
            logger.info("Creating new session | user_id=%s | session_id=%s", user_id, session_id)
            raise RuntimeError(
                f"Unable to initialize session for app={self.session_app_name}, user={user_id}, session={session_id}"
            )

    async def _process_message(
        self,
        user_id: str,
        session_id: str,
        message: str,
        role: Role = Role.USER,
        state_updates: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> AsyncGenerator[Event, None]:
        """
        Internal method to actually process a message with the agent.
        """
        logger.info(
            "Processing message | runtime=%s | user_id=%s | session_id=%s | role=%s | length=%s | has_state_updates=%s",
            self.runtime_name,
            user_id,
            session_id,
            role,
            len(message),
            bool(state_updates),
        )
        logger.debug(
            "Message preview | runtime=%s | session_id=%s | preview=%s",
            self.runtime_name,
            session_id,
            self._preview_message(message),
        )

        self.root_agent.refresh_prompt_resources()

        global_session_lock = get_session_lock(
            app_name=self.session_app_name,
            user_id=user_id,
            session_id=session_id,
        )
        async with global_session_lock:
            # If state updates are provided, dispatch a separate event first
            if state_updates:
                state_event = Event(
                    author=Role.USER,
                    actions=EventActions(state_delta=state_updates),
                )
                session = await get_or_create_session(
                    self.session_service,
                    app_name=self.session_app_name,
                    user_id=user_id,
                    session_id=session_id,
                )
                if session:
                    logger.info(
                        "Applying state updates | session_id=%s | current_state=%s | delta=%s",
                        session_id,
                        self._summarize_state(getattr(session, "state", None)),
                        self._summarize_state(state_updates),
                    )
                    session = await append_event_with_session_retry(
                        self.session_service,
                        app_name=self.session_app_name,
                        user_id=user_id,
                        session_id=session_id,
                        event=state_event,
                    )
                    logger.info(
                        "State updated | session_id=%s | new_state=%s",
                        session_id,
                        self._summarize_state(getattr(session, "state", None)),
                    )
                else:
                    logger.error("Failed to apply state updates: Session %s not found.", session_id)

            content = types.Content(
                role=role,
                parts=[types.Part.from_text(text=message)],
            )

            is_first_token = True
            async for event in self.runner.run_async(
                user_id=user_id,
                session_id=session_id,
                new_message=content,
                run_config=self.run_config,
                **kwargs,
            ):
                parts = event.content.parts if event.content and event.content.parts else []
                first_part = parts[0] if parts else None
                text_content = first_part.text if first_part and isinstance(first_part.text, str) else None

                if text_content:
                    if is_first_token:
                        is_first_token = False
                        logger.debug("Received first token for session %s", session_id)

                    if event.is_final_response():
                        logger.debug(
                            "Received final response for session %s | length=%s",
                            session_id,
                            len(text_content),
                        )

                yield event

    async def _process_backlog(self, user_id: str, session_id: str):
        """
        Background task to process queued messages for a session.
        """
        session_queue = self._get_or_create_queue(user_id, session_id)

        # Acquire lock to ensure exclusive processing of the backlog
        async with session_queue.lock:
            session_queue.is_processing = True
            try:
                while session_queue.has_pending_messages():
                    # Combine all pending messages
                    pending_items = session_queue.get_all_pending_messages()
                    logger.info("Combining %s pending messages from backlog", len(pending_items))

                    pending_messages = [item.message for item in pending_items]
                    current_queues = [item.queue for item in pending_items]

                    merged_state_updates = None
                    merged_kwargs = {}
                    for item in pending_items:
                        if item.state_updates:
                            if merged_state_updates is None:
                                merged_state_updates = dict(item.state_updates)
                            else:
                                merged_state_updates.update(item.state_updates)
                        if item.kwargs:
                            merged_kwargs.update(item.kwargs)

                    first_role = pending_items[0].role
                    current_message = self.message_separator.join(pending_messages)

                    # Process backlog message
                    logger.debug("Processing backlog message: %s", self._preview_message(current_message))

                    try:
                        async for event in self._process_message(
                            user_id=user_id,
                            session_id=session_id,
                            message=current_message,
                            role=first_role,
                            state_updates=merged_state_updates,
                            **merged_kwargs,
                        ):
                            # Broadcast event to all waiting queues
                            for q in current_queues:
                                await q.put(event)
                    except Exception as e:
                        # Broadcast exception to all queues
                        for q in current_queues:
                            await q.put(e)
                    finally:
                        # Signal completion to all queues
                        for q in current_queues:
                            await q.put(None)

            except Exception as e:
                logger.error("Error processing backlog for session %s: %s", session_id, e, exc_info=True)
            finally:
                session_queue.is_processing = False

    async def run_async(
        self,
        user_id: str,
        session_id: str,
        message: str,
        role: Role = Role.USER,
        state_updates: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> AsyncGenerator[Event, None]:
        """
        Runs the agent asynchronously with message queuing support.
        """
        await self._ensure_session_async(user_id, session_id)

        session_queue = self._get_or_create_queue(user_id, session_id)

        # Try to acquire the lock
        if session_queue.lock.locked():
            if not self.enable_backlog_batching:
                logger.info(
                    "Runtime lock busy; waiting to process message without backlog batching | runtime=%s | session_id=%s",
                    self.runtime_name,
                    session_id,
                )
                async with session_queue.lock:
                    session_queue.is_processing = True
                    try:
                        async for event in self._process_message(
                            user_id=user_id,
                            session_id=session_id,
                            message=message,
                            role=role,
                            state_updates=state_updates,
                            **kwargs,
                        ):
                            yield event
                    except Exception as e:
                        logger.error("Error processing session %s: %s", session_id, e, exc_info=True)
                    finally:
                        session_queue.is_processing = False
                return

            # Another message is being processed, add to queue
            # Create a Queue to receive the stream
            response_queue = asyncio.Queue()

            if session_queue.add_message(message, response_queue, role=role, state_updates=state_updates, **kwargs):
                logger.info(
                    "Message queued | session_id=%s | queue_size=%s",
                    session_id,
                    len(session_queue.queue),
                )

                # Consume from the queue
                while True:
                    item = await response_queue.get()
                    if item is None:
                        break
                    if isinstance(item, Exception):
                        raise item
                    yield item
            else:
                # Queue full
                yield Event(
                    author=Role.USER,
                    content=types.Content(
                        role=Role.USER,
                        parts=[types.Part.from_text(text="Queue limit reached. Please try again later.")],
                    ),
                )
            return

        # Acquire lock and process ONLY the current message
        async with session_queue.lock:
            session_queue.is_processing = True
            try:
                # Process initial message
                logger.debug("Processing message: %s", self._preview_message(message))

                async for event in self._process_message(
                    user_id=user_id,
                    session_id=session_id,
                    message=message,
                    role=role,
                    state_updates=state_updates,
                    **kwargs,
                ):
                    yield event

            except Exception as e:
                logger.error("Error processing session %s: %s", session_id, e, exc_info=True)
            finally:
                session_queue.is_processing = False

        # After releasing lock, check if there are pending messages to process
        if self.enable_backlog_batching and session_queue.has_pending_messages():
            # Keep an explicit task reference to avoid accidental cancellation by GC.
            self._last_backlog_task = asyncio.create_task(
                self._process_backlog(
                    user_id,
                    session_id,
                )
            )

    def get_queue_size(
        self,
        user_id: str,
        session_id: str,
    ) -> int:
        """Get the current queue size for a session."""
        session_key = self._get_session_key(user_id, session_id)
        if session_key in self._session_queues:
            return len(self._session_queues[session_key].queue)
        return 0

    def clear_queue(
        self,
        user_id: str,
        session_id: str,
    ):
        """Clear the queue for a session."""
        session_key = self._get_session_key(user_id, session_id)
        if session_key in self._session_queues:
            self._session_queues[session_key].queue.clear()
            logger.info("Cleared queue for session %s", session_id)

    def cleanup_session(
        self,
        user_id: str,
        session_id: str,
    ):
        """Remove session queue from memory."""
        session_key = self._get_session_key(user_id, session_id)
        if session_key in self._session_queues:
            del self._session_queues[session_key]
            logger.info("Cleaned up session %s for user %s", session_id, user_id)

    def cleanup_all_sessions(self):
        """Remove all session queues from memory."""
        count = len(self._session_queues)
        self._session_queues.clear()
        logger.info("Cleaned up %s session(s)", count)

    def get_active_session_count(self) -> int:
        """Get the number of active session queues."""
        return len(self._session_queues)
