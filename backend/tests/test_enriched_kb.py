from fastapi.testclient import TestClient

from app.main import app
from app.services.knowledge_base import get_ip_asset


def test_all_five_enriched_ip_assets_validate() -> None:
    for asset_id in ("IC01", "IC02", "IC03", "IC04", "IC05"):
        asset = get_ip_asset(asset_id)
        assert asset is not None
        assert asset.design_id == asset_id
        assert asset.independently_reproduced is False
        assert asset.spice_netlist.raw_text is not None
        assert len(asset.measurements_and_criteria) == 4


def test_ic01_specific_constraints_and_netlist() -> None:
    ic01 = get_ip_asset("IC01")
    assert ic01 is not None
    assert "Match M1/M2 and M3/M4" in ic01.design_rules
    assert "M7 has twice the width of M5" in ic01.design_rules

    # Separate Cc = 2p and Cl = 2p
    caps = {c.ref_des: c for c in ic01.components if c.component_type == "capacitor"}
    assert set(caps.keys()) == {"Cc", "Cl"}
    assert caps["Cc"].parameters["C"] == "2p"
    assert caps["Cl"].parameters["C"] == "2p"

    assert ic01.spice_netlist.filename == "IC01.cir"
    assert "level=1" in ic01.spice_netlist.raw_text
    assert any("phase margin" in lim.lower() for lim in ic01.limitations)


def test_kb_asset_endpoint_and_404() -> None:
    with TestClient(app) as client:
        r = client.get("/api/knowledge-base/assets/IC01")
        assert r.status_code == 200
        assert r.json()["design_id"] == "IC01"

        r_404 = client.get("/api/knowledge-base/assets/IC99")
        assert r_404.status_code == 404
