from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel

from app.schemas.agent import AgentDescriptor, AgentType


class AgentInput(BaseModel):
    """Base input payload for specialist agents."""

    project_id: str
    design_id: str | None = None
    parameters: dict[str, Any] = {}


class AgentOutput(BaseModel):
    """Base output payload for specialist agents."""

    agent_type: AgentType
    status: str
    data: dict[str, Any] = {}
    notes: str | None = None


class BaseAgent(ABC):
    """Abstract interface for all Circuit Lab specialist agents."""

    descriptor: AgentDescriptor

    @abstractmethod
    def run(self, payload: AgentInput) -> AgentOutput:
        """Execute the agent against the given input payload."""
        raise NotImplementedError("Agent execution is not implemented in Phase 1.")


class AgentRegistry:
    """Registry of specialist agent interfaces."""

    def __init__(self) -> None:
        self._agents: dict[AgentType, AgentDescriptor] = {}

    def register(self, descriptor: AgentDescriptor) -> None:
        self._agents[descriptor.agent_type] = descriptor

    def list_agents(self) -> list[AgentDescriptor]:
        return list(self._agents.values())

    def get(self, agent_type: AgentType) -> AgentDescriptor | None:
        return self._agents.get(agent_type)
