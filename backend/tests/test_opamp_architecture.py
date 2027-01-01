from app.schemas.requirements import RequirementsAnalysisResult
from app.services.architecture_analyzer import generate_architecture


def test_two_stage_miller_opamp_architecture():
    reqs = RequirementsAnalysisResult(
        raw_prompt="Design a two-stage Miller-compensated CMOS operational amplifier with 1.8V supply, 60dB DC gain, 10MHz UGBW, 60deg phase margin",
        circuit_type="Op-Amp",
        supply_voltage="1.8 V",
        pdk_name="SKY130A",
    )
    arch = generate_architecture(reqs, use_llm=False)
    names = [b.name for b in arch.blocks]
    assert "Input Differential Pair" in names
    assert "Active Load / Current Mirror" in names
    assert "Second Gain Stage" in names
    assert "Miller Compensation Network" in names
    assert "Bias Circuit" in names
    assert "Output Stage" in names
    assert len(arch.connections) >= 9
    assert all(b.role for b in arch.blocks)
