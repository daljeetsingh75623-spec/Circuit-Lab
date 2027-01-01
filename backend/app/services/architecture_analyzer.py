from typing import Any, Optional

from app.schemas.architecture import (
    ArchitectureBlock,
    ArchitectureProposal,
    BlockConnection,
    FeasibilityCheck,
    SignalDefinition,
    SubCellDefinition,
)
from app.schemas.requirements import RequirementsAnalysisResult
from app.services.llm_provider import get_llm_provider
from app.services.topology_selector import select_topology


def _build_ctle_decomposition(
    reqs: RequirementsAnalysisResult,
) -> tuple[
    list[ArchitectureBlock],
    list[SubCellDefinition],
    list[BlockConnection],
    list[SignalDefinition],
]:
    blocks = [
        ArchitectureBlock(
            id="blk_input_stage",
            name="Differential Input Stage",
            role=reqs.input_stage or "PMOS differential pair",
            inputs=["vin_p", "vin_n", "vbias_tail", "vcmfb_ctrl"],
            outputs=["src_p", "src_n", "drain_p", "drain_n"],
        ),
        ArchitectureBlock(
            id="blk_degen_res",
            name="Source Degeneration Network",
            role="Resistive source degeneration (Rdeg)",
            inputs=["src_p", "src_n"],
            outputs=["src_p", "src_n"],
        ),
        ArchitectureBlock(
            id="blk_degen_cap",
            name="Switchable Degeneration Capacitor Network",
            role=reqs.peaking or "Switchable degeneration capacitors (Cdeg)",
            inputs=["src_p", "src_n", "eq_on"],
            outputs=["src_p", "src_n"],
        ),
        ArchitectureBlock(
            id="blk_load",
            name="Resistive Output Load",
            role=reqs.output_stage or "Differential resistive loads (RL+, RL-)",
            inputs=["drain_p", "drain_n", "vdd"],
            outputs=["vout_p", "vout_n"],
        ),
        ArchitectureBlock(
            id="blk_cmfb",
            name="CMFB Circuit",
            role="Common-mode feedback sensing and bias adjustment",
            inputs=["vout_p", "vout_n", "vcm_ref"],
            outputs=["vcmfb_ctrl"],
        ),
        ArchitectureBlock(
            id="blk_bias",
            name="Bias Generation",
            role="Generates tail and reference bias currents/voltages",
            inputs=["vdd", "vss"],
            outputs=["vbias_tail", "vcm_ref"],
        ),
    ]

    sub_cells = [
        SubCellDefinition(
            id="sc_tgate",
            name="Transmission Gate",
            purpose="Switches degeneration capacitance into the signal path for peaking control.",
            inputs=["src_p", "src_n", "eq_on", "eq_on_b"],
            outputs=["cdeg_p", "cdeg_n"],
            dependencies=["blk_degen_cap"],
            electrical_constraints=[
                f"Must operate within {reqs.supply_voltage or 'target VDD'} rail.",
                "On-resistance must be low enough not to degrade peaking Q-factor.",
            ],
        ),
        SubCellDefinition(
            id="sc_cmfb_ota",
            name="CMFB OTA",
            purpose="Senses average output common-mode voltage and regulates it toward vCM.",
            inputs=["vout_p", "vout_n", "vcm_ref"],
            outputs=["vcmfb_ctrl"],
            dependencies=["blk_cmfb", "blk_bias"],
            electrical_constraints=[
                f"Target output common-mode: {reqs.common_mode_voltage or 'unspecified'}.",
                "CMFB loop must remain stable across PVT.",
            ],
        ),
    ]

    connections = [
        BlockConnection(
            id="conn_1",
            source_block_id="blk_bias",
            source_port="vbias_tail",
            destination_block_id="blk_input_stage",
            destination_port="vbias_tail",
            signal_name="vbias_tail",
            signal_type="bias",
        ),
        BlockConnection(
            id="conn_2",
            source_block_id="blk_input_stage",
            source_port="src_p",
            destination_block_id="blk_degen_res",
            destination_port="src_p",
            signal_name="src_p",
            signal_type="signal",
        ),
        BlockConnection(
            id="conn_3",
            source_block_id="blk_input_stage",
            source_port="src_n",
            destination_block_id="blk_degen_res",
            destination_port="src_n",
            signal_name="src_n",
            signal_type="signal",
        ),
        BlockConnection(
            id="conn_4",
            source_block_id="blk_degen_res",
            source_port="src_p",
            destination_block_id="blk_degen_cap",
            destination_port="src_p",
            signal_name="src_p",
            signal_type="signal",
        ),
        BlockConnection(
            id="conn_5",
            source_block_id="blk_input_stage",
            source_port="drain_p",
            destination_block_id="blk_load",
            destination_port="drain_p",
            signal_name="drain_p",
            signal_type="signal",
        ),
        BlockConnection(
            id="conn_6",
            source_block_id="blk_input_stage",
            source_port="drain_n",
            destination_block_id="blk_load",
            destination_port="drain_n",
            signal_name="drain_n",
            signal_type="signal",
        ),
        BlockConnection(
            id="conn_7",
            source_block_id="blk_load",
            source_port="vout_p",
            destination_block_id="blk_cmfb",
            destination_port="vout_p",
            signal_name="vout_p",
            signal_type="feedback",
        ),
        BlockConnection(
            id="conn_8",
            source_block_id="blk_load",
            source_port="vout_n",
            destination_block_id="blk_cmfb",
            destination_port="vout_n",
            signal_name="vout_n",
            signal_type="feedback",
        ),
        BlockConnection(
            id="conn_9",
            source_block_id="blk_cmfb",
            source_port="vcmfb_ctrl",
            destination_block_id="blk_input_stage",
            destination_port="vcmfb_ctrl",
            signal_name="vcmfb_ctrl",
            signal_type="feedback",
        ),
    ]

    signals = [
        SignalDefinition(name="vin_p", signal_type="signal", direction="input"),
        SignalDefinition(name="vin_n", signal_type="signal", direction="input"),
        SignalDefinition(name="vout_p", signal_type="signal", direction="output"),
        SignalDefinition(name="vout_n", signal_type="signal", direction="output"),
        SignalDefinition(name="eq_on", signal_type="signal", direction="input"),
        SignalDefinition(name="vcmfb_ctrl", signal_type="feedback", direction="internal"),
        SignalDefinition(name="vbias_tail", signal_type="bias", direction="internal"),
    ]

    return blocks, sub_cells, connections, signals


