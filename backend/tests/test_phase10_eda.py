from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.main import app
from app.schemas.simulation import SimulationMetric, SimulationRunResult
from app.schemas.sizing import ComponentSizing, SizingResult, SizingValidationResult
from app.services.optimization_engine import evaluate_simulation_feedback
from app.services.spice_parser import parse_ngspice_output


def test_ngspice_output_parser() -> None:
    stdout = """
    Doing analysis at TEMP = 27.000000 and TNOM = 27.000000
    dc_gain = 1.420000e+01
    bw_3db = 2.500000e+09
    """
    metrics, errors = parse_ngspice_output(stdout, "")
    assert errors == []
    assert len(metrics) == 2
    assert metrics[0].name == "dc_gain"
    assert metrics[0].value == 14.2
    assert metrics[0].unit == "dB"
    assert metrics[1].name == "bw_3db"
    assert metrics[1].value == 2.5e9
    assert metrics[1].unit == "Hz"


def test_ngspice_error_parser() -> None:
    _, errors = parse_ngspice_output("", "Error: singular matrix: check nodes")
    assert len(errors) == 1
    assert "singular matrix" in errors[0]


def test_eda_status_endpoint() -> None:
    with TestClient(app) as client:
        r = client.get("/api/eda/status")
        assert r.status_code == 200
        tools = r.json()["tools"]
        assert set(tools.keys()) == {"ngspice", "klayout", "magic", "netgen"}


def test_simulation_driven_sizing_feedback() -> None:
    sizing = SizingResult(
        sizing_id="s1",
        design_id="d1",
        schematic_id="sch1",
        component_sizings=[
            ComponentSizing(
                component_id="c1",
                ref_des="M1",
                component_type="pmos",
                proposed_parameters={"W": 4.0, "L": 0.045},
                calculation_method="square_law",
                input_source="test",
                explanation="test",
            )
        ],
        validation=SizingValidationResult(valid=True),
        created_at=datetime.now(timezone.utc),
    )

    sim_low = SimulationRunResult(
        simulation_id="sim1",
        design_id="d1",
        schematic_id="sch1",
        simulator_available=True,
        status="completed",
        metrics=[SimulationMetric(name="dc_gain", value=4.5, unit="dB")],
        created_at=datetime.now(timezone.utc),
    )
    fb_low = evaluate_simulation_feedback(sizing, sim_low, target_min_gain_db=6.0)
    assert fb_low.converged is False
    assert fb_low.proposed_parameters["W"] == 5.0

    sim_ok = SimulationRunResult(
        simulation_id="sim2",
        design_id="d1",
        schematic_id="sch1",
        simulator_available=True,
        status="completed",
        metrics=[SimulationMetric(name="dc_gain", value=7.2, unit="dB")],
        created_at=datetime.now(timezone.utc),
    )
    fb_ok = evaluate_simulation_feedback(sizing, sim_ok, target_min_gain_db=6.0)
    assert fb_ok.converged is True
