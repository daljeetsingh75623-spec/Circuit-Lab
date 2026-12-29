from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class SchematicPin(BaseModel):
    """Electrical terminal on a schematic component."""

    name: str = Field(..., min_length=1)
    direction: Literal[
        "input", "output", "bidirectional", "passive", "power", "ground"
    ] = "passive"
    net_id: Optional[str] = None


class SchematicComponent(BaseModel):
    """Electrical component or hierarchical sub-cell instance."""

    id: str = Field(..., min_length=1)
    ref_des: str = Field(..., min_length=1)
    component_type: Literal[
        "nmos",
        "pmos",
        "resistor",
        "capacitor",
        "inductor",
        "diode",
        "current_source",
        "voltage_source",
        "switch",
        "supply",
        "ground",
        "subcell_instance",
    ]
    model_name: Optional[str] = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    pins: list[SchematicPin] = Field(default_factory=list)
    parent_block_id: Optional[str] = None
    parent_subcell_id: Optional[str] = None
    x: float = 0.0
    y: float = 0.0
    orientation: int = 0
    provenance: dict[str, Any] = Field(default_factory=dict)


class SchematicNet(BaseModel):
    """Electrical net connecting component pins."""

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    net_type: Literal["signal", "bias", "supply", "ground", "feedback"] = "signal"
    connected_pins: list[str] = Field(default_factory=list)
    is_supply: bool = False
    is_ground: bool = False


class SchematicConnection(BaseModel):
    """Explicit pin-to-net assignment."""

    id: str = Field(..., min_length=1)
    component_id: str = Field(..., min_length=1)
    pin_name: str = Field(..., min_length=1)
    net_id: str = Field(..., min_length=1)


class SchematicPort(BaseModel):
    """External or sub-cell interface port."""

    name: str = Field(..., min_length=1)
    direction: Literal["input", "output", "bidirectional", "power", "ground"] = (
        "bidirectional"
    )
    net_id: Optional[str] = None


class SchematicCell(BaseModel):
    """Hierarchical sub-cell definition."""

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    ports: list[SchematicPort] = Field(default_factory=list)
    components: list[SchematicComponent] = Field(default_factory=list)
    nets: list[SchematicNet] = Field(default_factory=list)
    parent_cell_id: Optional[str] = None


class UnresolvedParameter(BaseModel):
    """Parameter or model reference that requires sizing or PDK resolution."""

    component_id: str
    ref_des: str
    parameter_name: str
    reason: str


class SchematicValidationResult(BaseModel):
    """Deterministic electrical rule check (ERC) result."""

    valid: bool
    erc_executed: bool = True
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    unresolved_parameters: list[UnresolvedParameter] = Field(default_factory=list)
    verified_connections: int = 0


class SchematicDocument(BaseModel):
    """Complete structured electrical schematic document."""

    schematic_id: str
    design_id: str
    architecture_reference: str
    components: list[SchematicComponent] = Field(default_factory=list)
    nets: list[SchematicNet] = Field(default_factory=list)
    cells: list[SchematicCell] = Field(default_factory=list)
    ports: list[SchematicPort] = Field(default_factory=list)
    connections: list[SchematicConnection] = Field(default_factory=list)
    validation: Optional[SchematicValidationResult] = None
    unresolved_parameters: list[UnresolvedParameter] = Field(default_factory=list)
    status: Literal["generated", "edited", "validated", "approved"] = "generated"
    approved: bool = False
    approved_at: Optional[datetime] = None
    revision: int = 1


class SchematicGenerateRequest(BaseModel):
    """Request payload for schematic generation."""

    use_llm: bool = True
    flatten_hierarchy: bool = False


class SchematicUpdateRequest(BaseModel):
    """Request payload for editing schematic components or nets."""

    components: Optional[list[SchematicComponent]] = None
    nets: Optional[list[SchematicNet]] = None
    ports: Optional[list[SchematicPort]] = None


class SchematicResponse(BaseModel):
    """API response wrapper for schematic endpoints."""

    design_id: str
    status: str
    schematic: Optional[SchematicDocument] = None
    latest_run_id: Optional[str] = None


class NetlistResponse(BaseModel):
    """API response wrapper for SPICE netlist export."""

    design_id: str
    schematic_id: str
    status: str
    exportable: bool
    warnings: list[str] = Field(default_factory=list)
    netlist: str
