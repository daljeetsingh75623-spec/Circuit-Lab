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
    db_file = tmp_path / "test_phase5.db"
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
    proj = client.post("/api/projects", json={"name": "CTLE Sizing"}).json()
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


def test_reject_unapproved_schematic(client: TestClient) -> None:
    proj = client.post("/api/projects", json={"name": "P"}).json()
    design = client.post(
        f"/api/projects/{proj['id']}/designs",
        json={"design_name": "D", "circuit_type": "analog"},
    ).json()
    r = client.post(f"/api/designs/{design['id']}/sizing/generate", json={})
    assert r.status_code == 400


def test_ctle_sizing_unresolved_without_authoritative_pdk(client: TestClient) -> None:
    project_id, design_id = _setup_approved_ctle_schematic(client)

    resp = client.post(
        f"/api/designs/{design_id}/sizing/generate",
        json={"use_llm": False},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "sizing_generated"
    sizing = body["sizing"]
    assert sizing["pdk_authoritative"] is False
    assert len(sizing["unresolved_parameters"]) > 0
    assert all(
        cs["pdk_validation_status"] == "unresolved"
        for cs in sizing["component_sizings"]
    )

    # AgentRun recorded
    runs = client.get(f"/api/projects/{project_id}/agent-runs").json()
    sizing_runs = [r for r in runs if r["agent_type"] == "sizing"]
    assert len(sizing_runs) == 1
    assert sizing_runs[0]["status"] == "completed"


def test_authoritative_pdk_sizing_optimize_apply_and_topology_preservation(
    client: TestClient,
) -> None:
    _, design_id = _setup_approved_ctle_schematic(client)

    auth_pdk = {
        "name": "gpdk045",
        "process_node": "45nm",
        "nominal_vdd_v": 1.1,
        "io_vdd_v": 1.8,
        "source": "foundry_pdk_v2",
        "version": "2.1.0",
        "pmos": {
            "model_name": "pmos1v",
            "polarity": "pmos",
            "min_l_um": 0.045,
            "max_l_um": 10.0,
            "min_w_um": 0.12,
            "max_w_um": 100.0,
            "vth_v": -0.35,
            "mu_cox_ua_v2": 90.0,
        },
    }

    gen_resp = client.post(
        f"/api/designs/{design_id}/sizing/generate",
        json={
            "pdk_metadata": auth_pdk,
            "target_tail_current_ua": 200.0,
            "target_vov_v": 0.15,
            "use_llm": False,
        },
    )
    assert gen_resp.status_code == 200
    sizing = gen_resp.json()["sizing"]
    assert sizing["pdk_authoritative"] is True
    m1_sizing = next(c for c in sizing["component_sizings"] if c["ref_des"] == "M1")
    assert m1_sizing["pdk_validation_status"] == "pdk_validated"
    assert isinstance(m1_sizing["proposed_parameters"]["W"], float)
    assert m1_sizing["proposed_parameters"]["L"] == 0.045

    # Run parameter sweep optimization
    opt_resp = client.post(
        f"/api/designs/{design_id}/sizing/optimize",
        json={
            "objective": {"objective": "maximize_bandwidth"},
            "target_component_ref": "M1",
            "w_min_um": 2.0,
            "w_max_um": 10.0,
            "steps": 5,
        },
    )
    assert opt_resp.status_code == 200
    assert len(opt_resp.json()["sizing"]["optimization_runs"]) == 1

    # Capture schematic nets & component IDs before apply
    sch_before = client.get(f"/api/designs/{design_id}/schematic").json()["schematic"]
    nets_before = sch_before["nets"]
    ids_before = [c["id"] for c in sch_before["components"]]

    # Apply sizing to schematic
    app_resp = client.post(f"/api/designs/{design_id}/sizing/apply")
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "sizing_applied"

    sch_after = client.get(f"/api/designs/{design_id}/schematic").json()["schematic"]
    assert sch_after["nets"] == nets_before
    assert [c["id"] for c in sch_after["components"]] == ids_before
    m1_after = next(c for c in sch_after["components"] if c["ref_des"] == "M1")
    assert m1_after["parameters"]["W"] == m1_sizing["proposed_parameters"]["W"]

    # Check revision history
    hist = client.get(f"/api/designs/{design_id}/sizing/history").json()
    assert len(hist["revisions"]) >= 3
