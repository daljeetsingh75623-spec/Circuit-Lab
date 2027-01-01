import pytest

from app.services import specification
from app.services.requirements_conversation import LDO_REQUIRED, required_fields_for
from app.services.workflow_manager import spec_from_conversation


def test_spec_from_conversation_unit_scaling():
    spec = spec_from_conversation({
        "circuit_type": "LDO",
        "supply_voltage": "1.8 V",
        "output_voltage": "1.2 V",
        "load_current": "50 mA",
        "dropout_voltage": "200 mV",
        "load_capacitance": "1 uF",
        "bandwidth_hz": "10 MHz",
        "pdk_name": "SKY130A",
    })
    assert spec["supply_V"] == pytest.approx(1.8)
    assert spec["output_V"] == pytest.approx(1.2)
    assert spec["load_A"] == pytest.approx(0.05)
    assert spec["dropout_V"] == pytest.approx(0.2)
    assert spec["load_F"] == pytest.approx(1e-6)
    assert spec["bandwidth_Hz"] == pytest.approx(1e7)

    spec_ua_pf = spec_from_conversation({
        "circuit_type": "Op-Amp",
        "load_current": "25 uA",
        "load_capacitance": "10 pF",
    })
    assert spec_ua_pf["load_A"] == pytest.approx(2.5e-5)
    assert spec_ua_pf["load_F"] == pytest.approx(1e-11)


def test_no_false_supply_or_load_current_matches():
    s = specification.extract("op-amp with input common-mode 0.9 V and load capacitance 10 pF")
    assert "supply_V" not in s
    assert "load_A" not in s


def test_ldo_required_fields():
    assert required_fields_for("LDO") == LDO_REQUIRED


def test_real_endpoint_returns_pending_requirements_without_run():
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as api:
        cid = api.post("/api/conversations", json={"name": "LDO Endpoint"}).json()["id"]
        msg = "Design an LDO: input 1.8 V, output 1.2 V, maximum load current 50 mA, dropout below 200 mV, output capacitor 1 uF."
        res = api.post(f"/api/conversations/{cid}/messages", json={"text": msg, "request_id": "req-ldo-1"})
        assert res.status_code == 200
        body = res.json()
        assert body["run"] is None
        reqs = body["saved_review"]["requirements"]
        assert reqs["confirmation_status"] == "pending confirmation"
        assert reqs["spec"]["supply_V"] == 1.8
        assert reqs["spec"]["output_V"] == 1.2
        assert reqs["spec"]["load_A"] == 0.05
        assert reqs["spec"]["dropout_V"] == 0.2
        assert reqs["spec"]["load_F"] == 1e-6

        refreshed = api.get(f"/api/conversations/{cid}/messages").json()
        assert refreshed["saved_review"]["requirements"]["confirmation_status"] == "pending confirmation"
        assert refreshed["saved_review"]["requirements"]["spec"]["output_V"] == 1.2
