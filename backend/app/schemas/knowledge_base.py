from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

ExtractionStatus = Literal[
    "verified",
    "partially_extracted",
    "not_extracted",
    "requires_engineer_review",
]


class KBComponent(BaseModel):
    """Structured component extracted from a reference IP asset."""

    ref_des: str
    component_type: str
    model: Optional[str] = None
    parameters: dict[str, Any] = Field(default_factory=dict)
    pins: dict[str, str] = Field(default_factory=dict)
    source_page: Optional[int] = None


class KBSpiceNetlist(BaseModel):
    """SPICE netlist artifact for a reference IP asset."""

    filename: Optional[str] = None
    extraction_status: ExtractionStatus = "not_extracted"
    raw_text: Optional[str] = None
    models: list[str] = Field(default_factory=list)
    analysis_cmd: Optional[str] = None
    source_page: Optional[int] = None


class KBMeasurementCriterion(BaseModel):
    """Baseline simulation measurement and criterion from source document."""

    case_id: str
    measurement: str
    criterion: str
    simulated: str
    result: str
    source_page: Optional[int] = None


class KBArtifactStatus(BaseModel):
    """Per-artifact extraction status."""

    schematic_image: ExtractionStatus = "not_extracted"
    netlist: ExtractionStatus = "not_extracted"
    components_and_nets: ExtractionStatus = "not_extracted"
    simulation_waveforms: ExtractionStatus = "not_extracted"
    measurement_criteria: ExtractionStatus = "not_extracted"


class Sky130Profile(BaseModel):
    source_document: str
    source_sha256: str
    source_page: int
    process: str
    node_nm: int
    core_supply_v: float
    temperature_c: float
    proposed_corner: str
    simulation_status: Literal["pending"]
    scope: str
    voltage_scope: str
    model_ranges_v: dict[str, dict[Literal["VDS", "VGS", "VBS"], tuple[float, float]]]
    trace_check: str
    example: str
    documentation: list[str]
    release_status: str
    geometry_note: str


class Sky130Criterion(BaseModel):
    case_id: str
    measurement: str
    criterion: str


class Sky130Circuit(BaseModel):
    source_page: int
    design_name: str
    device_mapping_dgsb: list[str]
    stimulus_and_analysis: list[str]
    criteria: list[Sky130Criterion]
    design_rules: str
    original_source: str


class Sky130Library(BaseModel):
    profile: Sky130Profile
    circuits: dict[str, Sky130Circuit]


class EnrichedIPAsset(BaseModel):
    """Complete enriched reference IP asset preserving backward-compatible fields."""

    # Backward-compatible Phase 9 fields
    design_id: str
    design_name: str
    circuit_type: str
    supply_voltage: str
    pdk_name: str
    pages: list[int] = Field(default_factory=list)
    reusable_blocks: list[str] = Field(default_factory=list)
    design_rules: str
    checks_still_required: str
    verification_evidence: str

    sky130_candidate: Optional[Sky130Circuit] = None
    sky130_profile: Optional[Sky130Profile] = None

    # Enriched Phase 10+ fields
    extraction_status: ExtractionStatus = "partially_extracted"
    artifact_status: KBArtifactStatus = Field(default_factory=KBArtifactStatus)
    functional_description: Optional[str] = None
    architecture: dict[str, Any] = Field(default_factory=dict)
    components: list[KBComponent] = Field(default_factory=list)
    nets: list[str] = Field(default_factory=list)
    spice_netlist: KBSpiceNetlist = Field(default_factory=KBSpiceNetlist)
    simulation_conditions: dict[str, Any] = Field(default_factory=dict)
    measurements_and_criteria: list[KBMeasurementCriterion] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    independently_reproduced: bool = False
    source_document: str = "Circuit Lab Reference IC PDF (15 pages, OCR-extracted)"
