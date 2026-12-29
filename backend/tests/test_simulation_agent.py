from collections.abc import Generator
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_phase6.db"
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


def _setup_approved_ctle_schematic(client: TestClient) -> tuple[str, str]:
    proj = client.post("/api/projects", json={"name": "CTLE Sim"}).json()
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
    client.post(f"/api/designs/{design_id}/schematic/generate", json={"use_llm": False})
    client.post(f"/api/designs/{design_id}/schematic/approve")
    return proj["id"], design_id


def test_reject_unapproved_schematic_for_simulation(client: TestClient) -> None:
    proj = client.post("/api/projects", json={"name": "P"}).json()
    design = client.post(
        f"/api/projects/{proj['id']}/designs",
        json={"design_name": "D", "circuit_type": "analog"},
    ).json()
    r = client.post(f"/api/designs/{design['id']}/simulation/run", json={})
    assert r.status_code == 400


def test_ctle_simulation_testbench_generation_and_persistence(client: TestClient) -> None:
    project_id, design_id = _setup_approved_ctle_schematic(client)

    with patch("app.services.spice_runner.detect_simulator", return_value=None):
        resp = client.post(
            f"/api/designs/{design_id}/simulation/run",
            json={"analyses": ["ac", "transient"], "vdd_v": 1.1, "vcm_v": 0.55},
        )
    assert resp.status_code == 200
    body = resp.json()
    sim = body["simulation"]
    assert sim["simulator_available"] is False
    assert sim["status"] == "simulator_unavailable"
    assert len(sim["testbenches"]) == 2
    assert sim["testbenches"][0]["sim_type"] == "ac"
    assert ".AC DEC 20 1e3 20e9" in sim["testbenches"][0]["spice_deck"]
    assert sim["metrics"] == []

    # Persisted retrieval
    get_resp = client.get(f"/api/designs/{design_id}/simulation")
    assert get_resp.status_code == 200
    assert get_resp.json()["simulation"]["simulation_id"] == sim["simulation_id"]

    # AgentRun recorded
    runs = client.get(f"/api/projects/{project_id}/agent-runs").json()
    sim_runs = [r for r in runs if r["agent_type"] == "simulation"]
    assert len(sim_runs) == 1
    assert sim_runs[0]["status"] == "completed"
