from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_phase4.db"
    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _setup_approved_ctle_architecture(client: TestClient) -> tuple[str, str]:
    proj = client.post("/api/projects", json={"name": "CTLE Proj"}).json()
    design = client.post(
        f"/api/projects/{proj['id']}/designs",
        json={"design_name": "Differential CTLE", "circuit_type": "analog"},
    ).json()
    design_id = design["id"]
    prompt = (
        "Design a differential CTLE in gpdk045 (45nm) with 1.1 V supply, "
        "common-mode voltage 0.55 V, PMOS input pair, resistive source degeneration, "
        "switchable peaking capacitors, transmission gate, and CMFB OTA. "
        "Verify with AC and transient analysis."
    )
    client.post(
        f"/api/designs/{design_id}/requirements/analyze",
        json={"prompt": prompt, "use_llm": False},
    )
    client.post(f"/api/designs/{design_id}/requirements/approve")
    client.post(f"/api/designs/{design_id}/architecture/generate", json={"use_llm": False})
    client.post(f"/api/designs/{design_id}/architecture/approve")
    return proj["id"], design_id


def test_reject_unapproved_architecture(client: TestClient) -> None:
    proj = client.post("/api/projects", json={"name": "P"}).json()
    design = client.post(
        f"/api/projects/{proj['id']}/designs",
        json={"design_name": "D", "circuit_type": "analog"},
    ).json()
    r = client.post(f"/api/designs/{design['id']}/schematic/generate", json={})
    assert r.status_code == 400


def test_ctle_schematic_generation_validation_and_spice_export(client: TestClient) -> None:
    project_id, design_id = _setup_approved_ctle_architecture(client)

    gen_resp = client.post(
        f"/api/designs/{design_id}/schematic/generate",
        json={"use_llm": False},
    )
    assert gen_resp.status_code == 200
    body = gen_resp.json()
    assert body["status"] == "schematic_generated"
    assert body["latest_run_id"] is not None

    sch = body["schematic"]
    ref_des = {c["ref_des"] for c in sch["components"]}
    assert {"M_TAIL", "M1", "M2", "R_DEG", "C_DEG", "X_TG", "R_LP", "R_LN", "X_CMFB"}.issubset(ref_des)

    # MOSFETs have 4 terminals
    m1 = next(c for c in sch["components"] if c["ref_des"] == "M1")
    assert {p["name"] for p in m1["pins"]} == {"D", "G", "S", "B"}
    assert m1["parameters"]["W"] == "{W_M1}"

    # Hierarchical sub-cells preserved
    cell_names = {c["name"] for c in sch["cells"]}
    assert {"TransmissionGate", "CMFB_OTA"}.issubset(cell_names)

    # Validation passed ERC
    assert sch["validation"]["erc_executed"] is True
    assert sch["validation"]["valid"] is True
    assert len(sch["unresolved_parameters"]) > 0

    # Deterministic SPICE netlist export
    nl1 = client.get(f"/api/designs/{design_id}/schematic/netlist").json()
    nl2 = client.get(f"/api/designs/{design_id}/schematic/netlist").json()
    assert nl1["exportable"] is True
    assert nl1["netlist"] == nl2["netlist"]
    assert ".SUBCKT TransmissionGate" in nl1["netlist"]
    assert ".SUBCKT CMFB_OTA" in nl1["netlist"]
    assert "M1 VOUT_P VIN_P SRC_P VDD" in nl1["netlist"]

    # AgentRun recorded
    runs = client.get(f"/api/projects/{project_id}/agent-runs").json()
    sch_runs = [r for r in runs if r["agent_type"] == "schematic"]
    assert len(sch_runs) == 1
    assert sch_runs[0]["status"] == "completed"


def test_schematic_editing_erc_errors_and_approval_gate(client: TestClient) -> None:
    _, design_id = _setup_approved_ctle_architecture(client)
    client.post(f"/api/designs/{design_id}/schematic/generate", json={"use_llm": False})

    sch = client.get(f"/api/designs/{design_id}/schematic").json()["schematic"]

    # Introduce a floating pin and invalid net reference
    sch["components"][0]["pins"][0]["net_id"] = None
    sch["components"][1]["pins"][0]["net_id"] = "NONEXISTENT_NET"

    put_resp = client.put(
        f"/api/designs/{design_id}/schematic",
        json={"components": sch["components"]},
    )
    assert put_resp.status_code == 200
    edited = put_resp.json()["schematic"]
    assert edited["revision"] == 2
    assert edited["validation"]["valid"] is False
    assert len(edited["validation"]["errors"]) >= 2

    # Approval must be blocked when ERC errors remain
    app_fail = client.post(f"/api/designs/{design_id}/schematic/approve")
    assert app_fail.status_code == 422

    # Fix errors and revalidate
    edited["components"][0]["pins"][0]["net_id"] = "VTAIL"
    edited["components"][1]["pins"][0]["net_id"] = "VOUT_P"
    client.put(
        f"/api/designs/{design_id}/schematic",
        json={"components": edited["components"]},
    )
    val_resp = client.post(f"/api/designs/{design_id}/schematic/validate")
    assert val_resp.json()["schematic"]["validation"]["valid"] is True

    app_ok = client.post(f"/api/designs/{design_id}/schematic/approve")
    assert app_ok.status_code == 200
    assert app_ok.json()["status"] == "schematic_approved"
    assert app_ok.json()["schematic"]["approved"] is True
