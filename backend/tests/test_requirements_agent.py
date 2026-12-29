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
    db_file = tmp_path / "test_phase2.db"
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


def _create_design(client: TestClient, name: str = "Test Design") -> tuple[str, str]:
    proj = client.post("/api/projects", json={"name": f"Proj {name}"}).json()
    design = client.post(
        f"/api/projects/{proj['id']}/designs",
        json={"design_name": name, "circuit_type": "analog"},
    ).json()
    return proj["id"], design["id"]


def test_ctle_requirements_extraction_and_flags(client: TestClient) -> None:
    project_id, design_id = _create_design(client, "Differential CTLE")
    ctle_prompt = (
        "Design a differential CTLE in gpdk045 with 2V I/O, PMOS input pair, "
        "RC source degeneration, transmission gate peaking switch, resistive loads, "
        "and CMFB. Target DC gain 6 dB, peaking 8 dB, GBWP 10."
    )

    resp = client.post(
        f"/api/designs/{design_id}/requirements/analyze",
        json={"prompt": ctle_prompt, "use_llm": False},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "requirements_analyzed"
    assert body["latest_run_id"] is not None

    reqs = body["requirements"]
    assert reqs["circuit_type"] == "Differential CTLE"
    assert reqs["pdk_name"] == "gpdk045"
    assert reqs["process_node"] == "45nm"
    assert reqs["input_stage"] == "PMOS differential pair"
    assert "CMFB OTA" in reqs["required_sub_cells"]
    assert "Transmission Gate" in reqs["required_sub_cells"]

    # Ambiguous GBWP without units/scope must be flagged
    assert "GBWP units and measurement scope are unspecified." in reqs["ambiguous_values"]

    # 2V I/O compatibility with gpdk045 must be flagged for PDK validation
    assert any(
        "2V I/O compatibility" in q and "PDK validation" in q
        for q in reqs["pdk_compatibility_questions"]
    )

    # Missing parameters must remain missing
    assert "supply_voltage" in reqs["missing_parameters"]
    assert "load_capacitance" in reqs["missing_parameters"]

    # Verify AgentRun was persisted as completed
    runs = client.get(f"/api/projects/{project_id}/agent-runs").json()
    assert len(runs) == 1
    assert runs[0]["id"] == body["latest_run_id"]
    assert runs[0]["status"] == "completed"
    assert runs[0]["agent_type"] == "requirements"


def test_general_opamp_extraction(client: TestClient) -> None:
    _, design_id = _create_design(client, "Two-Stage OpAmp")
    prompt = (
        "Design a two-stage op-amp in sky130 with 1.8V supply, "
        "DC gain 60 dB, GBWP 10 MHz, load 5 pF, and power 2 mW."
    )
    resp = client.post(
        f"/api/designs/{design_id}/requirements/analyze",
        json={"prompt": prompt, "use_llm": False},
    )
    assert resp.status_code == 200
    reqs = resp.json()["requirements"]
    assert reqs["circuit_type"] == "Op-Amp"
    assert reqs["pdk_name"] == "sky130"
    assert reqs["supply_voltage"] == "1.8 V"
    assert reqs["ambiguous_values"] == []


def test_requirements_get_put_and_approve_lifecycle(client: TestClient) -> None:
    _, design_id = _create_design(client, "Lifecycle Design")

    # Cannot approve before analysis
    pre_approve = client.post(f"/api/designs/{design_id}/requirements/approve")
    assert pre_approve.status_code == 400

    # Analyze
    client.post(
        f"/api/designs/{design_id}/requirements/analyze",
        json={"prompt": "Design an LDO regulator in sky130.", "use_llm": False},
    )

    # Get
    get_resp = client.get(f"/api/designs/{design_id}/requirements")
    assert get_resp.status_code == 200
    assert get_resp.json()["requirements"]["circuit_type"] == "LDO Regulator"

    # Put (edit supply_voltage and answer first clarification question)
    questions = get_resp.json()["requirements"]["clarification_questions"]
    if questions:
        questions[0]["answer"] = "1.8 V"
    put_resp = client.put(
        f"/api/designs/{design_id}/requirements",
        json={"supply_voltage": "1.8 V", "clarification_questions": questions},
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["status"] == "requirements_edited"
    assert put_resp.json()["requirements"]["supply_voltage"] == "1.8 V"

    # Approve
    approve_resp = client.post(f"/api/designs/{design_id}/requirements/approve")
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "requirements_approved"
    assert approve_resp.json()["requirements"]["approved"] is True
    assert approve_resp.json()["requirements"]["approved_at"] is not None