def _build_generic_decomposition(
    reqs: RequirementsAnalysisResult,
) -> tuple[
    list[ArchitectureBlock],
    list[SubCellDefinition],
    list[BlockConnection],
    list[SignalDefinition],
]:
    blocks = [
        ArchitectureBlock(
            id="blk_input",
            name="Input Stage",
            role=reqs.input_stage or "Differential/Single-ended input stage",
            inputs=["vin", "vbias"],
            outputs=["int_sig"],
        ),
        ArchitectureBlock(
            id="blk_output",
            name="Output Stage",
            role=reqs.output_stage or "Output driver / load stage",
            inputs=["int_sig", "vdd"],
            outputs=["vout"],
        ),
        ArchitectureBlock(
            id="blk_bias",
            name="Bias & Reference",
            role="Generates bias currents and reference voltages",
            inputs=["vdd", "vss"],
            outputs=["vbias"],
        ),
    ]
    sub_cells = [
        SubCellDefinition(
            id=f"sc_{i+1}",
            name=name,
            purpose=f"Required sub-cell: {name}",
            inputs=["vdd", "vss"],
            outputs=["ctrl"],
            dependencies=["blk_bias"],
            electrical_constraints=[],
        )
        for i, name in enumerate(reqs.required_sub_cells)
    ]
    connections = [
        BlockConnection(
            id="conn_1",
            source_block_id="blk_bias",
            source_port="vbias",
            destination_block_id="blk_input",
            destination_port="vbias",
            signal_name="vbias",
            signal_type="bias",
        ),
        BlockConnection(
            id="conn_2",
            source_block_id="blk_input",
            source_port="int_sig",
            destination_block_id="blk_output",
            destination_port="int_sig",
            signal_name="int_sig",
            signal_type="signal",
        ),
    ]
    signals = [
        SignalDefinition(name="vin", signal_type="signal", direction="input"),
        SignalDefinition(name="vout", signal_type="signal", direction="output"),
        SignalDefinition(name="vbias", signal_type="bias", direction="internal"),
    ]
    return blocks, sub_cells, connections, signals


