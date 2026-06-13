from typing import Any

from src.agents.baselines.base_parallel_agent import BaseParallelAgent
from src.agents.baselines.base_runtime import BaseRuntime


class BaseParallelRuntime(BaseRuntime):
    """
    A runtime for executing Parallel ADK agents.
    """

    def __init__(
        self,
        app_name: str,
        root_agent: BaseParallelAgent,
        session_service: Any | None = None,
        session_app_name: str | None = None,
        streaming: bool = False,
        message_separator: str = "\n\n---\n\n",
    ):
        """
        Initializes the parallel runtime.

        Args:
             app_name: The name of the application.
            root_agent: The root parallel agent to execute.
            session_service: Optional session service.
            streaming: Whether to enable streaming mode.
            message_separator: Separator used when combining multiple messages.
        """
        # We can reuse BaseRuntime's init.
        # BaseParallelAgent has .agent, so this works.
        super().__init__(
            app_name=app_name,
            root_agent=root_agent,
            session_service=session_service,
            session_app_name=session_app_name,
            streaming=streaming,
            message_separator=message_separator,
        )
