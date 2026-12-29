import uuid
from typing import Optional

from app.schemas.architecture import ArchitectureProposal
from app.schemas.requirements import RequirementsAnalysisResult
from app.schemas.schematic import (
    SchematicCell,
    SchematicComponent,
    SchematicConnection,
    SchematicDocument,
    SchematicNet,
    SchematicPort,
    UnresolvedParameter,
)
from app.services.component_mapper import (
    make_mosfet,
    make_subcell_instance,
    make_two_terminal,
)


def _build_nets_and_connections(
    components: list[SchematicComponent],
    supply_nets: set[str],
    ground_nets: set[str],
) -> tuple[list[SchematicNet], list[SchematicConnection]]:
    net_pins: dict[str, list[str]] = {}
    connections: list[SchematicConnection] = []
    conn_idx = 1

    for comp in components:
        for pin in comp.pins:
            if pin.net_id:
                net_pins.setdefault(pin.net_id, []).append(f"{comp.ref_des}.{pin.name}")
                connections.append(
                    SchematicConnection(
                        id=f"sconn_{conn_idx}",
                        component_id=comp.id,
                        pin_name=pin.name,
                        net_id=pin.net_id,
                    )
                )
                conn_idx += 1

    nets: list[SchematicNet] = []
    for net_name, pins in net_pins.items():
        is_sup = net_name in supply_nets
        is_gnd = net_name in ground_nets
        net_type = "supply" if is_sup else "ground" if is_gnd else "signal"
        nets.append(
            SchematicNet(
                id=net_name,
                name=net_name,
                net_type=net_type,
                connected_pins=pins,
                is_supply=is_sup,
                is_ground=is_gnd,
            )
        )
    return nets, connections


def _collect_unresolved(components: list[SchematicComponent]) -> list[UnresolvedParameter]:
    unresolved: list[UnresolvedParameter] = []
    for comp in components:
        if comp.component_type in ("nmos", "pmos") and not comp.model_name:
            unresolved.append(
                UnresolvedParameter(
                    component_id=comp.id,
                    ref_des=comp.ref_des,
                    parameter_name="model_name",
                    reason="PDK device model not resolved; authoritative PDK mapping required.",
                )
            )
        for k, v in comp.parameters.items():
            if isinstance(v, str) and v.startswith("{") and v.endswith("}"):
                unresolved.append(
                    UnresolvedParameter(
                        component_id=comp.id,
                        ref_des=comp.ref_des,
                        parameter_name=k,
                        reason=f"Parameter '{k}' is unsized; deferred to Device Sizing Agent.",
                    )
                )
    return unresolved


