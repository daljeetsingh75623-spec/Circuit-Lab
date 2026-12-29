from app.agents.base import AgentDescriptor, AgentInput, AgentOutput, BaseAgent
from app.schemas.agent import AgentType
from app.schemas.schematic import SchematicDocument
from app.schemas.simulation import SimulationRunResult
from app.schemas.sizing import SizingResult
from app.services.verification_engine import run_verification

VERIFICATION_AGENT = AgentDescriptor(
    agent_type=AgentType.VERIFICATION,
    name="Verification & Physical Design Agent",
    description="Performs corner/Monte Carlo verification and physical design checks.",
    phase="Phase 7",
    implemented=True,
)


class VerificationAgent(BaseAgent):
    """Phase 7 specialist agent for verification and physical design readiness."""

    descriptor = VERIFICATION_AGENT

    def run(self, payload: AgentInput) -> AgentOutput:
        raw_sch = payload.parameters.get("schematic")
        if not raw_sch:
            raise ValueError("Approved schematic is required for verification.")

        schematic = SchematicDocument.model_validate(raw_sch)
        if not schematic.approved:
            raise ValueError("Schematic must be approved before verification.")

        raw_sizing = payload.parameters.get("sizing")
        sizing = SizingResult.model_validate(raw_sizing) if raw_sizing else None

        raw_sim = payload.parameters.get("simulation")
        simulation = SimulationRunResult.model_validate(raw_sim) if raw_sim else None

        result = run_verification(
            design_id=payload.design_id or "",
            schematic=schematic,
            sizing=sizing,
            simulation=simulation,
            corners=payload.parameters.get("corners"),
            check_drc_lvs=bool(payload.parameters.get("check_drc_lvs", True)),
        )
        return AgentOutput(
            agent_type=AgentType.VERIFICATION,
            status="completed",
            data=result.model_dump(mode="json"),
        )
