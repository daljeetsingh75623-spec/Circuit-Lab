from app.agents.base import AgentDescriptor, AgentInput, AgentOutput, BaseAgent
from app.schemas.agent import AgentType
from app.schemas.requirements import RequirementsAnalysisResult
from app.services.architecture_analyzer import generate_architecture

ARCHITECTURE_AGENT = AgentDescriptor(
    agent_type=AgentType.ARCHITECTURE,
    name="Circuit Architecture Agent",
    description="Selects and structures analog/IC topologies from validated requirements.",
    phase="Phase 3",
    implemented=True,
)


class ArchitectureAgent(BaseAgent):
    """Phase 3 specialist agent for generating structured circuit architectures."""

    descriptor = ARCHITECTURE_AGENT

    def run(self, payload: AgentInput) -> AgentOutput:
        raw_reqs = payload.parameters.get("requirements")
        if not raw_reqs:
            raise ValueError("Approved requirements are required to generate an architecture.")

        reqs = RequirementsAnalysisResult.model_validate(raw_reqs)
        if not reqs.approved:
            raise ValueError("Requirements must be approved before architecture generation.")

        proposal = generate_architecture(
            reqs=reqs,
            use_llm=bool(payload.parameters.get("use_llm", True)),
            notes=payload.parameters.get("notes"),
        )
        return AgentOutput(
            agent_type=AgentType.ARCHITECTURE,
            status="completed",
            data=proposal.model_dump(mode="json"),
        )
