from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, get_db
from app.main import app
from app.models.agent_run import AgentRun


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_circuit_lab.db"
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


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "service" in data
    assert "version" in data


def test_registered_agents(client: TestClient) -> None:
    response = client.get("/api/agents")
    assert response.status_code == 200
    agents = response.json()
    assert len(agents) == 6
    agent_types = {a["agent_type"] for a in agents}
    assert agent_types == {
        "requirements",
        "architecture",
        "schematic",
        "sizing",
        "simulation",
        "verification",
    }
    implemented_map = {a["agent_type"]: a["implemented"] for a in agents}
    assert implemented_map["requirements"] is True
    assert implemented_map["architecture"] is True
    assert implemented_map["schematic"] is True
    assert implemented_map["sizing"] is True
    assert all(
        implemented_map[k] is False
        for k in ("simulation", "verification")
    )


def test_project_crud_and_persistence(client: TestClient) -> None:
    create_resp = client.post(
        "/api/projects",
        json={
            "name": "Low-Noise OpAmp",
            "description": "Two-stage folded cascode op-amp",
            "target_process_node": "65nm",
            "pdk_name": "sky130",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    project_id = created["id"]
    assert created["name"] == "Low-Noise OpAmp"
    assert created["status"] == "draft"

    list_resp = client.get("/api/projects")
    assert list_resp.status_code == 200
    assert any(p["id"] == project_id for p in list_resp.json())

    get_resp = client.get(f"/api/projects/{project_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["pdk_name"] == "sky130"

    update_resp = client.put(
        f"/api/projects/{project_id}",
        json={"status": "active", "description": "Updated description"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["status"] == "active"
    assert update_resp.json()["description"] == "Updated description"

    delete_resp = client.delete(f"/api/projects/{project_id}")
    assert delete_resp.status_code == 204

    after_delete = client.get(f"/api/projects/{project_id}")
    assert after_delete.status_code == 404


def test_design_crud_and_project_relationship(client: TestClient) -> None:
    proj_resp = client.post("/api/projects", json={"name": "Bandgap Reference"})
    assert proj_resp.status_code == 201
    project_id = proj_resp.json()["id"]

    design_resp = client.post(
        f"/api/projects/{project_id}/designs",
        json={
            "design_name": "Brokaw BGR",
            "circuit_type": "bandgap",
            "requirements_json": {"vref_v": 1.2, "temp_range_c": [-40, 125]},
        },
    )
    assert design_resp.status_code == 201
    design = design_resp.json()
    design_id = design["id"]
    assert design["project_id"] == project_id
    assert design["requirements_json"]["vref_v"] == 1.2

    list_resp = client.get(f"/api/projects/{project_id}/designs")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    get_resp = client.get(f"/api/designs/{design_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["design_name"] == "Brokaw BGR"

    put_resp = client.put(
        f"/api/designs/{design_id}",
        json={"status": "in_review", "architecture_json": {"topology": "brokaw"}},
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["status"] == "in_review"
    assert put_resp.json()["architecture_json"]["topology"] == "brokaw"

    # Deleting parent project cascades to designs
    del_proj = client.delete(f"/api/projects/{project_id}")
    assert del_proj.status_code == 204
    assert client.get(f"/api/designs/{design_id}").status_code == 404


def test_invalid_ids_and_validation_errors(client: TestClient) -> None:
    assert client.get("/api/projects/nonexistent-id").status_code == 404
    assert client.put("/api/projects/nonexistent-id", json={"name": "X"}).status_code == 404
    assert client.delete("/api/projects/nonexistent-id").status_code == 404

    assert (
        client.post(
            "/api/projects/nonexistent-id/designs",
            json={"design_name": "D1", "circuit_type": "opamp"},
        ).status_code
        == 404
    )
    assert client.get("/api/designs/nonexistent-id").status_code == 404
    assert client.get("/api/agent-runs/nonexistent-id").status_code == 404

    # Validation error: empty project name
    bad_proj = client.post("/api/projects", json={"name": ""})
    assert bad_proj.status_code == 422


def test_agent_run_retrieval(client: TestClient, db_session: Session) -> None:
    proj_resp = client.post("/api/projects", json={"name": "LDO Regulator"})
    project_id = proj_resp.json()["id"]

    run = AgentRun(
        project_id=project_id,
        agent_type="requirements",
        status="queued",
        input_json={"target_vout": 1.8},
    )
    db_session.add(run)
    db_session.commit()
    db_session.refresh(run)

    list_resp = client.get(f"/api/projects/{project_id}/agent-runs")
    assert list_resp.status_code == 200
    runs = list_resp.json()
    assert len(runs) == 1
    assert runs[0]["id"] == run.id
    assert runs[0]["status"] == "queued"

    get_resp = client.get(f"/api/agent-runs/{run.id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["agent_type"] == "requirements"
