from typing import Any, Literal, Optional

from app.schemas.schematic import SchematicComponent, SchematicPin


def make_mosfet(
    comp_id: str,
    ref_des: str,
    mos_type: Literal["nmos", "pmos"],
    drain: str,
    gate: str,
    source: str,
    bulk: str,
    parent_block_id: Optional[str] = None,
    parent_subcell_id: Optional[str] = None,
    model_name: Optional[str] = None,
    x: float = 0.0,
    y: float = 0.0,
) -> SchematicComponent:
    """Create a 4-terminal MOSFET component with explicit unresolved sizing."""
    return SchematicComponent(
        id=comp_id,
        ref_des=ref_des,
        component_type=mos_type,
        model_name=model_name,
        parameters={"W": f"{{W_{ref_des}}}", "L": f"{{L_{ref_des}}}"},
        pins=[
            SchematicPin(name="D", direction="bidirectional", net_id=drain),
            SchematicPin(name="G", direction="input", net_id=gate),
            SchematicPin(name="S", direction="bidirectional", net_id=source),
            SchematicPin(name="B", direction="power" if mos_type == "pmos" else "ground", net_id=bulk),
        ],
        parent_block_id=parent_block_id,
        parent_subcell_id=parent_subcell_id,
        x=x,
        y=y,
        provenance={"sizing_status": "unresolved", "model_status": "resolved" if model_name else "unresolved"},
    )


def make_two_terminal(
    comp_id: str,
    ref_des: str,
    comp_type: Literal["resistor", "capacitor", "inductor"],
    net_a: str,
    net_b: str,
    param_key: str,
    parent_block_id: Optional[str] = None,
    parent_subcell_id: Optional[str] = None,
    x: float = 0.0,
    y: float = 0.0,
) -> SchematicComponent:
    """Create a 2-terminal passive component with unresolved value."""
    return SchematicComponent(
        id=comp_id,
        ref_des=ref_des,
        component_type=comp_type,
        parameters={param_key: f"{{{param_key}_{ref_des}}}"},
        pins=[
            SchematicPin(name="A", direction="passive", net_id=net_a),
            SchematicPin(name="B", direction="passive", net_id=net_b),
        ],
        parent_block_id=parent_block_id,
        parent_subcell_id=parent_subcell_id,
        x=x,
        y=y,
        provenance={"sizing_status": "unresolved"},
    )


def make_subcell_instance(
    comp_id: str,
    ref_des: str,
    cell_name: str,
    pin_map: dict[str, str],
    parent_block_id: Optional[str] = None,
    x: float = 0.0,
    y: float = 0.0,
    parameters: Optional[dict[str, Any]] = None,
) -> SchematicComponent:
    """Create a hierarchical sub-cell instance."""
    return SchematicComponent(
        id=comp_id,
        ref_des=ref_des,
        component_type="subcell_instance",
        model_name=cell_name,
        parameters=parameters or {},
        pins=[
            SchematicPin(name=pin_name, direction="bidirectional", net_id=net_id)
            for pin_name, net_id in pin_map.items()
        ],
        parent_block_id=parent_block_id,
        x=x,
        y=y,
        provenance={"hierarchy": "subcell_instance"},
    )
