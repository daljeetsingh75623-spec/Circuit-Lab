from typing import Literal, Optional

from pydantic import BaseModel, Field


class MosfetModelSpec(BaseModel):
    """PDK MOSFET device model characteristics."""

    model_name: str
    polarity: Literal["nmos", "pmos"]
    min_l_um: float
    max_l_um: float
    min_w_um: float
    max_w_um: float
    vth_v: Optional[float] = None
    mu_cox_ua_v2: Optional[float] = None
    max_vds_v: Optional[float] = None


class PassiveConstraint(BaseModel):
    """PDK passive component constraints."""

    structure_name: str
    min_value: float
    max_value: float
    unit: str


class PDKDeviceLibrary(BaseModel):
    """Provider-independent PDK device metadata."""

    pdk_name: str
    process_node: str
    nominal_vdd_v: float
    io_vdd_v: Optional[float] = None
    source: str
    version: str
    authoritative: bool = False
    nmos: Optional[MosfetModelSpec] = None
    pmos: Optional[MosfetModelSpec] = None
    resistor: Optional[PassiveConstraint] = None
    capacitor: Optional[PassiveConstraint] = None
    corners: list[str] = Field(default_factory=list)
    temp_range_c: tuple[float, float] = (-40.0, 125.0)
