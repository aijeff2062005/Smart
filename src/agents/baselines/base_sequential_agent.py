from collections.abc import Callable

from google.adk.agents.sequential_agent import SequentialAgent
from pydantic import BaseModel, Field

from src.agents.baselines.base_agent import AgentProtocol


class SequentialAgentConfig(BaseModel):
    """Configuration for a Sequential Agent."""

    name: str
    agents: list[AgentProtocol]
    before_agent_callback: list[Callable] = Field(default_factory=list)
    after_agent_callback: list[Callable] = Field(default_factory=list)

    model_config = {"arbitrary_types_allowed": True}


class BaseSequentialAgent:
    """Base class for sequential agents."""

    def __init__(self, config: SequentialAgentConfig):
        """
        Initialize the base sequential agent with configuration.

        Args:
           config (SequentialAgentConfig): The agent configuration.
        """
        self.config = config

        # Initialize underlying ADK sequential agent
        self.agent = SequentialAgent(
            name=config.name,
            sub_agents=[agent.agent for agent in config.agents],
            before_agent_callback=config.before_agent_callback or None,
            after_agent_callback=config.after_agent_callback or None,
        )

    def refresh_prompt_resources(self) -> None:
        for agent in self.config.agents:
            agent.refresh_prompt_resources()
