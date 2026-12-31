import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app
from app.models.conversation import Run
from app.services import compatibility, specification, workflow_manager
from app.services.circuit_graph import build, render

RING = """Build a five-stage CMOS ring oscillator using ten MOSFETs.
Use a 1.8 V supply, PMOS W=4 µm, NMOS W=2 µm, transistor
length=0.5 µm, load capacitance=100 fF per stage, temperature
27°C and target frequency 400–500 MHz. Retrieve IC04 from
the knowledge base and use SKY130A."""
RC = "Design an RC low-pass filter with 1 kΩ resistance and 100 nF capacitance."
DIFF = """Create a CMOS Differential Amplifier in gpdk045 with a PMOS
input pair, NMOS current-mirror load, PMOS tail current source,
single-ended output, supply voltage 1.1 V and input common-mode
voltage 0.55 V."""


@pytest.fixture
def api(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)

    def override():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = override
    with TestClient(app) as client:
        client.engine = engine
        client.path = create(client)
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def create(api):
    pid = api.post("/api/projects", json={"name": "Chat"}).json()["id"]
    cid = api.post(
        f"/api/projects/{pid}/designs",
        json={"design_name": "Chat", "circuit_type": "analog"},
    ).json()["id"]
    return f"/api/conversations/{cid}/messages"


def wait(api):
    for _ in range(1600):
        result = api.get(api.path).json()
        if result["run"] and result["run"]["status"] not in workflow_manager.LIVE:
            return result
        time.sleep(0.05)
    pytest.fail("workflow stalled")


def post(api, prompt, key=None):
    r = api.post(
        api.path, json={"text": prompt, "request_id": key or str(uuid.uuid4())}
    )
    assert r.status_code == 200, r.text
    return r.json()


def send(api, prompt):
    post(api, prompt)
    return wait(api)


