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
    db_file = tmp_path / "test_chat_kb.db"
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


def test_greeting_and_general_conversation(client: TestClient) -> None:
    r1 = client.post("/api/chat", json={"message": "Hi", "use_llm": False})
    assert r1.status_code == 200
    assert r1.json()["intent"] == "greeting"
    assert "Circuit Lab" in r1.json()["reply"]

    r2 = client.post("/api/chat", json={"message": "What can you do?", "use_llm": False})
    assert r2.status_code == 200
    assert r2.json()["intent"] == "general_question"


def test_new_design_kb_discovery_and_parameter_update(client: TestClient) -> None:
    # Seed an existing CTLE design in the DB
    proj = client.post("/api/projects", json={"name": "Existing IP"}).json()
    d = client.post(
        f"/api/projects/{proj['id']}/designs",
        json={"design_name": "Differential CTLE", "circuit_type": "Differential CTLE"},
    ).json()
    client.post(
        f"/api/designs/{d['id']}/requirements/analyze",
        json={"prompt": "Design a differential CTLE in gpdk045 with 1.1 V supply.", "use_llm": False},
    )

    # New design request -> should find existing CTLE IP and recommend MODIFY
    r_new = client.post(
        "/api/chat",
        json={"message": "I want to design a differential CTLE in gpdk045 with 1.1 V supply.", "use_llm": False},
    )
    assert r_new.status_code == 200
    body = r_new.json()
    assert body["intent"] == "new_design"
    assert body["ip_decision"]["decision"] == "MODIFY"
    assert len(body["ip_decision"]["matches"]) >= 2

    # Parameter update
    r_upd = client.post(
        "/api/chat",
        json={
            "message": "Change the supply voltage to 1.8V",
            "design_id": d["id"],
            "use_llm": False,
        },
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["intent"] == "parameter_update"
    assert r_upd.json()["updated_fields"]["supply_voltage"] == "1.8 V"

    # IP reuse query
    r_ip = client.post(
        "/api/chat",
        json={"message": "Can we reuse an existing CTLE?", "use_llm": False},
    )
    assert r_ip.status_code == 200
    assert r_ip.json()["intent"] == "ip_reuse_query"
    assert len(r_ip.json()["ip_decision"]["matches"]) >= 1

def test_follow_up_completes_brief(client: TestClient) -> None:
    project = client.post("/api/projects", json={"name": "Chat"}).json()
    design = client.post(
        f"/api/projects/{project['id']}/designs",
        json={"design_name": "Amplifier", "circuit_type": "analog"},
    ).json()

    def send(message: str) -> dict:
        response = client.post(
            "/api/chat",
            json={"design_id": design["id"], "message": message, "use_llm": False},
        )
        assert response.status_code == 200
        return response.json()["extracted_requirements"]

    assert send("Design an op-amp with 1.8 V supply")["missing_parameters"]
    complete = send("Load 2 pF, power 1 mW, TT and SS corners")
    assert complete["circuit_type"] == "Op-Amp"
    assert complete["missing_parameters"] == []
    updated = send("Change supply voltage to 1.2 V")
    assert updated["supply_voltage"] == "1.2 V"
    assert updated["missing_parameters"] == []

def test_chat_studio_requires_all_checks_and_rechecks_edits(client: TestClient) -> None:
    project = client.post("/api/projects", json={"name": "Review"}).json()
    design = client.post(
        f"/api/projects/{project['id']}/designs",
        json={"design_name": "Amp", "circuit_type": "analog"},
    ).json()
    url = f"/api/designs/{design['id']}"

    def send(text: str):
        return client.post("/api/chat", json={
            "message": text, "design_id": design["id"], "use_llm": False,
        }).json()

    def review():
        return client.get(url + "/chat-review").json()

    result = send("Op-amp in sky130 with VDD 1.8 V, load 2 pF, power 1 mW, PVT corners")
    assert "IC01" in [m["design_id"] for m in result["ip_decision"]["matches"]]
    assert review()["complete"]
    assert not review()["compatible"]
    assert not review()["ready"]
    limits = {"name": "sky130", "nominal_vdd_v": 1.8, "io_vdd_v": 3.3}
    assert client.post(url + "/chat-pdk", json={**limits, "nominal_vdd_v": 1.2}).status_code == 422
    assert client.post(url + "/chat-pdk", json=limits).status_code == 200
    assert review()["compatible"]
    assert client.post(url + "/requirements/approve").status_code == 200
    assert not review()["ready"]
    assert client.post(url + "/architecture/generate", json={"use_llm": False}).status_code == 200
    assert not review()["ready"]
    assert client.post(url + "/architecture/approve").status_code == 200
    assert review()["ready"]
    send("Change supply voltage to 1.2 V")
    assert not review()["ready"]
    assert review()["arch"] is None


def test_explicit_reference_ranks_first(client: TestClient) -> None:
    response = client.post(
        "/api/chat",
        json={"message": "Compare op-amp and current mirror, test IC05-01", "use_llm": False},
    )
    matches = response.json()["ip_decision"]["matches"]
    assert matches[0]["design_id"] == "IC05"
    assert any(match["design_id"] == "IC01" for match in matches)


def test_mirror_load_does_not_match_standalone_mirror(client: TestClient) -> None:
    response = client.post("/api/chat", json={
        "message": "Two-stage CMOS op\u2011amp with PMOS mirror load, IC01-01",
        "use_llm": False,
    })
    matches = response.json()["ip_decision"]["matches"]
    assert [m["design_id"] for m in matches] == ["IC01"]


def test_search_sky130_candidates(client: TestClient) -> None:
    search = "/api/knowledge-base/search"
    matches = client.get(search, params={"q": "SKY130A"}).json()["matches"]
    assert len(matches) == 5
    assert all(m["verification_evidence"] == "simulation_pending" for m in matches)
    match = client.get(search, params={"q": "sky130 IC02"}).json()["matches"][0]
    assert match["design_id"] == "IC02"
    assert match["pdk_name"] == "SKY130A"
    assert "complex ratio" in match["required_modifications"][0]
    assert "SKY130-Five-Circuits.pdf p. 3" in match["design_name"]
