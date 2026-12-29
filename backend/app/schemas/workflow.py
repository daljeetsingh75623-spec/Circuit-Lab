from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

WorkflowStageName = Literal[
    "requirements",
    "architecture",
    "schematic",
    "sizing",
    "simulation",
    "verification",
]


class WorkflowStageState(BaseModel):
    """Execution, approval, and staleness state for a single workflow stage."""

    stage: WorkflowStageName
    agent_type: str
    status: Literal[
        "pending",
        "running",
        "review",
        "approved",
        "completed",
        "blocked",
        "failed",
        "stale",
    ] = "pending"
    revision: int = 0
    approved: bool = False
    stale: bool = False
    artifact_ref: Optional[str] = None
    latest_run_id: Optional[str] = None
    error: Optional[str] = None
    updated_at: Optional[datetime] = None


class WorkflowState(BaseModel):
    """Complete 6-stage design workflow state."""

    design_id: str
    current_stage: WorkflowStageName = "requirements"
    lifecycle_state: str = "draft"
    stages: list[WorkflowStageState] = Field(default_factory=list)
    history: list[dict[str, Any]] = Field(default_factory=list)
    updated_at: datetime


class WorkflowStartRequest(BaseModel):
    """Request payload to start or restart the 6-stage workflow."""

    prompt: str = Field(..., min_length=1)
    pdk_name: Optional[str] = None
    process_node: Optional[str] = None
    use_llm: bool = True


class WorkflowActionRequest(BaseModel):
    """Request payload for approve, reject, retry, or resume actions."""

    stage: Optional[WorkflowStageName] = None
    notes: Optional[str] = None


class EngineeringReport(BaseModel):
    """Consolidated engineering report across all 6 workflow stages."""

    design_id: str
    design_name: str
    lifecycle_state: str
    stages: list[WorkflowStageState]
    requirements_summary: Optional[dict[str, Any]] = None
    architecture_summary: Optional[dict[str, Any]] = None
    schematic_summary: Optional[dict[str, Any]] = None
    sizing_summary: Optional[dict[str, Any]] = None
    simulation_summary: Optional[dict[str, Any]] = None
    verification_summary: Optional[dict[str, Any]] = None
    generated_at: datetime
