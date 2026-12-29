import re
from dataclasses import dataclass

from app.schemas.architecture import ArchitectureAlternative
from app.schemas.requirements import RequirementsAnalysisResult


@dataclass(frozen=True)
class TopologySelection:
    """Selected primary topology, rationale, and qualitative alternatives."""

    recommended_topology: str
    rationale: str
    alternatives: list[ArchitectureAlternative]


def select_topology(reqs: RequirementsAnalysisResult) -> TopologySelection:
    """Select primary circuit topology and qualitative alternatives from requirements."""
    ctype = (reqs.circuit_type or "").lower()

    if "ctle" in ctype:
        return TopologySelection(
            recommended_topology=(
                "Differential PMOS-input RC source-degenerated CTLE with resistive loads and CMFB"
            ),
            rationale=(
                "Matches the required PMOS differential input pair, resistive source degeneration, "
                "switchable peaking capacitors, and common-mode feedback for controlled output DC level."
            ),
            alternatives=[
                ArchitectureAlternative(
                    id="alt_active_inductor_ctle",
                    name="Active-Inductor Peaking CTLE",
                    summary="Uses active inductive loads instead of passive RC source degeneration.",
                    performance="Higher peaking bandwidth potential, but higher noise.",
                    power="Comparable or slightly higher due to active load biasing.",
                    area="Smaller passive area (no large degeneration capacitors).",
                    complexity="Moderate",
                    stability="Requires careful peaking-pole damping.",
                    implementation_difficulty="Moderate",
                ),
                ArchitectureAlternative(
                    id="alt_nmos_ctle",
                    name="NMOS-Input Differential CTLE",
                    summary="Uses NMOS input pair for higher transconductance per unit current.",
                    performance="Higher gm/Id, but lower input common-mode range near ground.",
                    power="Potentially lower for same bandwidth.",
                    area="Smaller input pair area.",
                    complexity="Low-Moderate",
                    stability="Similar CMFB stability considerations.",
                    implementation_difficulty="Low-Moderate",
                ),
            ],
        )

    if re.search(r"\b(?:op[- \u2010-\u2015]?amp|operational amplifier|ota)\b", ctype):
        return TopologySelection(
            recommended_topology="Two-stage Miller-compensated differential OTA",
            rationale=(
                "Provides high DC gain and rail-to-rail output swing with straightforward "
                "frequency compensation."
            ),
            alternatives=[
                ArchitectureAlternative(
                    id="alt_folded_cascode",
                    name="Folded-Cascode OTA",
                    summary="Single-stage high-output-impedance topology.",
                    performance="Higher bandwidth and better PSRR, but lower output swing.",
                    power="Comparable",
                    area="Moderate",
                    complexity="Moderate",
                    stability="Load-compensated (dominant pole at output).",
                    implementation_difficulty="Moderate",
                )
            ],
        )

    if "ldo" in ctype:
        return TopologySelection(
            recommended_topology="PMOS pass-transistor LDO with error amplifier and resistive feedback",
            rationale=(
                "Supports low-dropout regulation with simple loop compensation and "
                "standard error-amplifier feedback."
            ),
            alternatives=[
                ArchitectureAlternative(
                    id="alt_nmos_ldo",
                    name="NMOS Source-Follower LDO (with charge pump)",
                    summary="Uses an NMOS pass device for fast transient response.",
                    performance="Better PSRR and transient load regulation.",
                    power="Requires gate-drive boost/charge pump.",
                    area="Larger due to charge pump.",
                    complexity="High",
                    stability="Inherently stable output pole.",
                    implementation_difficulty="High",
                )
            ],
        )

    return TopologySelection(
        recommended_topology=f"Modular {reqs.circuit_type or 'Analog'} Architecture",
        rationale=(
            "Structured around the extracted input/output stages, feedback configuration, "
            "and required sub-cells."
        ),
        alternatives=[],
    )
