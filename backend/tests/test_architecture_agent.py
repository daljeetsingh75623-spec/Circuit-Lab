from collections.abc import Generator
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_phase3.db"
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


def _create_design(client: TestClient, name: str = "Arch Design") -> tuple[str, str]:
    proj = client.post("/api/projects", json={"name": f"Proj {name}"}).json()
    design = client.post(
        f"/api/projects/{proj['id']}/designs",
        json={"design_name": name, "circuit_type": "analog"},
    ).json()
    return proj["id"], design["id"]


def test_reject_unapproved_or_unanalyzed_requirements(client: TestClient) -> None:
    _, design_id = _create_design(client, "Unapproved")

    # No requirements analyzed yet
    r1 = client.post(
        f"/api/designs/{design_id}/architecture/generate",
        json={"use_llm": False},
    )
    assert r1.status_code == 400

    # Analyzed but not approved
    client.post(
        f"/api/designs/{design_id}/requirements/analyze",
        json={"prompt": "Design a differential CTLE in gpdk045.", "use_llm": False},
    )
    r2 = client.post(
        f"/api/designs/{design_id}/architecture/generate",
        json={"use_llm": False},
    )
    assert r2.status_code == 400
    assert "approved" in r2.json()["detail"].lower()


def test_ctle_architecture_generation_and_lifecycle(client: TestClient) -> None:
    project_id, design_id = _create_design(client, "Differential CTLE")
    ctle_prompt = (
        "Design a differential CTLE in gpdk045 (45nm) with 1.1 V supply, "
        "common-mode voltage 0.55 V, PMOS input pair, resistive source degeneration, "
        "switchable peaking capacitors, transmission gate, and CMFB OTA. "
        "Verify with AC and transient analysis."
    )
    client.post(
        f"/api/designs/{design_id}/requirements/analyze",
        json={"prompt": ctle_prompt, "use_llm": False},
    )
    client.post(f"/api/designs/{design_id}/requirements/approve")

    gen_resp = client.post(
        f"/api/designs/{design_id}/architecture/generate",
        json={"use_llm": False, "notes": "Keep peaking switchable"},
    )
    assert gen_resp.status_code == 200
    body = gen_resp.json()
    assert body["status"] == "architecture_generated"
    assert body["latest_run_id"] is not None

    arch = body["architecture"]
    assert arch["circuit_type"] == "Differential CTLE"
    assert "CTLE" in arch["recommended_topology"]
    assert len(arch["blocks"]) >= 5
    sub_cell_names = {s["name"] for s in arch["sub_cells"]}
    assert {"Transmission Gate", "CMFB OTA"}.issubset(sub_cell_names)
    assert len(arch["connections"]) >= 5
    assert len(arch["alternatives"]) >= 1

    # PDK is example catalog -> not_verified
    pdk_check = next(f for f in arch["feasibility_checks"] if f["id"] == "feas_pdk")
    assert pdk_check["status"] == "not_verified"

    # GET persisted architecture
    get_resp = client.get(f"/api/designs/{design_id}/architecture")
    assert get_resp.status_code == 200
    assert get_resp.json()["architecture"]["status"] == "generated"

    # PUT edit architecture
    put_resp = client.put(
        f"/api/designs/{design_id}/architecture",
        json={"topology_rationale": "Updated rationale for CTLE peaking."},
    )
    assert put_resp.status_code == 200
    assert put_resp.json()["status"] == "architecture_edited"
    assert put_resp.json()["architecture"]["status"] == "edited"
    assert put_resp.json()["architecture"]["approved"] is False

    # POST approve architecture
    app_resp = client.post(f"/api/designs/{design_id}/architecture/approve")
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "architecture_approved"
    assert app_resp.json()["architecture"]["status"] == "approved"
    assert app_resp.json()["architecture"]["approved"] is True

    # Verify AgentRun lifecycle
    runs = client.get(f"/api/projects/{project_id}/agent-runs").json()
    arch_runs = [r for r in runs if r["agent_type"] == "architecture"]
    assert len(arch_runs) == 1
    assert arch_runs[0]["status"] == "completed"


def test_generic_opamp_architecture_and_llm_fallback(client: TestClient) -> None:
    _, design_id = _create_design(client, "OpAmp")
    client.post(
        f"/api/designs/{design_id}/requirements/analyze",
        json={"prompt": "Design a two-stage op-amp in sky130 with 1.8V supply.", "use_llm": False},
    )
    client.post(f"/api/designs/{design_id}/requirements/approve")

    # Test LLM timeout / failure fallback (provider returns None)
    mock_provider_fail = MagicMock()
    mock_provider_fail.name = "openai-compatible"
    mock_provider_fail.extract_json.return_value = None
    with patch("app.services.architecture_analyzer.get_llm_provider", return_value=mock_provider_fail):
        resp = client.post(
            f"/api/designs/{design_id}/architecture/generate",
            json={"use_llm": True},
        )
        assert resp.status_code == 200
        arch = resp.json()["architecture"]
        assert arch["circuit_type"] == "Op-Amp"
        assert arch["provenance"]["extraction_source"] == "deterministic"

    # Test valid mocked LLM rationale
    mock_provider_ok = MagicMock()
    mock_provider_ok.name = "openai-compatible"
    mock_provider_ok.extract_json.return_value = {"topology_rationale": "LLM-assisted rationale"}
    with patch("app.services.architecture_analyzer.get_llm_provider", return_value=mock_provider_ok):
        resp2 = client.post(
            f"/api/designs/{design_id}/architecture/generate",
            json={"use_llm": True},
        )
        assert resp2.status_code == 200
        arch2 = resp2.json()["architecture"]
        assert arch2["topology_rationale"] == "LLM-assisted rationale"
        assert arch2["provenance"]["extraction_source"] == "llm:openai-compatible"


def test_architecture_error_handling(client: TestClient) -> None:
    assert client.get("/api/designs/nonexistent/architecture").status_code == 404
    _, design_id = _create_design(client, "Empty")
    assert client.put(f"/api/designs/{design_id}/architecture", json={}).status_code == 400
    assert client.post(f"/api/designs/{design_id}/architecture/approve").status_code == 400
