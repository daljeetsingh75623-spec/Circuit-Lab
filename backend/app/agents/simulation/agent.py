from app.agents.base import AgentDescriptor, AgentInput, AgentOutput, BaseAgent
from app.schemas.agent import AgentType
from app.schemas.schematic import SchematicDocument
from app.services.spice_runner import execute_simulation

SIMULATION_AGENT = AgentDescriptor(
    agent_type=AgentType.SIMULATION,
    name="Simulation Agent",
    description="Runs SPICE/circuit simulations and extracts performance metrics.",
    phase="Phase 6",
    implemented=True,
)


class SimulationAgent(BaseAgent):
    """Phase 6 specialist agent for SPICE testbench generation and execution."""

    descriptor = SIMULATION_AGENT

    def run(self, payload: AgentInput) -> AgentOutput:
        raw_sch = payload.parameters.get("schematic")
        if not raw_sch:
            raise ValueError("Approved schematic is required for simulation.")

        schematic = SchematicDocument.model_validate(raw_sch)
        if not schematic.approved:
            raise ValueError("Schematic must be approved before simulation.")

        result = execute_simulation(
            design_id=payload.design_id or "",
            schematic=schematic,
            analyses=payload.parameters.get("analyses", ["ac", "transient"]),
            vdd_v=float(payload.parameters.get("vdd_v", 1.1)),
            vcm_v=float(payload.parameters.get("vcm_v", 0.55)),
        )
        return AgentOutput(
            agent_type=AgentType.SIMULATION,
            status="completed",
            data=result.model_dump(mode="json"),
        )
