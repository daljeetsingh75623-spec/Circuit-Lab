from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class RequirementProvenance(BaseModel):
    """Provenance metadata for an extracted requirement."""

    original_text: Optional[str] = None
    normalized_value: Optional[float | str] = None
    unit: Optional[str] = None
    extraction_source: str = "deterministic"
    validation_status: str = "extracted"
    confidence: Optional[float] = None


class ElectricalSpec(BaseModel):
    """Normalized electrical specification extracted from a design request."""

    name: str
    value: Optional[float | str] = None
    unit: Optional[str] = None
    condition: Optional[str] = None
    ambiguous: bool = False
    note: Optional[str] = None
    provenance: Optional[RequirementProvenance] = None


class ClarificationQuestion(BaseModel):
    """Clarification question for missing, ambiguous, or PDK-dependent items."""

    id: str
    field: str
    question: str
    reason: str
    answer: Optional[str] = None


class PDKValidationResult(BaseModel):
    """Result of PDK metadata and voltage compatibility validation."""

    pdk_name: Optional[str] = None
    process_node: Optional[str] = None
    is_known_pdk: bool = False
    validation_status: str = "not_verified"
    metadata_source: str = "none"
    metadata_version: Optional[str] = None
    compatible: Optional[bool] = None
    warnings: list[str] = Field(default_factory=list)
    confirmed_incompatibilities: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)


class RequirementsAnalysisResult(BaseModel):
    """Structured output of the Requirements Analysis Agent."""

    circuit_type: Optional[str] = None
    design_objective: Optional[str] = None
    pdk_name: Optional[str] = None
    process_node: Optional[str] = None
    supply_voltage: Optional[str] = None
    common_mode_voltage: Optional[str] = None
    electrical_specifications: list[ElectricalSpec] = Field(default_factory=list)
    circuit_topology: Optional[str] = None
    input_stage: Optional[str] = None
    output_stage: Optional[str] = None
    degeneration: Optional[str] = None
    peaking: Optional[str] = None
    required_sub_cells: list[str] = Field(default_factory=list)
    feedback_configuration: Optional[str] = None
    simulation_requirements: list[str] = Field(default_factory=list)
    verification_requirements: list[str] = Field(default_factory=list)

    missing_parameters: list[str] = Field(default_factory=list)
    ambiguous_values: list[str] = Field(default_factory=list)
    conflicting_requirements: list[str] = Field(default_factory=list)
    pdk_compatibility_questions: list[str] = Field(default_factory=list)
    clarification_questions: list[ClarificationQuestion] = Field(default_factory=list)
    pdk_validation: Optional[PDKValidationResult] = None
    provenance: dict[str, RequirementProvenance] = Field(default_factory=dict)

    approved: bool = False
    approved_at: Optional[datetime] = None
    raw_prompt: str = ""
    extraction_source: str = "deterministic"


class RequirementsAnalyzeRequest(BaseModel):
    """Request payload for analyzing a natural-language IC design request."""

    prompt: str = Field(..., min_length=1)
    pdk_name: Optional[str] = None
    process_node: Optional[str] = None
    pdk_metadata: Optional[dict] = None
    use_llm: bool = True


class RequirementsUpdateRequest(BaseModel):
    """Request payload for editing extracted requirements or answering questions."""

    circuit_type: Optional[str] = None
    design_objective: Optional[str] = None
    pdk_name: Optional[str] = None
    process_node: Optional[str] = None
    supply_voltage: Optional[str] = None
    common_mode_voltage: Optional[str] = None
    electrical_specifications: Optional[list[ElectricalSpec]] = None
    circuit_topology: Optional[str] = None
    input_stage: Optional[str] = None
    output_stage: Optional[str] = None
    degeneration: Optional[str] = None
    peaking: Optional[str] = None
    required_sub_cells: Optional[list[str]] = None
    feedback_configuration: Optional[str] = None
    simulation_requirements: Optional[list[str]] = None
    verification_requirements: Optional[list[str]] = None
    clarification_questions: Optional[list[ClarificationQuestion]] = None


class RequirementsResponse(BaseModel):
    """API response wrapper for design requirements."""

    design_id: str
    status: str
    requirements: Optional[RequirementsAnalysisResult] = None
    latest_run_id: Optional[str] = None