def _generate_ctle_schematic(
    design_id: str,
    arch: ArchitectureProposal,
) -> SchematicDocument:
    components: list[SchematicComponent] = [
        make_mosfet(
            "comp_m_tail",
            "M_TAIL",
            "pmos",
            drain="VTAIL",
            gate="VBIAS_TAIL",
            source="VDD",
            bulk="VDD",
            parent_block_id="blk_bias",
            x=240,
            y=60,
        ),
        make_mosfet(
            "comp_m1",
            "M1",
            "pmos",
            drain="VOUT_P",
            gate="VIN_P",
            source="SRC_P",
            bulk="VDD",
            parent_block_id="blk_input_stage",
            x=160,
            y=160,
        ),
        make_mosfet(
            "comp_m2",
            "M2",
            "pmos",
            drain="VOUT_N",
            gate="VIN_N",
            source="SRC_N",
            bulk="VDD",
            parent_block_id="blk_input_stage",
            x=320,
            y=160,
        ),
        make_two_terminal(
            "comp_r_deg",
            "R_DEG",
            "resistor",
            net_a="SRC_P",
            net_b="SRC_N",
            param_key="R",
            parent_block_id="blk_degen_res",
            x=240,
            y=160,
        ),
        make_two_terminal(
            "comp_c_deg",
            "C_DEG",
            "capacitor",
            net_a="SW_P",
            net_b="SW_N",
            param_key="C",
            parent_block_id="blk_degen_cap",
            x=240,
            y=220,
        ),
        make_subcell_instance(
            "comp_x_tg",
            "X_TG",
            "TransmissionGate",
            pin_map={
                "IN_P": "SRC_P",
                "IN_N": "SRC_N",
                "OUT_P": "SW_P",
                "OUT_N": "SW_N",
                "CTRL": "EQ_ON",
                "VDD": "VDD",
                "VSS": "VSS",
            },
            parent_block_id="blk_degen_cap",
            x=240,
            y=280,
        ),
        make_two_terminal(
            "comp_r_lp",
            "R_LP",
            "resistor",
            net_a="VOUT_P",
            net_b="VSS",
            param_key="R",
            parent_block_id="blk_load",
            x=160,
            y=320,
        ),
        make_two_terminal(
            "comp_r_ln",
            "R_LN",
            "resistor",
            net_a="VOUT_N",
            net_b="VSS",
            param_key="R",
            parent_block_id="blk_load",
            x=320,
            y=320,
        ),
        make_subcell_instance(
            "comp_x_cmfb",
            "X_CMFB",
            "CMFB_OTA",
            pin_map={
                "VOUT_P": "VOUT_P",
                "VOUT_N": "VOUT_N",
                "VCM_REF": "VCM_REF",
                "VCTRL": "VBIAS_TAIL",
                "VDD": "VDD",
                "VSS": "VSS",
            },
            parent_block_id="blk_cmfb",
            x=440,
            y=220,
        ),
    ]

    tg_internal = [
        make_mosfet("tg_mn", "MN_TG", "nmos", "OUT_P", "CTRL", "IN_P", "VSS", parent_subcell_id="cell_tg"),
        make_mosfet("tg_mp", "MP_TG", "pmos", "OUT_P", "CTRL_B", "IN_P", "VDD", parent_subcell_id="cell_tg"),
    ]
    tg_nets, _ = _build_nets_and_connections(tg_internal, {"VDD"}, {"VSS"})

    cmfb_internal = [
        make_mosfet("cmfb_m1", "M_CM1", "nmos", "VCTRL", "VOUT_P", "TAIL_CM", "VSS", parent_subcell_id="cell_cmfb"),
        make_mosfet("cmfb_m2", "M_CM2", "nmos", "DUM_CM", "VOUT_N", "TAIL_CM", "VSS", parent_subcell_id="cell_cmfb"),
    ]
    cmfb_nets, _ = _build_nets_and_connections(cmfb_internal, {"VDD"}, {"VSS"})

    cells = [
        SchematicCell(
            id="cell_tg",
            name="TransmissionGate",
            ports=[
                SchematicPort(name="IN_P", direction="bidirectional"),
                SchematicPort(name="IN_N", direction="bidirectional"),
                SchematicPort(name="OUT_P", direction="bidirectional"),
                SchematicPort(name="OUT_N", direction="bidirectional"),
                SchematicPort(name="CTRL", direction="input"),
                SchematicPort(name="VDD", direction="power"),
                SchematicPort(name="VSS", direction="ground"),
            ],
            components=tg_internal,
            nets=tg_nets,
        ),
        SchematicCell(
            id="cell_cmfb",
            name="CMFB_OTA",
            ports=[
                SchematicPort(name="VOUT_P", direction="input"),
                SchematicPort(name="VOUT_N", direction="input"),
                SchematicPort(name="VCM_REF", direction="input"),
                SchematicPort(name="VCTRL", direction="output"),
                SchematicPort(name="VDD", direction="power"),
                SchematicPort(name="VSS", direction="ground"),
            ],
            components=cmfb_internal,
            nets=cmfb_nets,
        ),
    ]

    ports = [
        SchematicPort(name="VIN_P", direction="input", net_id="VIN_P"),
        SchematicPort(name="VIN_N", direction="input", net_id="VIN_N"),
        SchematicPort(name="VOUT_P", direction="output", net_id="VOUT_P"),
        SchematicPort(name="VOUT_N", direction="output", net_id="VOUT_N"),
        SchematicPort(name="EQ_ON", direction="input", net_id="EQ_ON"),
        SchematicPort(name="VCM_REF", direction="input", net_id="VCM_REF"),
        SchematicPort(name="VDD", direction="power", net_id="VDD"),
        SchematicPort(name="VSS", direction="ground", net_id="VSS"),
    ]

    nets, connections = _build_nets_and_connections(components, {"VDD"}, {"VSS"})
    unresolved = _collect_unresolved(components)

    return SchematicDocument(
        schematic_id=str(uuid.uuid4()),
        design_id=design_id,
        architecture_reference=arch.architecture_name,
        components=components,
        nets=nets,
        cells=cells,
        ports=ports,
        connections=connections,
        unresolved_parameters=unresolved,
        status="generated",
        approved=False,
        revision=1,
    )


def generate_schematic(
    design_id: str,
    arch: ArchitectureProposal,
    reqs: Optional[RequirementsAnalysisResult] = None,
) -> SchematicDocument:
    """Generate a structured electrical schematic from an approved architecture."""
    if "ctle" in arch.circuit_type.lower():
        return _generate_ctle_schematic(design_id, arch)

    # Generic transistor-level template for other analog circuits
    components: list[SchematicComponent] = [
        make_mosfet(
            "comp_m1",
            "M1",
            "nmos",
            drain="VOUT",
            gate="VIN",
            source="VSS",
            bulk="VSS",
            parent_block_id=arch.blocks[0].id if arch.blocks else None,
            x=180,
            y=160,
        ),
        make_two_terminal(
            "comp_r1",
            "R1",
            "resistor",
            net_a="VDD",
            net_b="VOUT",
            param_key="R",
            parent_block_id=arch.blocks[1].id if len(arch.blocks) > 1 else None,
            x=180,
            y=80,
        ),
    ]
    ports = [
        SchematicPort(name="VIN", direction="input", net_id="VIN"),
        SchematicPort(name="VOUT", direction="output", net_id="VOUT"),
        SchematicPort(name="VDD", direction="power", net_id="VDD"),
        SchematicPort(name="VSS", direction="ground", net_id="VSS"),
    ]
    nets, connections = _build_nets_and_connections(components, {"VDD"}, {"VSS"})
    unresolved = _collect_unresolved(components)

    return SchematicDocument(
        schematic_id=str(uuid.uuid4()),
        design_id=design_id,
        architecture_reference=arch.architecture_name,
        components=components,
        nets=nets,
        cells=[],
        ports=ports,
        connections=connections,
        unresolved_parameters=unresolved,
        status="generated",
        approved=False,
        revision=1,
    )