def test_ring_installed(api, tmp_path, monkeypatch):
    if not all(
        compatibility.status()[k] for k in ("pdk_available", "ngspice_available")
    ):
        pytest.skip("SKY130A + ngspice required")
    r = send(api, RING)["run"]
    assert r["status"] == "COMPLETED", r["stages"][2]
    assert "sky130_fd_pr__pfet_01v8 W=4 L=0.5" in r["stages"][3]["output"]["netlist"]
    assert len(r["stages"][3]["output"]["devices"]) == 16
    assert any(
        c["name"] == "ngspice" and c["status"] == "PASS"
        for c in r["stages"][2]["validation"]
    )
    lib = compatibility.paths()[1].as_posix()
    approved = r["stages"][3]["output"]["netlist"]
    assert f'.lib "{lib}" tt' in approved
    monkeypatch.setattr(settings, "SIMULATION_OUTPUT_DIR", str(tmp_path / "runs"))
    assert api.post(f"/api/workflows/{r['id']}/approve").status_code == 200
    queued = api.post(f"/api/revisions/{r['id']}/simulations", json={"analyses": ["tran"]})
    assert queued.status_code == 202
    url = "/api/simulations/" + queued.json()["id"]
    deadline = time.monotonic() + settings.NGSPICE_TIMEOUT_SECONDS + 15
    while time.monotonic() < deadline:
        state = api.get(url).json()
        if state["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
            break
        time.sleep(0.25)
    assert state["status"] == "COMPLETED", state.get("error")
    result = api.get(url + "/results").json()
    assert result["model"]["library"] == lib and result["model"]["corner"] == "tt"
    assert result["metrics"]["frequency_Hz"] > 0
    assert any(w["name"] == "v(n1)" and len(w["points"]) > 1
               for group in result["waveforms"] for w in group["waveforms"])


def test_followups_missing_and_approval(api, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "SKY130A_PATH", str(tmp_path))
    first = send(api, "Design a five-stage CMOS ring oscillator using IC04.")
    second = send(api, "Use SKY130A.")
    r = second["run"]
    assert r["spec"]["stages"] == 5 and r["spec"]["supply_V"] == 1.8
    assert r["stages"][1]["input"]["reuse_revision"] == 1
    assert r["stages"][1]["output"][0]["asset"]["design_id"] == "IC04"
    assert r["stages"][2]["operation"] == compatibility.MISSING
    assert r["status"] == "WAITING_FOR_INPUT"
    assert api.post(f"/api/workflows/{r['id']}/approve").status_code == 409
    api.post(f"/api/workflows/{r['id']}/generic")
    third = wait(api)
    assert third["run"]["status"] == "COMPLETED"
    for v in (1.6, 1.7, 1.8, 1.9):
        final = send(api, f"Change supply to {v} V")
    assert final["messages"][: len(third["messages"])] == third["messages"]
    assert final["messages"][: len(first["messages"])] == first["messages"]
    assert len([m for m in final["messages"] if m["role"] == "user"]) == 7
    assert final["run"]["stages"][3]["output"]["supply_V"] == 1.9
    assert api.post(f"/api/workflows/{third['run']['id']}/approve").status_code == 409
    assert api.post(f"/api/workflows/{final['run']['id']}/approve").json()["run"][
        "approved_at"
    ]
    assert api.get(create(api)).json()["messages"] == []


def test_differential(api):
    r = send(api, DIFF)["run"]
    s = r["spec"]
    assert s["circuit_type"] == "Differential Amplifier"
    assert (s["supply_V"], s["common_mode_V"], s["pdk"]) == (1.1, 0.55, "gpdk045")
    assert "unsupported" in r["stages"][2]["operation"]
    assert build(s, [])["devices"][3]["model"] == "P"


def test_rc_duplicate_and_replay(api):
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(lambda _: post(api, RC, "same"), range(4)))
    assert len({r["run"]["id"] for r in rows}) == 1
    r = wait(api)["run"]
    assert [s["status"] for s in r["stages"]] == [
        "COMPLETED",
        "COMPLETED",
        "SKIPPED",
        "COMPLETED",
    ]
    assert r["spec"]["capacitance_F"] == 1e-7 and r["spec"]["resistance_ohm"] == 1000
    path = f"/api/workflows/{r['id']}/events"
    lines = [
        json.loads(l[6:])
        for l in api.get(path).text.splitlines()
        if l.startswith("data: ")
    ]
    assert lines[-1]["type"] == "workflow_completed"
    assert len([l for l in lines if l["type"] == "stage_started"]) == 4
    assert (
        api.get(path, headers={"Last-Event-ID": str(lines[-1]["event_id"])}).text == ""
    )
    assert len(wait(api)["messages"]) == 5


def test_repeatable_and_fixed(api):
    s = specification.extract(RING)
    assert s["load_F"] == 1e-13 and "corners" not in s
    assert [
        s[k]
        for k in (
            "p_width_m",
            "n_width_m",
            "length_m",
            "temperature_C",
            "frequency_Hz",
            "frequency_Hz_max",
        )
    ] == [4e-6, 2e-6, 5e-7, 27, 4e8, 5e8]
    assert (
        specification.extract("**10 MHz**, 2 pF, 1 mW, 50 μA, length 400 nm")["bias_A"]
        == 5e-5
    )
    first = None
    for _ in range(2):
        api.path = create(api)
        run = send(api, RING + " Use generic simulation. Keep fixed topology.")["run"]
        graph = run["stages"][3]["output"]
        assert graph["devices"][1]["width_m"] == 4e-6
        if _:
            assert first == graph
        first = graph
    assert send(api, "Use six stages.")["run"]["status"] == "WAITING_FOR_INPUT"


