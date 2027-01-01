import pytest

from app.services import circuit_graph, compatibility


def test_ldo_template_structure_and_divider_ratio():
    spec = {
        "circuit_type": "LDO",
        "supply_V": 1.8,
        "output_V": 1.2,
        "vref_V": 0.6,
        "load_F": 1e-6,
        "load_A": 0.05,
        "generic": True,
    }
    graph = circuit_graph.build(spec, [])
    ids = {d["id"] for d in graph["devices"]}
    assert {"Vdd", "Vref", "M1", "M2", "M3", "M4", "M5", "M6", "Iref", "Mp", "Rfb1", "Rfb2", "Cout", "Rload"} <= ids
    rfb1 = next(d for d in graph["devices"] if d["id"] == "Rfb1")
    rfb2 = next(d for d in graph["devices"] if d["id"] == "Rfb2")
    assert float(rfb1["value"]) == pytest.approx(float(rfb2["value"]))
    rload = next(d for d in graph["devices"] if d["id"] == "Rload")
    assert float(rload["value"]) == pytest.approx(1.2 / 0.05)
    assert any("unverified" in b.lower() for b in graph["blocks"])


def test_ldo_generic_compatibility():
    spec = {
        "circuit_type": "LDO",
        "supply_V": 1.8,
        "output_V": 1.2,
        "load_F": 1e-6,
        "load_A": 0.05,
        "generic": True,
    }
    report = compatibility.validate(spec, lambda: circuit_graph.build(spec, []))
    assert report["status"] in ("COMPLETED", "SKIPPED")


def test_ldo_sky130_compatibility():
    if not all(compatibility.status()[k] for k in ("pdk_available", "ngspice_available")):
        pytest.skip("SKY130A + ngspice required")
    spec = {
        "circuit_type": "LDO",
        "supply_V": 1.8,
        "output_V": 1.2,
        "load_F": 1e-6,
        "load_A": 0.05,
        "pdk": "SKY130A",
        "generic": False,
    }
    report = compatibility.validate(spec, lambda: circuit_graph.build(spec, []))
    assert report["status"] in ("COMPLETED", "SKIPPED")
