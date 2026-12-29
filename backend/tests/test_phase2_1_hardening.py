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
from app.services.llm_provider import OpenAICompatibleProvider, get_llm_provider
from app.services.pdk_validator import validate_pdk_compatibility


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_phase2_1.db"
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


def _create_design(client: TestClient, name: str = "Hardening Design") -> tuple[str, str]:
    proj = client.post("/api/projects", json={"name": f"Proj {name}"}).json()
    design = client.post(
        f"/api/projects/{proj['id']}/designs",
        json={"design_name": name, "circuit_type": "analog"},
    ).json()
    return proj["id"], design["id"]


def test_ctle_exact_values_and_provenance(client: TestClient) -> None:
    _, design_id = _create_design(client, "Differential CTLE")
    prompt = (
        "Design a differential CTLE in gpdk045 (45nm) with 1.1 V supply, "
        "common-mode voltage 0.55 V, PMOS input pair, resistive source degeneration, "
        "switchable peaking capacitors, transmission gate, and CMFB OTA. "
        "Verify with AC and transient analysis."
    )
    resp = client.post(
        f"/api/designs/{design_id}/requirements/analyze",
        json={"prompt": prompt, "use_llm": False},
    )
    assert resp.status_code == 200
    reqs = resp.json()["requirements"]

    assert reqs["circuit_type"] == "Differential CTLE"
    assert reqs["pdk_name"] == "gpdk045"
    assert reqs["process_node"] == "45nm"
    assert reqs["supply_voltage"] == "1.1 V"
    assert reqs["common_mode_voltage"] == "0.55 V"
    assert reqs["input_stage"] == "PMOS differential pair"
    assert reqs["degeneration"] == "Resistive"
    assert reqs["peaking"] == "Switchable degeneration capacitors"
    assert "Transmission Gate" in reqs["required_sub_cells"]
    assert "CMFB OTA" in reqs["required_sub_cells"]
    assert "AC analysis" in reqs["verification_requirements"]
    assert "Transient analysis" in reqs["verification_requirements"]

    # Successfully extracted supply_voltage must not be classified as missing
    assert "supply_voltage" not in reqs["missing_parameters"]

    # Provenance preserved
    assert reqs["provenance"]["supply_voltage"]["unit"] == "V"
    assert reqs["provenance"]["supply_voltage"]["normalized_value"] == "1.1"
    assert reqs["provenance"]["supply_voltage"]["extraction_source"] == "deterministic"
    assert reqs["provenance"]["common_mode_voltage"]["unit"] == "V"
    assert reqs["provenance"]["common_mode_voltage"]["normalized_value"] == "0.55"


def test_pdk_validation_provenance_and_authoritative_metadata() -> None:
    # Example catalog -> not_verified
    ex = validate_pdk_compatibility("gpdk045", "45nm", "2.0 V", "2V I/O")
    assert ex.validation_status == "not_verified"
    assert ex.metadata_source == "example_catalog"
    assert ex.compatible is None
    assert ex.confirmed_incompatibilities == []

    # Unknown PDK -> not_verified
    unk = validate_pdk_compatibility("custom_pdk_99", None, "1.8 V", "")
    assert unk.validation_status == "not_verified"
    assert unk.metadata_source == "none"

    # Authoritative user-supplied metadata -> verified
    auth_ok = validate_pdk_compatibility(
        "gpdk045",
        "45nm",
        "1.1 V",
        "",
        pdk_metadata={
            "name": "gpdk045",
            "process_node": "45nm",
            "nominal_vdd_v": 1.1,
            "io_vdd_v": 1.8,
            "source": "foundry_pdk_v2",
            "version": "2.1.0",
        },
    )
    assert auth_ok.validation_status == "verified"
    assert auth_ok.compatible is True
    assert auth_ok.metadata_source == "foundry_pdk_v2"
    assert auth_ok.metadata_version == "2.1.0"

    # Authoritative metadata violated -> incompatible
    auth_bad = validate_pdk_compatibility(
        "gpdk045",
        "45nm",
        "2.5 V",
        "2.5V I/O",
        pdk_metadata={
            "name": "gpdk045",
            "process_node": "45nm",
            "nominal_vdd_v": 1.1,
            "io_vdd_v": 1.8,
            "source": "foundry_pdk_v2",
            "version": "2.1.0",
        },
    )
    assert auth_bad.validation_status == "incompatible"
    assert auth_bad.compatible is False
    assert len(auth_bad.confirmed_incompatibilities) == 1


def test_llm_provider_mocked_and_fallback(client: TestClient) -> None:
    # Missing API key -> None
    with (
        patch("app.services.llm_provider.settings.LLM_API_KEY", None),
        patch("app.services.llm_provider.settings.GROQ_API_KEY", None),
    ):
        assert get_llm_provider() is None

    provider = OpenAICompatibleProvider(
        api_key="test-key", base_url="https://api.example.com/v1", model="test-model"
    )

    # Valid structured JSON
    mock_resp = MagicMock()
    mock_resp.json.return_value = {
        "choices": [{"message": {"content": '{"circuit_type": "Differential CTLE", "confidence": 0.92}'}}]
    }
    mock_resp.raise_for_status.return_value = None
    with patch("httpx.Client.post", return_value=mock_resp):
        parsed = provider.extract_json("sys", "user")
        assert parsed is not None
        assert parsed["circuit_type"] == "Differential CTLE"
        assert parsed["confidence"] == 0.92

    # Invalid JSON -> None
    bad_json_resp = MagicMock()
    bad_json_resp.json.return_value = {"choices": [{"message": {"content": "not-json"}}]}
    bad_json_resp.raise_for_status.return_value = None
    with patch("httpx.Client.post", return_value=bad_json_resp):
        assert provider.extract_json("sys", "user") is None

    # Timeout -> None
    with patch("httpx.Client.post", side_effect=httpx.TimeoutException("timeout")):
        assert provider.extract_json("sys", "user") is None


def test_websocket_agent_run_progress(client: TestClient, db_session: Session) -> None:
    _, design_id = _create_design(client, "WS Test")
    resp = client.post(
        f"/api/designs/{design_id}/requirements/analyze",
        json={"prompt": "Design a bandgap reference in sky130.", "use_llm": False},
    )
    run_id = resp.json()["latest_run_id"]

    # Valid run_id (Note: TestClient WebSocket uses app's SessionLocal, so we patch SessionLocal to use test db_session)
    with patch("app.main.SessionLocal", return_value=db_session):
        with patch.object(db_session, "close", return_value=None):
            with client.websocket_connect(f"/ws/agent-runs/{run_id}") as ws:
                msg = ws.receive_json()
                assert msg["run_id"] == run_id
                assert msg["status"] == "completed"
                assert msg["agent_type"] == "requirements"

            with client.websocket_connect("/ws/agent-runs/nonexistent-run") as ws:
                msg = ws.receive_json()
                assert msg["status"] == "not_found"
