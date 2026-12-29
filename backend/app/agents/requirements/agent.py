from app.agents.base import AgentDescriptor, AgentInput, AgentOutput, BaseAgent
from app.schemas.agent import AgentType
from app.services.requirements_analyzer import analyze_requirements

REQUIREMENTS_AGENT = AgentDescriptor(
    agent_type=AgentType.REQUIREMENTS,
    name="Requirements Analysis Agent",
    description="Parses and validates analog/IC design specifications and constraints.",
    phase="Phase 2",
    implemented=True,
)


class RequirementsAnalysisAgent(BaseAgent):
    """Phase 2 specialist agent for extracting and validating IC requirements."""

    descriptor = REQUIREMENTS_AGENT

    def run(self, payload: AgentInput) -> AgentOutput:
        prompt = str(payload.parameters.get("prompt", "")).strip()
        if not prompt:
            raise ValueError("A non-empty 'prompt' parameter is required.")

        result = analyze_requirements(
            prompt=prompt,
            pdk_name=payload.parameters.get("pdk_name"),
            process_node=payload.parameters.get("process_node"),
            pdk_metadata=payload.parameters.get("pdk_metadata"),
            use_llm=bool(payload.parameters.get("use_llm", True)),
        )
        return AgentOutput(
            agent_type=AgentType.REQUIREMENTS,
            status="completed",
            data=result.model_dump(mode="json"),
        )
