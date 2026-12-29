from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class AgentType(str, Enum):
    """Identifiers for the six specialist Circuit Lab agents."""

    REQUIREMENTS = "requirements"
    ARCHITECTURE = "architecture"
    SCHEMATIC = "schematic"
    SIZING = "sizing"
    SIMULATION = "simulation"
    VERIFICATION = "verification"


class AgentRunStatus(str, Enum):
    """Execution lifecycle statuses for an agent run."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AgentDescriptor(BaseModel):
    """Metadata describing a registered specialist agent interface."""

    agent_type: AgentType
    name: str
    description: str
    phase: str
    implemented: bool = False


class AgentRunResponse(BaseModel):
    """Schema for agent run status and I/O retrieval."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    design_id: Optional[str]
    agent_type: str
    status: str
    input_json: Optional[dict[str, Any]]
    output_json: Optional[dict[str, Any]]
    error_message: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
