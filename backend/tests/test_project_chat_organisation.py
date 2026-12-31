"""Tests for project/chat organisation, creation, messaging, and deletion."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base, get_db

    db_file = tmp_path / "test.db"
    test_engine = create_engine(
        f"sqlite:///{db_file}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.clear()


def test_chat_inside_project_stays_inside_it(client):
    proj_res = client.post("/api/projects", json={"name": "Demo"})
    assert proj_res.status_code == 201
    proj_id = proj_res.json()["id"]

    conv_res = client.post(
        "/api/conversations",
        json={"name": "Design the differentiale ctle", "project_id": proj_id},
    )
    assert conv_res.status_code == 201
    conv = conv_res.json()
    assert conv["projectId"] == proj_id

    # Send a message so it appears in GET /conversations
    msg_res = client.post(
        f"/api/conversations/{conv['id']}/messages",
        json={"text": "Design a differential CTLE", "request_id": "req-1"},
    )
    assert msg_res.status_code == 200

    # Simulate reload: fetch projects and conversations
    projects = client.get("/api/projects").json()
    assert [p["id"] for p in projects if p["id"] == proj_id] == [proj_id]
    assert not any(p["name"] == "Design the differentiale ctle" for p in projects)

    convs = client.get("/api/conversations").json()
    matched = [c for c in convs if c["id"] == conv["id"]]
    assert len(matched) == 1
    assert matched[0]["projectId"] == proj_id


def test_chat_without_project_stays_under_chats(client):
    before_projects = client.get("/api/projects").json()

    conv_res = client.post(
        "/api/conversations",
        json={"name": "Standalone chat", "project_id": None},
    )
    assert conv_res.status_code == 201
    conv = conv_res.json()
    assert conv["projectId"] is None

    msg_res = client.post(
        f"/api/conversations/{conv['id']}/messages",
        json={"text": "Hello standalone", "request_id": "req-2"},
    )
    assert msg_res.status_code == 200

    # Simulate reload
    after_projects = client.get("/api/projects").json()
    assert len(after_projects) == len(before_projects)

    convs = client.get("/api/conversations").json()
    matched = [c for c in convs if c["id"] == conv["id"]]
    assert len(matched) == 1
    assert matched[0]["projectId"] is None


def test_deleted_project_and_its_chats_stay_deleted(client):
    proj_res = client.post("/api/projects", json={"name": "Temp Project"})
    assert proj_res.status_code == 201
    proj_id = proj_res.json()["id"]

    conv_res = client.post(
        "/api/conversations",
        json={"name": "Temp Chat", "project_id": proj_id},
    )
    assert conv_res.status_code == 201
    conv_id = conv_res.json()["id"]

    client.post(
        f"/api/conversations/{conv_id}/messages",
        json={"text": "Temp message", "request_id": "req-3"},
    )

    del_res = client.delete(f"/api/projects/{proj_id}")
    assert del_res.status_code == 204

    # Simulate reload
    projects = client.get("/api/projects").json()
    assert not any(p["id"] == proj_id for p in projects)

    convs = client.get("/api/conversations").json()
    assert not any(c["id"] == conv_id for c in convs)


def test_sending_more_messages_creates_no_duplicate_project_or_chat(client):
    proj_res = client.post("/api/projects", json={"name": "Stable Project"})
    proj_id = proj_res.json()["id"]

    conv_res = client.post(
        "/api/conversations",
        json={"name": "Stable Chat", "project_id": proj_id},
    )
    conv_id = conv_res.json()["id"]

    projects_before = len(client.get("/api/projects").json())

    for i in range(1, 4):
        res = client.post(
            f"/api/conversations/{conv_id}/messages",
            json={"text": f"Follow-up message {i}", "request_id": f"req-dup-{i}"},
        )
        assert res.status_code == 200

    projects_after = len(client.get("/api/projects").json())
    assert projects_after == projects_before

    convs = [c for c in client.get("/api/conversations").json() if c["id"] == conv_id]
    assert len(convs) == 1
