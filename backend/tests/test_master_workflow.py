import pytest

from app.schemas.requirements import RequirementsAnalysisResult
from app.services import architecture_analyzer, architecture_to_schematic


@pytest.mark.parametrize(
    "circuit_type,extra_spec",
    [
        ("LDO", {"output_V": 1.2, "load_A": 0.05, "load_F": 1e-6}),
        ("Current Mirror", {"bias_A": 5e-5}),
        ("Differential Amplifier", {}),
        ("Ring Oscillator", {"stages": 5}),
    ],
)
def test_architecture_to_schematic_generic(circuit_type, extra_spec):
    reqs = RequirementsAnalysisResult(
        raw_prompt=f"Design a 1.8V {circuit_type}",
        circuit_type=circuit_type,
        supply_voltage="1.8 V",
        pdk_name="generic",
    )
    proposal = architecture_analyzer.generate_architecture(reqs, use_llm=False).model_dump(mode="json")
    spec = {"circuit_type": circuit_type, "supply_V": 1.8, "generic": True, **extra_spec}
    result = architecture_to_schematic.convert(proposal, spec, [], {"status": "SKIPPED"})
    assert result["generation_status"] == "generated_and_connectivity_validated"
    assert result["simulation_verified"] is False
    assert len(result["sub_circuits"]) == len(proposal["blocks"])
    assert len(result["devices"]) > 0
    assert ".end" in result["netlist"]


def test_convert_rejects_empty_proposal():
    with pytest.raises(ValueError, match="empty or missing ArchitectureProposal"):
        architecture_to_schematic.convert({}, {"circuit_type": "LDO", "supply_V": 1.8}, [], {"status": "SKIPPED"})


def test_convert_rejects_invalid_device_pins():
    proposal = {"blocks": [{"id": "b1", "name": "Test", "inputs": [], "outputs": []}]}
    bad_graph = {"devices": [{"id": "M1", "model": "N", "pins": {"d": ""}}], "blocks": ["Test"], "terminals": []}
    with pytest.raises(ValueError, match="Invalid device pins"):
        architecture_to_schematic.convert(proposal, {"circuit_type": "LDO", "supply_V": 1.8}, [], {"status": "SKIPPED", "validated_graph": bad_graph})
