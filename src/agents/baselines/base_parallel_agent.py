from google.adk.agents.parallel_agent import ParallelAgent
from pydantic import BaseModel

from src.agents.baselines.base_agent import AgentProtocol


class ParallelAgentConfig(BaseModel):
    """Configuration for a Parallel Agent."""

    name: str
    agents: list[AgentProtocol]

    model_config = {"arbitrary_types_allowed": True}


class BaseParallelAgent:
    """Base class for parallel agents."""

    def __init__(self, config: ParallelAgentConfig):
        """
        Initialize the base parallel agent with configuration.

        Args:
            config (ParallelAgentConfig): The agent configuration.
        """
        self.config = config

        # Initialize underlying ADK parallel agent
        self.agent = ParallelAgent(
            name=config.name,
            sub_agents=[agent.agent for agent in config.agents],
        )

    def refresh_prompt_resources(self) -> None:
        for agent in self.config.agents:
            agent.refresh_prompt_resources()
