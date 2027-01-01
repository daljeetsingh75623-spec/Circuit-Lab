"""Tests for conversational Requirements agent."""

from app.services.requirements_conversation import (
    check_pdk_supply_compatible,
    compute_missing_fields,
    run_requirements_turn,
)


class FakeLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def is_configured(self):
        return True

    def extract_json(self, system_prompt, user_prompt):
        self.calls += 1
        return self.responses.pop(0)


def test_ctle_required_fields_and_confirmation_gate():
    llm = FakeLLM([
        {"intent": "provide_info", "extracted": {"supply_voltage": "1.8 V", "low_freq_gain_db": 10}, "reply": "What peaking and peak frequency?"},
        {"intent": "provide_info", "extracted": {"min_peaking_db": 6, "peak_freq_range": "2-5 GHz"}, "reply": "Summary"},
        {"intent": "confirm_summary", "extracted": {}, "reply": "Confirmed!"},
    ])
    state = {}
    r1 = run_requirements_turn("Design a CTLE", [], state, provider=llm)
    assert r1["confirmed"] is False
    assert "min_peaking_db" in r1["missing_fields"]
    assert llm.calls == 1

    r2 = run_requirements_turn("6 dB peaking, 2-5 GHz", [], r1["state"], provider=llm)
    assert r2["confirmed"] is False
    assert r2["missing_fields"] == []
    assert "Requirements Summary:" in r2["reply"]
    assert "generic Level 1 models" in r2["reply"] or "generic_level1" in r2["reply"]

    r3 = run_requirements_turn("yes", [], r2["state"], provider=llm)
    assert r3["confirmed"] is True


def test_opamp_required_fields():
    missing = compute_missing_fields({"circuit_type": "two-stage op-amp", "supply_voltage": "1.8 V"})
    assert set(missing) == {"dc_gain_db", "bandwidth_hz", "load_capacitance", "phase_margin_deg"}


def test_suggestion_stays_pending_until_accepted():
    llm = FakeLLM([
        {"intent": "dont_know", "suggestions": {"min_peaking_db": 6}, "reply": "I suggest 6 dB peaking. Accept?"},
        {"intent": "provide_info", "accepted_suggestions": ["min_peaking_db"], "reply": "Accepted 6 dB."},
    ])
    state = {"requirements": {"circuit_type": "CTLE", "supply_voltage": "1.8 V", "low_freq_gain_db": 10, "peak_freq_range": "3 GHz"}}
    r1 = run_requirements_turn("I don't know", [], state, provider=llm)
    assert "min_peaking_db" in r1["missing_fields"]
    assert r1["state"]["pending_suggestions"]["min_peaking_db"] == 6

    r2 = run_requirements_turn("yes", [], r1["state"], provider=llm)
    assert "min_peaking_db" not in r2["missing_fields"]
    assert r2["state"]["sources"]["min_peaking_db"] == "accepted suggestion"


def test_pdk_supply_compatibility_check():
    err = check_pdk_supply_compatible("sky130", 3.3)
    assert err is not None and "sky130" in err


def test_ask_question_midway_and_change_single_value():
    llm = FakeLLM([
        {"intent": "ask_term", "extracted": {}, "reply": "Peaking boosts high frequencies to compensate channel loss. What minimum peaking (in dB) do you need?"},
        {"intent": "provide_info", "extracted": {"min_peaking_db": 8}, "reply": "Updated minimum peaking to 8 dB."},
    ])
    state = {
        "requirements": {
            "circuit_type": "CTLE",
            "supply_voltage": "1.8 V",
            "low_freq_gain_db": 0,
            "peak_freq_range": "2-5 GHz",
        },
        "sources": {"supply_voltage": "user", "low_freq_gain_db": "user", "peak_freq_range": "user"},
    }
    r1 = run_requirements_turn("What is peaking?", [], state, provider=llm)
    assert "channel loss" in r1["reply"]
    assert "min_peaking_db" in r1["missing_fields"]

    r2 = run_requirements_turn("8 dB", [], r1["state"], provider=llm)
    assert r2["state"]["requirements"]["min_peaking_db"] == 8
    assert r2["state"]["requirements"]["supply_voltage"] == "1.8 V"


def test_conflicting_pdk_and_supply_reports_conflict():
    llm = FakeLLM([
        {"intent": "provide_info", "extracted": {"pdk_name": "sky130", "supply_voltage": "3.3 V"}, "reply": "Got it."},
    ])
    state = {"requirements": {"circuit_type": "CTLE", "low_freq_gain_db": 0, "min_peaking_db": 6, "peak_freq_range": "2-5 GHz"}}
    r1 = run_requirements_turn("use sky130 at 3.3 V", [], state, provider=llm)
    assert "sky130" in r1["reply"] and "1.8 V" in r1["reply"]
    assert r1["confirmed"] is False


def test_confirm_creates_one_run_and_idempotent_request_id(tmp_path):
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.core.database import Base, get_db
    from app.main import app
    from app.models.conversation import Event, Run

    db_file = tmp_path / "confirm.db"
    test_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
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
        with TestClient(app) as client:
            cid = client.post("/api/conversations", json={"name": "CTLE confirm"}).json()["id"]
            # Pre-populate state ready for confirmation
            with TestingSessionLocal() as db:
                from app.models.design import Design
                d = db.get(Design, cid)
                d.requirements_json = {
                    "conversation_state": {
                        "requirements": {
                            "circuit_type": "Differential CTLE",
                            "supply_voltage": "1.8V",
                            "low_freq_gain_db": 0,
                            "min_peaking_db": 6,
                            "peak_freq_range": "2 to 5 GHz",
                            "pdk_name": "generic_level1",
                        },
                        "sources": {"supply_voltage": "user"},
                        "pending_suggestions": {},
                        "summary_shown": True,
                    }
                }
                db.commit()

            r1 = client.post(f"/api/conversations/{cid}/messages", json={"text": "yes", "request_id": "req-yes-1"})
            assert r1.status_code == 200
            # Resend same request_id
            r2 = client.post(f"/api/conversations/{cid}/messages", json={"text": "yes", "request_id": "req-yes-1"})
            assert r2.status_code == 200

            with TestingSessionLocal() as db:
                runs = db.query(Run).filter_by(conversation_id=cid).all()
                user_msgs = db.query(Event).filter_by(conversation_id=cid, request_id="req-yes-1").all()
                assert len(runs) == 1
                assert len(user_msgs) == 1
                assert runs[0].data["spec"]["circuit_type"] in ("ctle", "differential CTLE", "Differential CTLE")
                assert len(runs[0].data["spec"].get("specifications", [])) > 0
    finally:
        app.dependency_overrides.clear()
