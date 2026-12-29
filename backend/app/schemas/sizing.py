from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class DeviceOperatingPoint(BaseModel):
    """Target DC operating point for a sized device."""

    vgs_v: Optional[float] = None
    vds_v: Optional[float] = None
    vov_v: Optional[float] = None
    id_ua: Optional[float] = None
    region: str = "saturation"


class SizingConstraint(BaseModel):
    """Electrical or PDK constraint evaluated during sizing."""

    name: str
    target: str
    status: str


class OptimizationObjective(BaseModel):
    """Objective and constraints for circuit-level optimization."""

    objective: Literal[
        "maximize_bandwidth",
        "optimize_gain",
        "reduce_power",
        "minimize_area",
        "improve_phase_margin",
    ] = "maximize_bandwidth"
    constraints: dict[str, Any] = Field(default_factory=dict)


class ParameterSweep(BaseModel):
    """Deterministic parameter sweep results."""

    parameter_name: str
    values: list[float] = Field(default_factory=list)
    metrics: list[dict[str, Any]] = Field(default_factory=list)


class OptimizationRun(BaseModel):
    """Record of an executed optimization / parameter sweep."""

    objective: str
    method: str
    initial_parameters: dict[str, Any] = Field(default_factory=dict)
    proposed_parameters: dict[str, Any] = Field(default_factory=dict)
    converged: bool = False
    evaluation_metrics: dict[str, Any] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    sweeps: list[ParameterSweep] = Field(default_factory=list)


class SizingAssumption(BaseModel):
    """Documented engineering assumption and its limitations."""

    id: str
    description: str
    limitation: str


class UnresolvedSizingParameter(BaseModel):
    """Sizing parameter that remains unresolved due to missing PDK or spec data."""

    component_id: str
    ref_des: str
    parameter_name: str
    reason: str
    required_inputs: list[str] = Field(default_factory=list)


class ComponentSizing(BaseModel):
    """Sizing proposal for a single schematic component."""

    component_id: str
    ref_des: str
    component_type: str
    original_parameters: dict[str, Any] = Field(default_factory=dict)
    proposed_parameters: dict[str, Any] = Field(default_factory=dict)
    units: dict[str, str] = Field(default_factory=dict)
    calculation_method: str
    input_source: str
    pdk_validation_status: Literal[
        "calculated",
        "estimated",
        "unverified",
        "unresolved",
        "pdk_validated",
        "constraint_violation",
    ] = "unresolved"
    confidence: Optional[float] = None
    explanation: str
    unresolved_constraints: list[str] = Field(default_factory=list)
    operating_point: Optional[DeviceOperatingPoint] = None


class SizingValidationResult(BaseModel):
    """Validation of proposed sizing against PDK and electrical constraints."""

    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class SizingResult(BaseModel):
    """Complete structured sizing & optimization result."""

    sizing_id: str
    design_id: str
    schematic_id: str
    revision: int = 1
    status: Literal["generated", "edited", "optimized", "applied", "rejected"] = (
        "generated"
    )
    component_sizings: list[ComponentSizing] = Field(default_factory=list)
    bias_currents: dict[str, Any] = Field(default_factory=dict)
    assumptions: list[SizingAssumption] = Field(default_factory=list)
    unresolved_parameters: list[UnresolvedSizingParameter] = Field(default_factory=list)
    optimization_runs: list[OptimizationRun] = Field(default_factory=list)
    validation: SizingValidationResult
    pdk_source: str = "none"
    pdk_authoritative: bool = False
    created_at: datetime


class SizingGenerateRequest(BaseModel):
    """Request payload for generating device sizing."""

    pdk_metadata: Optional[dict[str, Any]] = None
    target_tail_current_ua: Optional[float] = None
    target_vov_v: Optional[float] = None
    use_llm: bool = True


class SizingUpdateRequest(BaseModel):
    """Request payload for editing proposed component sizings."""

    component_sizings: list[ComponentSizing]


class SizingOptimizeRequest(BaseModel):
    """Request payload for running parameter-sweep optimization."""

    objective: OptimizationObjective
    target_component_ref: str = "M1"
    w_min_um: float = 1.0
    w_max_um: float = 20.0
    steps: int = 5


class SizingResponse(BaseModel):
    """API response wrapper for sizing endpoints."""

    design_id: str
    status: str
    sizing: Optional[SizingResult] = None
    latest_run_id: Optional[str] = None


class SizingHistoryResponse(BaseModel):
    """API response wrapper for sizing revision history."""

    design_id: str
    revisions: list[SizingResult] = Field(default_factory=list)
