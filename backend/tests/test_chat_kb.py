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
