from typing import Any

from src.agents.baselines.base_runtime import BaseRuntime
from src.agents.baselines.base_sequential_agent import BaseSequentialAgent


class BaseSequentialRuntime(BaseRuntime):
    """
    A runtime for executing Sequential ADK agents.
    """

    def __init__(
        self,
        app_name: str,
        root_agent: BaseSequentialAgent,
        session_service: Any | None = None,
        session_app_name: str | None = None,
        streaming: bool = False,
        message_separator: str = "\n\n---\n\n",
        enable_backlog_batching: bool = True,
    ):
        """
        Initializes the sequential runtime.

        Args:
            app_name: The name of the application.
            root_agent: The root sequential agent to execute.
            session_service: Optional session service.
            session_app_name: Optional ADK session namespace override. Defaults to the runtime app name.
            streaming: Whether to enable streaming mode.
            message_separator: Separator used when combining multiple messages.
            enable_backlog_batching: Whether to queue and merge pending messages while another turn is running.
        """
        super().__init__(
            app_name=app_name,
            root_agent=root_agent,
            session_service=session_service,
            session_app_name=session_app_name,
            streaming=streaming,
            message_separator=message_separator,
            enable_backlog_batching=enable_backlog_batching,
        )
