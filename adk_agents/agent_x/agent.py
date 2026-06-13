import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.agents.agent_x import AgentX

# Export an ADK-compatible root agent for `adk web`.
# Debug mode keeps tracing and exact-cache off to reduce noise.
_agent_x = AgentX(
    enable_exact_caching=False,
    enable_tracing=False,
)
root_agent = _agent_x.agent


__all__ = ["root_agent"]
