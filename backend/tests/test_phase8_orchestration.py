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
    db_file = tmp_path / "test_phase8.db"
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


def _create_design(client: TestClient) -> str:
    proj = client.post("/api/projects", json={"name": "Phase 8 Proj"}).json()
    design = client.post(
        f"/api/projects/{proj['id']}/designs",
        json={"design_name": "Differential CTLE", "circuit_type": "analog"},
    ).json()
    return design["id"]


def test_full_six_stage_ctle_orchestration(client: TestClient) -> None:
    design_id = _create_design(client)
    ctle_prompt = (
        "Design a differential CTLE in gpdk045 (45nm) with 1.1 V supply, "
        "common-mode voltage 0.55 V, PMOS input pair, resistive source degeneration, "
        "switchable peaking capacitors, transmission gate, and CMFB OTA. "
        "Verify with AC and transient analysis."
    )

    # 1. Start workflow (Requirements)
    wf = client.post(
        f"/api/designs/{design_id}/workflow/start",
        json={"prompt": ctle_prompt, "use_llm": False},
    ).json()
    assert wf["lifecycle_state"] == "requirements_review"
    assert wf["stages"][0]["status"] == "review"

    # Cannot advance to architecture before approving requirements
    blocked = client.post(f"/api/designs/{design_id}/workflow/resume")
    assert blocked.status_code == 400

    # Approve requirements -> advance to architecture
    wf = client.post(
        f"/api/designs/{design_id}/workflow/approve",
        json={"stage": "requirements"},
    ).json()
    assert wf["current_stage"] == "architecture"

    # 2. Architecture
    wf = client.post(f"/api/designs/{design_id}/workflow/resume").json()
    assert wf["lifecycle_state"] == "architecture_review"
    wf = client.post(
        f"/api/designs/{design_id}/workflow/approve",
        json={"stage": "architecture"},
    ).json()
    assert wf["current_stage"] == "schematic"

    # 3. Schematic
    wf = client.post(f"/api/designs/{design_id}/workflow/resume").json()
    assert wf["lifecycle_state"] == "schematic_review"
    wf = client.post(
        f"/api/designs/{design_id}/workflow/approve",
        json={"stage": "schematic"},
    ).json()
    assert wf["current_stage"] == "sizing"

    # 4. Sizing
    wf = client.post(f"/api/designs/{design_id}/workflow/resume").json()
    assert wf["lifecycle_state"] == "sizing_review"
    wf = client.post(
        f"/api/designs/{design_id}/workflow/approve",
        json={"stage": "sizing"},
    ).json()
    assert wf["current_stage"] == "simulation"

    # 5. Simulation (ngspice unavailable -> blocked)
    with patch("app.services.spice_runner.detect_simulator", return_value=None):
        wf = client.post(f"/api/designs/{design_id}/workflow/resume").json()
    assert wf["stages"][4]["status"] == "blocked"
    assert wf["current_stage"] == "verification"

    # 6. Verification
    wf = client.post(f"/api/designs/{design_id}/workflow/resume").json()
    assert wf["stages"][5]["status"] == "blocked"

    # Artifacts & Engineering Report
    artifacts = client.get(f"/api/designs/{design_id}/artifacts").json()
    assert all(artifacts["artifacts"].values())

    report = client.get(f"/api/designs/{design_id}/report").json()
    assert report["design_id"] == design_id
    assert len(report["stages"]) == 6

    history = client.get(f"/api/designs/{design_id}/workflow/history").json()
    assert len(history["history"]) >= 9


def test_stale_downstream_and_reject_retry(client: TestClient) -> None:
    design_id = _create_design(client)
    client.post(
        f"/api/designs/{design_id}/workflow/start",
        json={"prompt": "Design a bandgap in sky130.", "use_llm": False},
    )
    client.post(
        f"/api/designs/{design_id}/workflow/approve",
        json={"stage": "requirements"},
    )
    client.post(f"/api/designs/{design_id}/workflow/resume")

    # Reject architecture
    rej = client.post(
        f"/api/designs/{design_id}/workflow/reject",
        json={"stage": "architecture", "notes": "Needs folded cascode"},
    ).json()
    assert rej["stages"][1]["status"] == "review"
    assert rej["stages"][1]["error"] == "Needs folded cascode"

    # Re-starting requirements marks architecture stale
    restarted = client.post(
        f"/api/designs/{design_id}/workflow/start",
        json={"prompt": "Design a folded-cascode op-amp in sky130.", "use_llm": False},
    ).json()
    assert restarted["stages"][1]["stale"] is True
    assert restarted["stages"][1]["status"] == "stale"
