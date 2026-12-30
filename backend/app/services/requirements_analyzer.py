import re
from typing import Any, Optional

from app.schemas.requirements import (
    ClarificationQuestion,
    ElectricalSpec,
    RequirementProvenance,
    RequirementsAnalysisResult,
)
from app.services.llm_provider import get_llm_provider
from app.services.pdk_validator import EXAMPLE_PDK_CATALOG, validate_pdk_compatibility

_CIRCUIT_TYPE_PATTERNS: list[tuple[str, str]] = [
    (r"differential\s+ctle|differential\s+continuous[- ]time linear equalizer", "Differential CTLE"),
    (r"\bctle\b|continuous[- ]time linear equalizer", "CTLE"),
    (r"\bop[- \u2010-\u2015]?amp\b|operational amplifier", "Op-Amp"),
    (r"\bota\b|operational transconductance amplifier", "OTA"),
    (r"\bldo\b|low[- ]dropout", "LDO Regulator"),
    (r"\bbandgap\b|\bbgr\b", "Bandgap Reference"),
    (r"ring[- ]oscillator", "Ring Oscillator"),
    (r"current[- ]mirror", "Current Mirror"),
    (r"\bcomparator\b", "Comparator"),
    (r"\bpll\b|phase[- ]locked loop", "PLL"),
    (r"\badc\b|analog[- ]to[- ]digital", "ADC"),
    (r"\bdac\b|digital[- ]to[- ]analog", "DAC"),
]


def _extract_circuit_type(text: str) -> tuple[Optional[str], Optional[str]]:
    for pattern, label in _CIRCUIT_TYPE_PATTERNS:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            return label, m.group(0)
    return None, None


def _extract_pdk_and_node(
    text: str, pdk_override: Optional[str], node_override: Optional[str]
) -> tuple[Optional[str], Optional[str]]:
    pdk_name = pdk_override
    if not pdk_name:
        for known in EXAMPLE_PDK_CATALOG:
            if re.search(rf"\b{re.escape(known)}\b", text, re.IGNORECASE):
                pdk_name = known
                break
        if not pdk_name:
            m = re.search(r"\b(gpdk\d+|sky130a|sky\d+|gf\d+\w*|tsmc\d+)\b", text, re.IGNORECASE)
            if m:
                pdk_name = m.group(1).lower()

    node = node_override
    if not node:
        m = re.search(r"\b(\d+(?:\.\d+)?)\s*nm\b", text, re.IGNORECASE)
        if m:
            node = f"{m.group(1)}nm"
        elif pdk_name and pdk_name.lower() in EXAMPLE_PDK_CATALOG:
            node = EXAMPLE_PDK_CATALOG[pdk_name.lower()].process_node

    return pdk_name, node


