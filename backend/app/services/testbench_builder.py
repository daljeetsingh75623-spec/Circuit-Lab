from app.schemas.schematic import SchematicDocument
from app.schemas.simulation import SimulationType, TestbenchDeck
from app.services.netlist_builder import build_spice_netlist


def build_testbench_deck(
    doc: SchematicDocument,
    sim_type: SimulationType,
    vdd_v: float = 1.1,
    vcm_v: float = 0.55,
) -> TestbenchDeck:
    """Build a deterministic SPICE testbench deck for the given analysis type."""
    dut_netlist, exportable, warnings = build_spice_netlist(doc)
    top_name = doc.architecture_reference.replace(" ", "_")
    blocking: list[str] = []
    if not exportable:
        blocking.append("Schematic failed ERC validation.")
    if doc.unresolved_parameters:
        blocking.append(
            f"{len(doc.unresolved_parameters)} unresolved parameters/models remain."
        )

    analysis_cmd = {
        "dc": ".OP\n.DC VIN_DIFF -0.2 0.2 0.01",
        "ac": ".AC DEC 20 1e3 20e9",
        "transient": ".TRAN 10p 10n",
        "noise": ".NOISE V(VOUT_P,VOUT_N) VIN_DIFF DEC 10 1e3 10e9",
    }[sim_type]

    deck = "\n".join(
        [
            f"* Circuit Lab {sim_type.upper()} Testbench",
            dut_netlist,
            "",
            f"VDD VDD 0 DC {vdd_v}",
            "VSS VSS 0 DC 0",
            f"VCM VCM_REF 0 DC {vcm_v}",
            f"X_DUT {' '.join(p.name for p in doc.ports)} {top_name}",
            analysis_cmd,
            ".END",
        ]
    )

    return TestbenchDeck(
        sim_type=sim_type,
        title=f"{sim_type.upper()} Testbench",
        spice_deck=deck,
        ready_to_run=len(blocking) == 0,
        blocking_reasons=blocking,
    )
