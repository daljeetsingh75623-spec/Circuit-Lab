from app.agents.base import AgentDescriptor, AgentInput, AgentOutput, BaseAgent
from app.schemas.agent import AgentType
from app.schemas.architecture import ArchitectureProposal
from app.schemas.requirements import RequirementsAnalysisResult
from app.services.schematic_generator import generate_schematic
from app.services.schematic_validator import validate_schematic

SCHEMATIC_AGENT = AgentDescriptor(
    agent_type=AgentType.SCHEMATIC,
    name="Schematic Generation Agent",
    description="Generates netlists and schematic representations from circuit architecture.",
    phase="Phase 4",
    implemented=True,
)


class SchematicAgent(BaseAgent):
    """Phase 4 specialist agent for generating structured electrical schematics."""

    descriptor = SCHEMATIC_AGENT

    def run(self, payload: AgentInput) -> AgentOutput:
        raw_arch = payload.parameters.get("architecture")
        if not raw_arch:
            raise ValueError("Approved architecture is required to generate a schematic.")

        arch = ArchitectureProposal.model_validate(raw_arch)
        if not arch.approved:
            raise ValueError("Architecture must be approved before schematic generation.")

        raw_reqs = payload.parameters.get("requirements")
        reqs = RequirementsAnalysisResult.model_validate(raw_reqs) if raw_reqs else None

        doc = generate_schematic(
            design_id=payload.design_id or "",
            arch=arch,
            reqs=reqs,
        )
        validation = validate_schematic(doc)
        doc.validation = validation
        doc.unresolved_parameters = validation.unresolved_parameters

        return AgentOutput(
            agent_type=AgentType.SCHEMATIC,
            status="completed",
            data=doc.model_dump(mode="json"),
        )
