import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services import compatibility, specification


def test_configured_library_and_pdk_identity(tmp_path, monkeypatch):
    root = tmp_path / "sky130A"
    (root / "libs.ref/sky130_fd_pr/spice").mkdir(parents=True)
    library = root / "custom.lib.spice"
    library.touch()
    monkeypatch.setattr(settings, "PDK_ROOT", str(tmp_path))
    monkeypatch.setattr(settings, "PDK_NAME", "sky130A")
    monkeypatch.setattr(settings, "SKY130A_PATH", "")
    monkeypatch.setattr(settings, "PDK_MODEL_PATH", library.name)
    client = TestClient(app)
    pdk = client.get("/api/health").json()["pdk"]
    assert pdk == dict(
        name="sky130A",
        available=True,
        technology="SkyWater 130 nm CMOS",
        model_path=library.as_posix(),
        model_file_available=True,
    )
    from app.services.revision_testbench import Conditions, model_config
    with pytest.raises(ValueError, match="finalized design specification"):
        model_config({"technology": "SKY130A"}, {"pdk": "gpdk045"}, Conditions())
    library.unlink()
    missing = client.get("/api/health").json()["pdk"]
    assert not missing["available"] and not missing["model_file_available"]
    monkeypatch.setattr(settings, "PDK_NAME", "sky130B")
    assert not client.get("/api/health").json()["pdk"]["available"]
    assert (
        compatibility.validate({"pdk": "SKY130A"}, {})["status"] == "WAITING_FOR_INPUT"
    )
    assert specification.extract("Use PDK sky130B")["pdk"] == "sky130b"
    assert client.post("/api/pdk/smoke-test").json()["status"] == "FAIL"


def test_installed_pdk_smoke():
    if not all(
        compatibility.status()[key] for key in ("pdk_available", "ngspice_available")
    ):
        pytest.skip("Requires installed SKY130A and ngspice")
    result = TestClient(app).post("/api/pdk/smoke-test").json()
    assert result["status"] == "PASS", result
    assert result["point_count"] == len(result["drain_A"]) == 19
    assert result["gate_V"] == pytest.approx([i / 10 for i in range(19)])
    assert result["drain_A"][-1] > result["drain_A"][0]
