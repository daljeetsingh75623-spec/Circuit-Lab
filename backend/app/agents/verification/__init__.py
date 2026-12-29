from app.agents.base import AgentDescriptor
from app.schemas.agent import AgentType

VERIFICATION_AGENT = AgentDescriptor(
    agent_type=AgentType.VERIFICATION,
    name="Verification & Physical Design Agent",
    description="Performs corner/Monte Carlo verification and physical design checks.",
    phase="Phase 2+",
    implemented=False,
)