def _extract_supply_voltage(text: str) -> tuple[Optional[str], Optional[str]]:
    patterns = [
        r"(?:supply|vdd|rail)\s*(?:voltage|of|=|:)?\s*(\d+(?:\.\d+)?)\s*(v)\b",
        r"(\d+(?:\.\d+)?)\s*(v)\s*(?:supply|vdd|rail)",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return f"{m.group(1)} V", m.group(0)
    return None, None


def _extract_common_mode_voltage(text: str) -> tuple[Optional[str], Optional[str]]:
    patterns = [
        r"(?:common[- ]mode\s*(?:voltage)?|vcm)\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)\s*(v|mv)\b",
        r"(\d+(?:\.\d+)?)\s*(v|mv)\s*(?:common[- ]mode|vcm)",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            unit = "V" if m.group(2).lower() == "v" else "mV"
            return f"{m.group(1)} {unit}", m.group(0)
    return None, None


def _extract_electrical_specs(
    text: str, extraction_source: str
) -> tuple[list[ElectricalSpec], list[str]]:
    specs: list[ElectricalSpec] = []
    ambiguous: list[str] = []

    m_gain = re.search(
        r"(?:dc\s*)?gain\s*(?:of|>=|>|=|:)?\s*(-?\d+(?:\.\d+)?)\s*(db)\b",
        text,
        re.IGNORECASE,
    )
    if m_gain:
        val = float(m_gain.group(1))
        specs.append(
            ElectricalSpec(
                name="DC Gain",
                value=val,
                unit="dB",
                provenance=RequirementProvenance(
                    original_text=m_gain.group(0),
                    normalized_value=val,
                    unit="dB",
                    extraction_source=extraction_source,
                    validation_status="extracted",
                ),
            )
        )

    m_peak = re.search(
        r"(?:peaking|boost)\s*(?:of|up to|>=|>|=|:)?\s*(\d+(?:\.\d+)?)\s*(db)\b",
        text,
        re.IGNORECASE,
    )
    if m_peak:
        val = float(m_peak.group(1))
        specs.append(
            ElectricalSpec(
                name="Peaking",
                value=val,
                unit="dB",
                provenance=RequirementProvenance(
                    original_text=m_peak.group(0),
                    normalized_value=val,
                    unit="dB",
                    extraction_source=extraction_source,
                    validation_status="extracted",
                ),
            )
        )

    m_gbwp_unit = re.search(
        r"\bgbwp\b\s*(?:of|>=|>|=|:)?\s*(\d+(?:\.\d+)?)\s*(ghz|mhz|khz|hz)\b",
        text,
        re.IGNORECASE,
    )
    if m_gbwp_unit:
        val = float(m_gbwp_unit.group(1))
        unit = m_gbwp_unit.group(2)
        specs.append(
            ElectricalSpec(
                name="GBWP",
                value=val,
                unit=unit,
                provenance=RequirementProvenance(
                    original_text=m_gbwp_unit.group(0),
                    normalized_value=val,
                    unit=unit,
                    extraction_source=extraction_source,
                    validation_status="extracted",
                ),
            )
        )
    elif re.search(r"\bgbwp\b", text, re.IGNORECASE):
        m_gbwp_bare = re.search(
            r"\bgbwp\b\s*(?:of|>=|>|=|:)?\s*(\d+(?:\.\d+)?)", text, re.IGNORECASE
        )
        val = float(m_gbwp_bare.group(1)) if m_gbwp_bare else None
        orig = m_gbwp_bare.group(0) if m_gbwp_bare else "GBWP"
        specs.append(
            ElectricalSpec(
                name="GBWP",
                value=val,
                unit=None,
                ambiguous=True,
                note="GBWP units and measurement scope are unspecified.",
                provenance=RequirementProvenance(
                    original_text=orig,
                    normalized_value=val,
                    unit=None,
                    extraction_source=extraction_source,
                    validation_status="ambiguous",
                ),
            )
        )
        ambiguous.append("GBWP units and measurement scope are unspecified.")

    m_bw = re.search(
        r"(?:bandwidth|bw|f3db|-3db)\s*(?:of|>=|>|=|:)?\s*(\d+(?:\.\d+)?)\s*(ghz|mhz|khz)\b",
        text,
        re.IGNORECASE,
    )
    if m_bw:
        val = float(m_bw.group(1))
        unit = m_bw.group(2)
        specs.append(
            ElectricalSpec(
                name="Bandwidth",
                value=val,
                unit=unit,
                provenance=RequirementProvenance(
                    original_text=m_bw.group(0),
                    normalized_value=val,
                    unit=unit,
                    extraction_source=extraction_source,
                    validation_status="extracted",
                ),
            )
        )

    m_pwr = re.search(
        r"(?:power|p_diss|power budget)\s*(?:of|<=|<|=|:)?\s*(\d+(?:\.\d+)?)\s*(mw|uw|w)\b",
        text,
        re.IGNORECASE,
    )
    if m_pwr:
        val = float(m_pwr.group(1))
        unit = m_pwr.group(2)
        specs.append(
            ElectricalSpec(
                name="Power Consumption",
                value=val,
                unit=unit,
                provenance=RequirementProvenance(
                    original_text=m_pwr.group(0),
                    normalized_value=val,
                    unit=unit,
                    extraction_source=extraction_source,
                    validation_status="extracted",
                ),
            )
        )

    m_cload = re.search(
        r"(?:load|cl|c_load)\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)\s*(pf|ff|nf)\b",
        text,
        re.IGNORECASE,
    )
    if m_cload:
        val = float(m_cload.group(1))
        unit = m_cload.group(2)
        specs.append(
            ElectricalSpec(
                name="Load Capacitance",
                value=val,
                unit=unit,
                provenance=RequirementProvenance(
                    original_text=m_cload.group(0),
                    normalized_value=val,
                    unit=unit,
                    extraction_source=extraction_source,
                    validation_status="extracted",
                ),
            )
        )

    return specs, ambiguous


def _extract_architecture_details(text: str) -> dict[str, Any]:
    lower = text.lower()
    topology_parts: list[str] = []
    if "differential" in lower:
        topology_parts.append("Differential")
    if "single-ended" in lower:
        topology_parts.append("Single-ended")
    if "source degeneration" in lower or "degeneration" in lower:
        topology_parts.append("RC source-degenerated")
    if "folded cascode" in lower:
        topology_parts.append("Folded cascode")
    if "two-stage" in lower or "two stage" in lower:
        topology_parts.append("Two-stage")

    input_stage = None
    if "pmos" in lower and ("input" in lower or "pair" in lower):
        input_stage = "PMOS differential pair"
    elif "nmos" in lower and ("input" in lower or "pair" in lower):
        input_stage = "NMOS differential pair"

    output_stage = None
    if "resistive load" in lower or "resistor load" in lower:
        output_stage = "Resistive load stage"
    elif "class-ab" in lower or "class ab" in lower:
        output_stage = "Class-AB output stage"
    elif "common-source" in lower or "common source" in lower:
        output_stage = "Common-source stage"

    degeneration = None
    if "source degeneration" in lower or "resistive" in lower or "rdeg" in lower:
        degeneration = "Resistive"

    peaking = None
    if "switchable" in lower and ("peaking" in lower or "capacitor" in lower or "cdeg" in lower):
        peaking = "Switchable degeneration capacitors"

    sub_cells: list[str] = []
    if "transmission gate" in lower:
        sub_cells.append("Transmission Gate")
    if "cmfb" in lower or "common-mode feedback" in lower:
        sub_cells.append("CMFB OTA")
    for kw, label in [
        ("bias", "Biasing Network"),
        ("current mirror", "Current Mirror"),
        ("miller", "Miller Compensation"),
    ]:
        if kw in lower and label not in sub_cells:
            sub_cells.append(label)

    feedback = None
    if "cmfb" in lower or "common-mode feedback" in lower:
        feedback = "Common-mode feedback (CMFB)"
    elif "unity-gain" in lower or "unity gain" in lower:
        feedback = "Unity-gain negative feedback"
    elif "negative feedback" in lower:
        feedback = "Negative feedback"

    return {
        "circuit_topology": " ".join(topology_parts) if topology_parts else None,
        "input_stage": input_stage,
        "output_stage": output_stage,
        "degeneration": degeneration,
        "peaking": peaking,
        "required_sub_cells": sub_cells,
        "feedback_configuration": feedback,
    }


def _extract_sim_and_verif(text: str) -> tuple[list[str], list[str]]:
    lower = text.lower()
    sims: list[str] = []
    verifs: list[str] = []

    if re.search(r"\bac\b", lower) or "frequency" in lower or "peaking" in lower or "gbwp" in lower:
        sims.append("AC analysis")
        verifs.append("AC analysis")
    if "dc" in lower or "operating point" in lower or "cmfb" in lower:
        sims.append("DC operating point")
    if "transient" in lower or "eye" in lower or "step" in lower:
        sims.append("Transient analysis")
        verifs.append("Transient analysis")
    if "noise" in lower:
        sims.append("Noise analysis")

    if "corner" in lower or "pvt" in lower:
        verifs.append("PVT corner verification")
    if "monte carlo" in lower or "mismatch" in lower:
        verifs.append("Monte Carlo mismatch analysis")
    if "drc" in lower or "lvs" in lower:
        verifs.append("DRC/LVS physical verification")

    return sims, verifs


def _detect_missing_and_questions(
    result: RequirementsAnalysisResult,
) -> tuple[list[str], list[ClarificationQuestion]]:
    missing: list[str] = []
    questions: list[ClarificationQuestion] = []

    if not result.supply_voltage:
        missing.append("supply_voltage")
        questions.append(
            ClarificationQuestion(
                id="q_supply_voltage",
                field="supply_voltage",
                question="What is the nominal supply voltage (VDD)?",
                reason="Supply voltage is required for biasing and device sizing.",
            )
        )

    spec_names = {s.name.lower() for s in result.electrical_specifications}
    if "load capacitance" not in spec_names:
        missing.append("load_capacitance")
        questions.append(
            ClarificationQuestion(
                id="q_load_capacitance",
                field="load_capacitance",
                question="What is the target output load capacitance (CL) or load impedance?",
                reason="Load impedance directly determines bandwidth and output stage sizing.",
            )
        )

    if "power consumption" not in spec_names:
        missing.append("power_budget")

    if not any("pvt" in v.lower() for v in result.verification_requirements):
        missing.append("pvt_corners")

    for idx, amb in enumerate(result.ambiguous_values, start=1):
        questions.append(
            ClarificationQuestion(
                id=f"q_ambiguous_{idx}",
                field="electrical_specifications",
                question=f"Please clarify: {amb}",
                reason="Ambiguous specification cannot be used directly for sizing.",
            )
        )

    for idx, pdk_q in enumerate(result.pdk_compatibility_questions, start=1):
        questions.append(
            ClarificationQuestion(
                id=f"q_pdk_{idx}",
                field="pdk_name",
                question=pdk_q,
                reason="PDK device availability and voltage limits must be confirmed.",
            )
        )

    return missing, questions


def analyze_requirements(
    prompt: str,
    pdk_name: Optional[str] = None,
    process_node: Optional[str] = None,
    pdk_metadata: Optional[dict[str, Any]] = None,
    use_llm: bool = True,
) -> RequirementsAnalysisResult:
    """Run requirement extraction, normalization, gap/ambiguity detection, and PDK validation."""
    extraction_source = "deterministic"
    llm_data: Optional[dict[str, Any]] = None
    llm_confidence: Optional[float] = None

    if use_llm:
        provider = get_llm_provider()
        if provider is not None:
            system_prompt = (
                "Extract analog/IC design requirements as JSON with keys: "
                "circuit_type, design_objective, pdk_name, process_node, supply_voltage, "
                "common_mode_voltage, circuit_topology, input_stage, output_stage, "
                "required_sub_cells, feedback_configuration, confidence."
            )
            llm_data = provider.extract_json(system_prompt, prompt)
            if llm_data is not None:
                extraction_source = f"llm:{provider.name}"
                if isinstance(llm_data.get("confidence"), (int, float)):
                    llm_confidence = float(llm_data["confidence"])

    resolved_pdk, resolved_node = _extract_pdk_and_node(prompt, pdk_name, process_node)
    supply_voltage, supply_orig = _extract_supply_voltage(prompt)
    common_mode_voltage, cm_orig = _extract_common_mode_voltage(prompt)
    specs, ambiguous = _extract_electrical_specs(prompt, extraction_source)
    arch = _extract_architecture_details(prompt)
    sims, verifs = _extract_sim_and_verif(prompt)

    det_circuit_type, det_circuit_orig = _extract_circuit_type(prompt)
    circuit_type = (llm_data.get("circuit_type") if llm_data else None) or det_circuit_type
    design_objective = (
        (llm_data.get("design_objective") if llm_data else None)
        or prompt.strip().split(".")[0][:240]
    )

    pdk_validation = validate_pdk_compatibility(
        pdk_name=resolved_pdk,
        process_node=resolved_node,
        supply_voltage=supply_voltage,
        raw_prompt=prompt,
        pdk_metadata=pdk_metadata,
    )

    provenance: dict[str, RequirementProvenance] = {}
    if circuit_type:
        provenance["circuit_type"] = RequirementProvenance(
            original_text=det_circuit_orig or circuit_type,
            normalized_value=circuit_type,
            extraction_source=extraction_source,
            validation_status="extracted",
            confidence=llm_confidence,
        )
    if supply_voltage:
        provenance["supply_voltage"] = RequirementProvenance(
            original_text=supply_orig or supply_voltage,
            normalized_value=supply_voltage.replace(" V", ""),
            unit="V",
            extraction_source=extraction_source,
            validation_status="extracted",
            confidence=llm_confidence,
        )
    if common_mode_voltage:
        cm_val, cm_unit = common_mode_voltage.split(" ", 1)
        provenance["common_mode_voltage"] = RequirementProvenance(
            original_text=cm_orig or common_mode_voltage,
            normalized_value=cm_val,
            unit=cm_unit,
            extraction_source=extraction_source,
            validation_status="extracted",
            confidence=llm_confidence,
        )

    result = RequirementsAnalysisResult(
        circuit_type=circuit_type,
        design_objective=design_objective,
        pdk_name=pdk_validation.pdk_name or resolved_pdk,
        process_node=pdk_validation.process_node or resolved_node,
        supply_voltage=supply_voltage,
        common_mode_voltage=common_mode_voltage,
        electrical_specifications=specs,
        circuit_topology=arch["circuit_topology"],
        input_stage=arch["input_stage"],
        output_stage=arch["output_stage"],
        degeneration=arch["degeneration"],
        peaking=arch["peaking"],
        required_sub_cells=arch["required_sub_cells"],
        feedback_configuration=arch["feedback_configuration"],
        simulation_requirements=sims,
        verification_requirements=verifs,
        ambiguous_values=ambiguous,
        conflicting_requirements=pdk_validation.confirmed_incompatibilities,
        pdk_compatibility_questions=pdk_validation.questions,
        pdk_validation=pdk_validation,
        provenance=provenance,
        raw_prompt=prompt,
        extraction_source=extraction_source,
    )

    missing, questions = _detect_missing_and_questions(result)
    result.missing_parameters = missing
    result.clarification_questions = questions
    return result
