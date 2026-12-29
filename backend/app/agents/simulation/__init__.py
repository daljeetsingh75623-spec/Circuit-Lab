from app.agents.base import AgentDescriptor
from app.schemas.agent import AgentType

SIMULATION_AGENT = AgentDescriptor(
    agent_type=AgentType.SIMULATION,
    name="Simulation Agent",
    description="Runs SPICE/circuit simulations and extracts performance metrics.",
    phase="Phase 2+",
    implemented=False,
)