def _build_feasibility_checks(reqs: RequirementsAnalysisResult) -> list[FeasibilityCheck]:
    checks: list[FeasibilityCheck] = []
    pdk_val = reqs.pdk_validation

    if pdk_val is None or pdk_val.validation_status == "not_verified":
        checks.append(
            FeasibilityCheck(
                id="feas_pdk",
                category="PDK & Device Availability",
                status="not_verified",
                summary=f"PDK '{reqs.pdk_name or 'unspecified'}' is not verified against authoritative metadata.",
                details="Supply authoritative PDK metadata before schematic generation.",
            )
        )
    elif pdk_val.validation_status == "incompatible":
        checks.append(
            FeasibilityCheck(
                id="feas_pdk",
                category="PDK & Device Availability",
                status="confirmed_incompatibility",
                summary="; ".join(pdk_val.confirmed_incompatibilities),
            )
        )
    else:
        checks.append(
            FeasibilityCheck(
                id="feas_pdk",
                category="PDK & Device Availability",
                status="verified_feasible",
                summary=f"PDK '{pdk_val.pdk_name}' verified via {pdk_val.metadata_source}.",
            )
        )

    if reqs.missing_parameters:
        checks.append(
            FeasibilityCheck(
                id="feas_missing_specs",
                category="Specification Completeness",
                status="potential_concern",
                summary=f"Missing parameters: {', '.join(reqs.missing_parameters)}.",
            )
        )
    else:
        checks.append(
            FeasibilityCheck(
                id="feas_missing_specs",
                category="Specification Completeness",
                status="verified_feasible",
                summary="All baseline electrical parameters are present.",
            )
        )

    return checks


def _build_opamp_decomposition(
    reqs: RequirementsAnalysisResult,
) -> tuple[
    list[ArchitectureBlock],
    list[SubCellDefinition],
    list[BlockConnection],
    list[SignalDefinition],
]:
    blocks = [
        ArchitectureBlock(
            id="blk_diff_pair",
            name="Input Differential Pair",
            role="Converts differential input voltage (VINP - VINN) into differential small-signal current with high common-mode rejection.",
            inputs=["vin_p", "vin_n", "ibias_tail"],
            outputs=["diff_p", "diff_n"],
        ),
        ArchitectureBlock(
            id="blk_active_load",
            name="Active Load / Current Mirror",
            role="Converts differential pair current into a single-ended high-impedance first-stage output node.",
            inputs=["diff_p", "diff_n", "vdd"],
            outputs=["stage1_out"],
        ),
        ArchitectureBlock(
            id="blk_second_stage",
            name="Second Gain Stage",
            role="Common-source gain stage providing additional open-loop voltage gain and rail-to-rail swing.",
            inputs=["stage1_out", "ibias_s2"],
            outputs=["stage2_out"],
        ),
        ArchitectureBlock(
            id="blk_miller_comp",
            name="Miller Compensation Network",
            role="Pole-splitting RC network (Cc, Rz) across the second stage to ensure closed-loop phase margin and stability.",
            inputs=["stage1_out", "stage2_out"],
            outputs=["stage1_out", "stage2_out"],
        ),
        ArchitectureBlock(
            id="blk_bias",
            name="Bias Circuit",
            role="Generates temperature- and supply-referenced bias currents for the differential pair tail and second/output stages.",
            inputs=["vdd", "gnd"],
            outputs=["ibias_tail", "ibias_s2", "ibias_out"],
        ),
        ArchitectureBlock(
            id="blk_output_stage",
            name="Output Stage",
            role="Drives the capacitive/resistive load at VOUT with low output impedance and required slew rate.",
            inputs=["stage2_out", "ibias_out"],
            outputs=["vout"],
        ),
    ]
    sub_cells = [
        SubCellDefinition(
            id=b.id,
            name=b.name,
            purpose=b.role,
            inputs=b.inputs,
            outputs=b.outputs,
            electrical_constraints=[f"Supply: {reqs.supply_voltage or 'Unspecified'}"],
        )
        for b in blocks
    ]
    connections = [
        BlockConnection(id="c1", source_block_id="blk_diff_pair", source_port="diff_p", destination_block_id="blk_active_load", destination_port="diff_p", signal_name="diff_p", signal_type="signal"),
        BlockConnection(id="c2", source_block_id="blk_diff_pair", source_port="diff_n", destination_block_id="blk_active_load", destination_port="diff_n", signal_name="diff_n", signal_type="signal"),
        BlockConnection(id="c3", source_block_id="blk_active_load", source_port="stage1_out", destination_block_id="blk_second_stage", destination_port="stage1_out", signal_name="stage1_out", signal_type="signal"),
        BlockConnection(id="c4", source_block_id="blk_second_stage", source_port="stage2_out", destination_block_id="blk_miller_comp", destination_port="stage2_out", signal_name="stage2_out", signal_type="feedback"),
        BlockConnection(id="c5", source_block_id="blk_miller_comp", source_port="stage1_out", destination_block_id="blk_second_stage", destination_port="stage1_out", signal_name="miller_fb", signal_type="feedback"),
        BlockConnection(id="c6", source_block_id="blk_second_stage", source_port="stage2_out", destination_block_id="blk_output_stage", destination_port="stage2_out", signal_name="stage2_out", signal_type="signal"),
        BlockConnection(id="c7", source_block_id="blk_bias", source_port="ibias_tail", destination_block_id="blk_diff_pair", destination_port="ibias_tail", signal_name="ibias_tail", signal_type="bias"),
        BlockConnection(id="c8", source_block_id="blk_bias", source_port="ibias_s2", destination_block_id="blk_second_stage", destination_port="ibias_s2", signal_name="ibias_s2", signal_type="bias"),
        BlockConnection(id="c9", source_block_id="blk_bias", source_port="ibias_out", destination_block_id="blk_output_stage", destination_port="ibias_out", signal_name="ibias_out", signal_type="bias"),
    ]
    signals = [
        SignalDefinition(name="vin_p", signal_type="signal", direction="input"),
        SignalDefinition(name="vin_n", signal_type="signal", direction="input"),
        SignalDefinition(name="stage1_out", signal_type="signal", direction="internal"),
        SignalDefinition(name="stage2_out", signal_type="signal", direction="internal"),
        SignalDefinition(name="vout", signal_type="signal", direction="output"),
        SignalDefinition(name="ibias_tail", signal_type="bias", direction="internal"),
    ]
    return blocks, sub_cells, connections, signals


