from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class ArchitectureBlock(BaseModel):
    """Functional circuit block within an architecture proposal."""

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    role: str = Field(..., min_length=1)
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    notes: Optional[str] = None


class SubCellDefinition(BaseModel):
    """Reusable sub-cell with interfaces, dependencies, and constraints."""

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    purpose: str = Field(..., min_length=1)
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    electrical_constraints: list[str] = Field(default_factory=list)


class BlockConnection(BaseModel):
    """Structured logical connection between two architecture blocks."""

    id: str = Field(..., min_length=1)
    source_block_id: str = Field(..., min_length=1)
    source_port: str = Field(..., min_length=1)
    destination_block_id: str = Field(..., min_length=1)
    destination_port: str = Field(..., min_length=1)
    signal_name: str = Field(..., min_length=1)
    signal_type: Literal["signal", "bias", "supply", "feedback"] = "signal"


class SignalDefinition(BaseModel):
    """Top-level or internal signal definition."""

    name: str
    signal_type: Literal["signal", "bias", "supply", "feedback"] = "signal"
    direction: Literal["input", "output", "bidirectional", "internal"] = "internal"
    description: Optional[str] = None


class FeasibilityCheck(BaseModel):
    """Feasibility assessment item against requirements and PDK metadata."""

    id: str
    category: str
    status: Literal[
        "verified_feasible",
        "potential_concern",
        "not_verified",
        "confirmed_incompatibility",
    ]
    summary: str
    details: Optional[str] = None


class ArchitectureAlternative(BaseModel):
    """Qualitative comparison of an alternative circuit topology."""

    id: str
    name: str
    summary: str
    performance: str
    power: str
    area: str
    complexity: str
    stability: str
    implementation_difficulty: str


class ArchitectureProposal(BaseModel):
    """Structured output of the Circuit Architecture Agent."""

    architecture_name: str = Field(..., min_length=1)
    circuit_type: str = Field(..., min_length=1)
    design_objective: Optional[str] = None
    recommended_topology: str = Field(..., min_length=1)
    topology_rationale: str = Field(..., min_length=1)

    blocks: list[ArchitectureBlock] = Field(default_factory=list)
    sub_cells: list[SubCellDefinition] = Field(default_factory=list)
    connections: list[BlockConnection] = Field(default_factory=list)
    signals: list[SignalDefinition] = Field(default_factory=list)

    power_and_bias_requirements: list[str] = Field(default_factory=list)
    design_constraints: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    feasibility_checks: list[FeasibilityCheck] = Field(default_factory=list)
    alternatives: list[ArchitectureAlternative] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    provenance: dict[str, Any] = Field(default_factory=dict)
    status: Literal["generated", "edited", "approved"] = "generated"
    approved: bool = False
    approved_at: Optional[datetime] = None


class ArchitectureGenerateRequest(BaseModel):
    """Request payload for generating a circuit architecture."""

    use_llm: bool = True
    notes: Optional[str] = None


class ArchitectureUpdateRequest(BaseModel):
    """Request payload for editing a generated circuit architecture."""

    architecture_name: Optional[str] = Field(default=None, min_length=1)
    recommended_topology: Optional[str] = Field(default=None, min_length=1)
    topology_rationale: Optional[str] = Field(default=None, min_length=1)
    blocks: Optional[list[ArchitectureBlock]] = None
    sub_cells: Optional[list[SubCellDefinition]] = None
    connections: Optional[list[BlockConnection]] = None
    assumptions: Optional[list[str]] = None
    unresolved_questions: Optional[list[str]] = None
    design_constraints: Optional[list[str]] = None
    warnings: Optional[list[str]] = None


class ArchitectureResponse(BaseModel):
    """API response wrapper for design architecture."""

    design_id: str
    status: str
    architecture: Optional[ArchitectureProposal] = None
    latest_run_id: Optional[str] = None
