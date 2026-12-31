"""Numerical acceptance checks require an installed batch executable."""

import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app
from app.models.conversation import Run
from app.models.design import Design
from app.models.project import Project
from app.services.circuit_graph import RC, build, render
from app.services.knowledge_base import _load_reference_kb
from app.services.spice_runner import simulator_info


@pytest.fixture
def studio(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite:///" + str(tmp_path / "acceptance.db"),
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    monkeypatch.setattr(settings, "SIMULATION_OUTPUT_DIR", str(tmp_path / "runs"))

    def database():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = database

    def seed(spec):
        refs = [
            {"asset": r}
            for r in _load_reference_kb()
            if r["design_id"] == spec.get("reference")
        ]
        graph = build(spec, refs)
        graph.update(netlist=render(graph), technology="Generic / ideal")
        with Session(engine) as db:
            p = Project(name="Acceptance")
            db.add(p)
            db.flush()
            d = Design(
                project_id=p.id, design_name=spec["circuit_type"], circuit_type="analog"
            )
            db.add(d)
            db.flush()
            db.add(
                Run(
                    id="accepted",
                    conversation_id=d.id,
                    revision=1,
                    status="COMPLETED",
                    data={
                        "approved_at": "accepted",
                        "spec": spec,
                        "stages": [{}, {}, {}, {"output": graph}],
                    },
                )
            )
            db.commit()
        return graph

    with TestClient(app) as client:
        yield client, seed
    del app.dependency_overrides[get_db]
    engine.dispose()


def simulate(client, conditions):
    queued = client.post("/api/revisions/accepted/simulations", json=conditions)
    assert queued.status_code == 202, queued.text
    base = "/api/simulations/" + queued.json()["id"]
    for _ in range(200):
        run = client.get(base + "/status").json()
        if run["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
            break
        time.sleep(0.05)
    return client.get(base + "/report").json()


@pytest.mark.parametrize(
    "kind,reference",
    [
        (RC, None),
        ("Op-Amp", "IC01"),
        ("Differential CTLE", "IC02"),
        ("Ring Oscillator", None),
    ],
)
def test_electrical_acceptance(studio, kind, reference):
    if not simulator_info()["available"]:
        pytest.skip("Ngspice unavailable")
    client, seed = studio
    seed(
        dict(
            circuit_type=kind,
            supply_V=1.8,
            resistance_ohm=1000,
            capacitance_F=100e-9,
            stages=5 if kind == "Ring Oscillator" else 2,
            reference=reference,
            **(
                {
                    "gain_dB": 90,
                    "phase_margin_deg": 70,
                    "parameters": {
                        "gain_dB": {"operator": ">="},
                        "phase_margin_deg": {"operator": ">="},
                    },
                }
                if kind == "Op-Amp"
                else {}
            ),
        )
    )
    result = simulate(client, {})
    assert result["status"] == "COMPLETED", result.get("error")
    metrics = result["metrics"]
    assert result["waveforms"]
    if kind == RC:
        noise = simulate(client, {"analyses": ["noise"]})
        assert noise["status"] == "COMPLETED", noise.get("error")
        assert metrics["cutoff_Hz"] == pytest.approx(1591.55, rel=0.01)
    if kind == "Op-Amp":
        assert {v["status"] for v in result["verification"]} == {"PASS", "FAIL"}
        assert metrics["unity_gain_bandwidth_Hz"] > 0
        assert result["operating_point"] and "peak_slew_V_per_s" in metrics
    if kind == "Ring Oscillator":
        assert metrics["stage_delay_s"] == pytest.approx(
            1 / (10 * metrics["frequency_Hz"])
        )
    if kind == "Differential CTLE":
        assert metrics["peaking_gain_dB"] > 0
    print(kind, result["id"], metrics)
    assert result["id"] in [
        r["id"] for r in client.get("/api/revisions/accepted/simulations").json()
    ]


def test_unavailable(studio, monkeypatch):
    client, seed = studio
    seed(dict(circuit_type=RC, resistance_ohm=1000, capacitance_F=1e-7))
    monkeypatch.setattr(settings, "NGSPICE_PATH", "missing-circuitlab-executable")
    result = simulate(client, {})
    assert result["status"] == "FAILED" and "NGSPICE_PATH" in result["error"]


def test_invalid_graph_and_models():
    from copy import deepcopy

    from app.services.revision_testbench import validate_graph

    spec = dict(circuit_type="Ring Oscillator", stages=5, supply_V=1.8)
    graph = build(spec, [])
    graph.update(netlist=render(graph), technology="Generic / ideal")
    for change in [
        lambda d: d.update(id="Vdd"),
        lambda d: d.update(model="missing"),
        lambda d: d["pins"].update(gate="unconnected"),
    ]:
        bad = deepcopy(graph)
        change(bad["devices"][1])
        with pytest.raises(ValueError):
            validate_graph(bad, spec)


def test_timeout(studio, monkeypatch):
    client, seed = studio
    seed(dict(circuit_type=RC, resistance_ohm=1000, capacitance_F=100e-9))
    if not simulator_info()["available"]:
        pytest.skip("Ngspice unavailable")
    monkeypatch.setattr(settings, "NGSPICE_TIMEOUT_SECONDS", 0)
    result = simulate(client, {})
    assert result["status"] == "FAILED" and "timeout" in result["error"]


def test_absent_oscillation():
    from app.services.electrical_measurements import ring_metrics

    metrics, warnings = ring_metrics(
        {"time": [0, 1, 2, 3], "v(n1)": [0.9] * 4}, {"supply_V": 1.8, "stages": 5}, 0
    )
    assert warnings and "frequency_Hz" not in metrics


def test_sky130_corner(tmp_path):
    from app.services.circuit_graph import SKY
    from app.services.compatibility import paths
    from app.services.revision_testbench import (
        Conditions,
        deck,
        model_config,
        validate_graph,
    )
    from app.services.spice_parser import read_raw
    from app.services.spice_runner import run_batch

    root, lib, exe = paths()
    if not exe.exists() or not lib.exists():
        pytest.skip("SKY130A installation required")
    spec = dict(circuit_type="Ring Oscillator", stages=5, supply_V=1.8)
    graph = build(spec, [])
    graph.update(technology="SKY130A", netlist=render(graph, "sky130.lib.spice"))
    for d in graph["devices"]:
        if "model" in d:
            d["model"] = SKY[d["model"]]
    validate_graph(graph, spec)
    cfg = Conditions(corner="ss", temperature_C=60)
    model = model_config(graph, spec, cfg)
    (tmp_path / "circuit.cir").write_text(deck(graph, spec, cfg, model, "tran"))
    raw = run_batch(str(exe), tmp_path, 60, lambda: None)
    data = read_raw(raw, "Transient")
    assert max(data["v(n1)"]) > 1 and min(data["v(n1)"]) < 0.1


def test_cancelled_job(studio, monkeypatch):
    from app.services import revision_simulation

    client, seed = studio
    seed(dict(circuit_type=RC, resistance_ohm=1000, capacitance_F=100e-9))
    monkeypatch.setattr(revision_simulation.POOL, "submit", lambda *args: None)
    sid = client.post("/api/revisions/accepted/simulations", json={}).json()["id"]
    assert client.post(f"/api/simulations/{sid}/cancel").json()["status"] == "CANCELLED"
    assert client.get(f"/api/simulations/{sid}/results").json()["waveforms"] == []


def test_approved_optimization_creates_new_revision(studio):
    if not simulator_info()["available"]:
        pytest.skip("Ngspice unavailable")
    client, _ = studio
    pid = client.post("/api/projects", json={"name": "Filter sizing"}).json()["id"]
    cid = client.post(
        f"/api/projects/{pid}/designs",
        json={"design_name": "Filter", "circuit_type": "analog"},
    ).json()["id"]
    path = f"/api/conversations/{cid}/messages"
    initial = client.post(
        path,
        json={
            "text": "Design an RC low-pass filter with 1 kohm resistance and 100 nF capacitance. Target cutoff between 1900-2100 Hz. Use generic simulation.",
            "request_id": "filter",
        },
    ).json()
    rid = initial["run"]["id"]
    for _ in range(150):
        orig = client.get("/api/workflows/" + rid).json()
        if orig["status"] not in {"QUEUED", "IN_PROGRESS"}:
            break
        time.sleep(0.05)
    assert orig["status"] == "COMPLETED", orig["stages"][0]
    client.post("/api/workflows/" + rid + "/approve")
    original_deck = orig["stages"][3]["output"]["netlist"]
    sid = client.post("/api/revisions/" + rid + "/simulations", json={}).json()["id"]
    base = "/api/simulations/" + sid
    for _ in range(150):
        result = client.get(base).json()
        if result["status"] in {"COMPLETED", "FAILED"}:
            break
        time.sleep(0.05)
    assert result.get("proposal"), result
    assert (
        client.post(base + "/optimize", json={"max_iterations": 2}).status_code == 202
    )
    for _ in range(300):
        opt = client.get(base).json()["optimization"]
        if opt["status"] != "RUNNING":
            break
        time.sleep(0.05)
    assert (
        opt["status"] == "FINISHED" and opt["comparisons"][-1]["conclusion"] == "PASS"
    ), opt
    assert (
        client.get("/api/workflows/" + rid).json()["stages"][3]["output"]["netlist"]
        == original_deck
    )
    assert opt["comparisons"][0]["revision_id"] != rid


def test_missing_library_and_forbidden_directive(tmp_path, monkeypatch):
    from app.services.revision_testbench import Conditions, model_config, validate_graph

    monkeypatch.setattr(settings, "SKY130A_PATH", str(tmp_path / "missing"))
    graph = build(
        {"circuit_type": RC, "resistance_ohm": 1000, "capacitance_F": 100e-9}, []
    )
    graph.update(technology="SKY130A", netlist=render(graph, "sky130.lib.spice"))
    with pytest.raises(ValueError, match="library missing"):
        model_config(graph, {}, Conditions())
    graph["plan"].append(".control")
    with pytest.raises(ValueError, match="directive"):
        validate_graph(graph, {})


def test_wrdata_complex_and_invalid(tmp_path):
    from app.services.spice_parser import read_wrdata

    path = tmp_path / "ac.dat"
    path.write_text("frequency v(out) v(out)\n1e3 0.5 -0.5\n")
    assert read_wrdata(path)["v(out)"] == [0.5 - 0.5j]
    path.write_text("time v(out)\n1e-9 nan\n")
    with pytest.raises(ValueError):
        read_wrdata(path)


def test_live_child_timeout(tmp_path):
    from app.services.compatibility import paths
    from app.services.spice_runner import run_batch

    if not simulator_info()["available"]:
        pytest.skip("Ngspice unavailable")
    (tmp_path / "circuit.cir").write_text(
        "Timeout test\nV1 in 0 1\nR1 in 0 1k\n.tran 1p 100u\n.end\n"
    )
    with pytest.raises(ValueError, match="timeout"):
        run_batch(str(paths()[2]), tmp_path, 0, lambda: None)