def generate_architecture(
    reqs: RequirementsAnalysisResult,
    use_llm: bool = True,
    notes: Optional[str] = None,
) -> ArchitectureProposal:
    """Generate a structured circuit architecture proposal from approved requirements."""
    extraction_source = "deterministic"
    llm_rationale: Optional[str] = None

    if use_llm:
        provider = get_llm_provider()
        if provider is not None:
            system_prompt = (
                "Given approved analog IC requirements, return JSON with keys: "
                "topology_rationale, assumptions (list of strings), warnings (list of strings)."
            )
            llm_data: Optional[dict[str, Any]] = provider.extract_json(
                system_prompt, reqs.model_dump_json()
            )
            if llm_data is not None:
                extraction_source = f"llm:{provider.name}"
                if isinstance(llm_data.get("topology_rationale"), str):
                    llm_rationale = llm_data["topology_rationale"]

    topo = select_topology(reqs)
    ctype = reqs.circuit_type or "Analog Circuit"

    if "ctle" in ctype.lower():
        blocks, sub_cells, connections, signals = _build_ctle_decomposition(reqs)
    elif "op" in ctype.lower() and "amp" in ctype.lower():
        blocks, sub_cells, connections, signals = _build_opamp_decomposition(reqs)
    else:
        blocks, sub_cells, connections, signals = _build_generic_decomposition(reqs)

    feasibility = _build_feasibility_checks(reqs)
    power_and_bias = [
        f"Supply voltage: {reqs.supply_voltage or 'Unspecified'}",
        f"Common-mode voltage: {reqs.common_mode_voltage or 'Unspecified'}",
    ]
    constraints = [
        f"{s.name}: {s.value} {s.unit or ''}".strip()
        for s in reqs.electrical_specifications
    ]
    if notes:
        constraints.append(f"Architect note: {notes}")

    warnings = list(reqs.ambiguous_values) + list(reqs.conflicting_requirements)
    unresolved = [q.question for q in reqs.clarification_questions if not q.answer]

    return ArchitectureProposal(
        architecture_name=f"{ctype} Architecture",
        circuit_type=ctype,
        design_objective=reqs.design_objective,
        recommended_topology=topo.recommended_topology,
        topology_rationale=llm_rationale or topo.rationale,
        blocks=blocks,
        sub_cells=sub_cells,
        connections=connections,
        signals=signals,
        power_and_bias_requirements=power_and_bias,
        design_constraints=constraints,
        assumptions=[
            "Transistor-level sizing is deferred to Phase 5 (Device Sizing Agent).",
            "Block-level connectivity is logical and must be refined in Phase 4 (Schematic Generation).",
        ],
        unresolved_questions=unresolved,
        feasibility_checks=feasibility,
        alternatives=topo.alternatives,
        warnings=warnings,
        provenance={
            "pdk_name": reqs.pdk_name,
            "process_node": reqs.process_node,
            "requirements_approved": reqs.approved,
            "extraction_source": extraction_source,
        },
        status="generated",
        approved=False,
    )
