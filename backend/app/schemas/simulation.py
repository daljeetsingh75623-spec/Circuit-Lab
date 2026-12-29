from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

SimulationType = Literal["dc", "ac", "transient", "noise"]


class TestbenchDeck(BaseModel):
    """Generated SPICE testbench deck for a specific analysis."""

    sim_type: SimulationType
    title: str
    spice_deck: str
    ready_to_run: bool = False
    blocking_reasons: list[str] = Field(default_factory=list)


class SimulationMetric(BaseModel):
    """Measured performance metric from an actual SPICE simulation."""

    name: str
    value: Optional[float] = None
    unit: str = ""
    source: str = "ngspice"


class SimulationRunResult(BaseModel):
    """Structured result of a Phase 6 Simulation Agent run."""

    simulation_id: str
    design_id: str
    schematic_id: str
    simulator_available: bool = False
    simulator_name: str = "ngspice"
    status: Literal["completed", "blocked", "simulator_unavailable", "failed"]
    testbenches: list[TestbenchDeck] = Field(default_factory=list)
    metrics: list[SimulationMetric] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    created_at: datetime


class SimulationRunRequest(BaseModel):
    """Request payload for running circuit simulations."""

    analyses: list[SimulationType] = Field(default_factory=lambda: ["ac", "transient"])
    vdd_v: float = 1.1
    vcm_v: float = 0.55


class SimulationResponse(BaseModel):
    """API response wrapper for simulation endpoints."""

    design_id: str
    status: str
    simulation: Optional[SimulationRunResult] = None
    latest_run_id: Optional[str] = None