def test_recover_cancel_and_question(api, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(workflow_manager.POOL, "submit", lambda *args: None)
        r = post(api, RC)["run"]
        newer = post(api, "Change resistance to 2 kΩ")["run"]
        assert api.get("/api/workflows/" + r["id"]).json()["status"] == "CANCELLED"
        assert newer["revision"] == 2
    workflow_manager.recover(api.engine)
    assert wait(api)["run"]["spec"]["resistance_ohm"] == 2000
    assert post(api, "What is a PDK?")["run"]["revision"] == 2
    with Session(api.engine) as db:
        assert db.query(Run).count() == 2


@pytest.mark.parametrize(
    "prompt",
    [
        "Op-amp",
        "Differential CTLE",
        "Current Mirror",
        "Cascode current mirror",
        "Comparator",
        "Differential amplifier",
        "five stage ring oscillator",
    ],
)
def test_graph_templates(api, prompt):
    r = send(api, prompt + " 1.8V use generic simulation")["run"]
    assert r["status"] == "COMPLETED"
    g = r["stages"][-1]["output"]
    assert render(g) == g["netlist"]
    for d in g["devices"]:
        assert " ".join([d["id"], *d["pins"].values()]) in g["netlist"]


def test_fixed_dimensions_and_ambiguity(api):
    s = specification.extract(
        "Op-amp in 180 nm CMOS with 1.8 V supply, load 2 pF, Miller capacitor Cc of 3 pF. Fixed M1 = 11 µm, M2 = 12 µm, length 400 nm."
    )
    assert s["M1_width_m"] == 11e-6 and s["M2_width_m"] == 12e-6
    assert s["node_m"] == 180e-9 and s["length_m"] == 400e-9
    assert s["load_F"] == 2e-12 and s["compensation_F"] == 3e-12
    assert not specification.extract("Do not use generic simulation")["generic"]
    r = send(api, "five stage ring oscillator with VDD 1.8 V and VDD 2 V")
    assert r["run"]["status"] == "WAITING_FOR_INPUT"
    assert send(api, "VDD 1.7 V")["run"]["stages"][0]["status"] == "COMPLETED"


def test_real_decks(api, tmp_path):
    import subprocess

    _, lib, exe = compatibility.paths()
    if not exe.is_file():
        pytest.skip("ngspice required")
    prompts = (
        [RC]
        + [
            k + " 1.8 V use generic simulation"
            for k in specification.TYPES
            if k not in ("RC Low-pass Filter", "Ring Oscillator")
        ]
        + ["Ring oscillator IC04 use generic simulation"]
    )
    if lib.is_file():
        prompts.append(RING)
    for prompt in prompts:
        api.path = create(api)
        r = send(api, prompt)["run"]
        assert r["status"] == "COMPLETED", prompt
        deck = r["stages"][-1]["output"]["netlist"]
        (tmp_path / "design.cir").write_text(deck, encoding="utf8")
        p = subprocess.run(
            [str(exe), "-n", "-b", "design.cir"],
            check=False,
            cwd=tmp_path,
            capture_output=True,
            timeout=90,
        )
        assert (
            p.returncode == 0
            and b"No. of Data Rows" in p.stdout
            and b"Error:" not in p.stderr
        ), (prompt, p.stderr[:400])


def test_restart_after_process_exit(tmp_path):
    """Exit a disposable API process at the PDK boundary, then start a fresh one."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    env = dict(
        os.environ,
        DATABASE_URL=f"sqlite:///{(tmp_path / 'restart.db').as_posix()}",
        GROQ_API_KEY="",
        LLM_API_KEY="",
    )
    cwd = Path(__file__).resolve().parents[1]

    def child(script):
        return subprocess.run(
            [sys.executable, "-c", script],
            check=False,
            cwd=cwd,
            env=env,
            timeout=30,
            capture_output=True,
        )

    crashed = child("""
import os,time
from app.main import app
from app.core.database import Base,engine
from app.services import compatibility
from fastapi.testclient import TestClient
Base.metadata.create_all(engine)
compatibility.validate=lambda *args:os._exit(73)
with TestClient(app) as client:
    p=client.post('/api/projects',json={'name':'restart'}).json()['id']
    c=client.post(f'/api/projects/{p}/designs',json={'design_name':'RC','circuit_type':'analog'}).json()['id']
    client.post(f'/api/conversations/{c}/messages',json={'text':'RC low pass filter 1 kohm 100 nF','request_id':'original'})
    time.sleep(6)
""")
    assert crashed.returncode == 73, crashed.stderr
    restarted = child("""
import time
from app.main import app
from fastapi.testclient import TestClient
with TestClient(app) as client:
    cid=client.get('/api/conversations').json()[0]['id']
    for _ in range(100):
        data=client.get(f'/api/conversations/{cid}/messages').json()
        if data['run']['status']=='COMPLETED':break
        time.sleep(.05)
    assert data['run']['status']=='COMPLETED'
    assert data['run']['revision']==1
    assert [m['stage'] for m in data['messages']]==[None,1,2,3,4]
""")
    assert restarted.returncode == 0, restarted.stderr


def test_reject_fixed_geometry_and_level1(api, monkeypatch, tmp_path):
    if compatibility.status()["pdk_available"]:
        run = send(api, RING + " Fixed M2 = 1 nm.")["run"]
        assert run["status"] == "FAILED"
        assert any(
            c["name"] == "N geometry" and "M2" in c["actual"]
            for c in run["stages"][2]["validation"]
        )
        assert run["spec"]["M2_width_m"] == 1e-9
    root = tmp_path / "fake"
    lib = root / "libs.tech/ngspice/sky130.lib.spice"
    lib.parent.mkdir(parents=True)
    lib.write_text(".lib tt\n.model N NMOS (level=1)\n.endl tt\n")
    monkeypatch.setattr(settings, "SKY130A_PATH", str(root))
    monkeypatch.setattr(settings, "PDK_MODEL_PATH", "")
    api.path = create(api)
    result = send(api, RING)["run"]
    assert result["status"] == "FAILED"
    assert any(c["status"] == "NOT_VERIFIED" for c in result["stages"][2]["validation"])


def test_original_generic_ring(api):
    from pathlib import Path

    prompt = Path(__file__).with_name("ic04_prompt.txt").read_text(encoding="utf8")
    run = send(api, prompt)["run"]
    assert run["status"] == "COMPLETED", run["stages"]
    spec = run["spec"]
    assert (spec["supply_V"], spec["ground_V"]) == (1.8, 0)
    assert spec["initial_voltages"] == [0, 1.8, 0, 1.8, 0]
    expected = {
        "circuit_type": "Ring Oscillator",
        "stages": 5,
        "transistors": 10,
        "temperature_C": 27,
        "length_m": 0.5e-6,
        "load_F": 100e-15,
        "p_width_m": 4e-6,
        "n_width_m": 2e-6,
        "timestep_s": 5e-12,
        "duration_s": 10e-9,
        "measurement_start_s": 2e-9,
        "frequency_Hz": 400e6,
        "frequency_Hz_max": 500e6,
        "crossing_V": 0.9,
    }
    assert {key: spec[key] for key in expected} == expected
    assert [stage["status"] for stage in run["stages"]] == [
        "COMPLETED",
        "COMPLETED",
        "SKIPPED",
        "COMPLETED",
    ]
    assert run["stages"][2]["status"] == "SKIPPED"
    assert all(line in run["stages"][3]["output"]["netlist"] for line in spec["models"])


def test_retry_reextracts_old_stage_one(api):
    prompt = "Five-stage ring oscillator. VDD = 1.8 V. Ground = 0. Use generic models."
    run = send(api, prompt)["run"]
    with Session(api.engine) as db:
        stale = db.get(Run, run["id"])
        import copy

        data = copy.deepcopy(stale.data)
        data["spec"]["ground_V"] = 1.7
        data["spec"]["conflicts"] = {"ground_V": "Old extractor error"}
        data["stages"][0]["status"] = stale.status = "WAITING_FOR_INPUT"
        stale.data = data
        db.commit()
    recovered = send(api, "Retry validation")["run"]
    assert recovered["revision"] == run["revision"] + 1
    assert recovered["status"] == "COMPLETED"
    assert recovered["spec"]["ground_V"] == 0


def test_explicit_rail_conflicts():
    assert "conflicts" not in specification.extract(
        "VDD = 1.8 V and supply voltage = 1800 mV"
    )
    conflict = specification.extract("VDD = 1.8 V and VDD = 3.3 V")
    assert "VDD = 1.8 V" in conflict["conflicts"]["supply_V"]
    assert "VDD = 3.3 V" in conflict["conflicts"]["supply_V"]
    assert "conflicts" not in specification.extract("Change supply to 2 V", conflict)
