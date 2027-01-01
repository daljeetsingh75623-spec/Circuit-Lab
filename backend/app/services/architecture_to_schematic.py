"""Convert an approved ArchitectureProposal into modular sub-circuits, validated devices, and SPICE netlist."""

from copy import deepcopy
from typing import Any

from app.services import compatibility
from app.services.circuit_graph import SKY, build, render


def convert(
    proposal: dict[str, Any],
    spec: dict[str, Any],
    matches: list[dict[str, Any]],
    pdk_report: dict[str, Any],
) -> dict[str, Any]:
    """Convert an approved ArchitectureProposal into a validated schematic & netlist."""
    if not proposal or not proposal.get("blocks"):
        raise ValueError("Cannot convert empty or missing ArchitectureProposal.")

    graph = deepcopy(pdk_report.get("validated_graph")) or build(spec, matches)
    sky = pdk_report.get("status") == "COMPLETED"
    library = (
        (pdk_report.get("model_library") or compatibility.paths()[1].as_posix())
        if sky
        else None
    )
    devices = graph.get("devices", [])
    for d in devices:
        pins = d.get("pins") or {}
        if not pins or any(v is None or str(v).strip() == "" for v in pins.values()):
            raise ValueError(f"Invalid device pins on {d.get('id', 'unknown')}.")
        if sky and "model" in d:
            if d["model"] not in SKY and not str(d["model"]).startswith("sky130_"):
                raise ValueError(f"Unsupported SKY130A device model: {d['model']}")
            d["model"] = SKY.get(d["model"], d["model"])

    graph.setdefault("temperature_C", spec.get("temperature_C", 27))
    netlist = render(graph, library, spec.get("corners", ["tt"])[0])

    sub_circuits = []
    for blk in proposal.get("blocks", []):
        sub_circuits.append(
            {
                "block_id": blk.get("id"),
                "block_type": blk.get("name"),
                "input_terminals": blk.get("inputs", []),
                "output_terminals": blk.get("outputs", []),
                "internal_devices": [d["id"] for d in devices],
                "implementation_status": "generated",
            }
        )

    return {
        **graph,
        "sub_circuits": sub_circuits,
        "netlist": netlist,
        "model_library": library,
        "technology": "SKY130A" if sky else "Generic / ideal",
        "supply_V": spec.get("supply_V"),
        "generation_status": "generated_and_connectivity_validated",
        "simulation_verified": False,
    }
