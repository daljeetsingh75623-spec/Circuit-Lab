from app.agents.architecture import ARCHITECTURE_AGENT
from app.agents.base import AgentRegistry
from app.agents.requirements import REQUIREMENTS_AGENT
from app.agents.schematic import SCHEMATIC_AGENT
from app.agents.simulation import SIMULATION_AGENT
from app.agents.sizing import SIZING_AGENT
from app.agents.verification import VERIFICATION_AGENT

agent_registry = AgentRegistry()
for _descriptor in (
    REQUIREMENTS_AGENT,
    ARCHITECTURE_AGENT,
    SCHEMATIC_AGENT,
    SIZING_AGENT,
    SIMULATION_AGENT,
    VERIFICATION_AGENT,
):
    agent_registry.register(_descriptor)

__all__ = ["agent_registry"]
