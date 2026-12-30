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


def test_sky130_candidates_are_separate_from_level_one_results() -> None:
    with TestClient(app) as client:
        data = client.get("/api/knowledge-base/sky130").json()
        profile = data["profile"]
        assert profile["simulation_status"] == "pending"
        ranges = profile["model_ranges_v"]
        assert ranges["sky130_fd_pr__nfet_01v8"]["VBS"] == [-1.95, 0.3]
        assert ranges["sky130_fd_pr__pfet_01v8"]["VGS"] == [-1.95, 0.0]
        assert ranges["sky130_fd_pr__pfet_01v8"]["VBS"] == [-0.1, 1.95]
        for i, count in enumerate([8, 5, 11, 10, 4], 1):
            code = f"IC{i:02}"
            asset = client.get(f"/api/knowledge-base/assets/{code}").json()
            rule = data["circuits"][code]
            assert asset["sky130_candidate"] == rule
            assert asset["sky130_profile"] == profile
            assert asset["pdk_name"] == "generic_level1"
            assert rule["source_page"] == i + 1
            assert len(rule["device_mapping_dgsb"]) == count
            assert all(line.split()[5] in ranges for line in rule["device_mapping_dgsb"])
            assert [t["case_id"] for t in rule["criteria"]] == [
                f"{code}-{j:02}" for j in range(1, 5)
            ]
            assert all("result" not in t for t in rule["criteria"])
