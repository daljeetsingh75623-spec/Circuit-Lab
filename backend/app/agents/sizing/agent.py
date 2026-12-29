from app.agents.base import AgentDescriptor, AgentInput, AgentOutput, BaseAgent
from app.schemas.agent import AgentType
from app.schemas.requirements import RequirementsAnalysisResult
from app.schemas.schematic import SchematicDocument
from app.services.device_sizing_engine import generate_sizing

SIZING_AGENT = AgentDescriptor(
    agent_type=AgentType.SIZING,
    name="Device Sizing & Optimization Agent",
    description="Optimizes transistor dimensions and bias points for target specs.",
    phase="Phase 5",
    implemented=True,
)


class DeviceSizingAgent(BaseAgent):
    """Phase 5 specialist agent for deterministic device sizing and optimization."""

    descriptor = SIZING_AGENT

    def run(self, payload: AgentInput) -> AgentOutput:
        raw_sch = payload.parameters.get("schematic")
        raw_reqs = payload.parameters.get("requirements")
        if not raw_sch or not raw_reqs:
            raise ValueError("Approved schematic and requirements are required for sizing.")

        schematic = SchematicDocument.model_validate(raw_sch)
        if not schematic.approved:
            raise ValueError("Schematic must be approved before device sizing.")

        reqs = RequirementsAnalysisResult.model_validate(raw_reqs)

        result = generate_sizing(
            design_id=payload.design_id or "",
            schematic=schematic,
            reqs=reqs,
            pdk_metadata=payload.parameters.get("pdk_metadata"),
            target_tail_current_ua=payload.parameters.get("target_tail_current_ua"),
            target_vov_v=payload.parameters.get("target_vov_v"),
        )
        return AgentOutput(
            agent_type=AgentType.SIZING,
            status="completed",
            data=result.model_dump(mode="json"),
        )
