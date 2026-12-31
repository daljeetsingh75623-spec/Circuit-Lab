import re
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.schemas.schematic import SchematicDocument
from app.schemas.simulation import SimulationMetric, SimulationRunResult, SimulationType
from app.core.config import settings
from app.services.spice_parser import read_raw
from app.services.testbench_builder import build_testbench_deck

_DEFAULT_NGSPICE_PATHS = (
    r"C:\Users\Daljeet Singh\Documents\projects\ngspice-47_64\Spice64\bin\ngspice_con.exe",
    r"C:\Users\Daljeet Singh\Documents\projects\ngspice-47_64\Spice64\bin\ngspice.exe",
)


def detect_simulator() -> str | None:
    """Return path to ngspice executable if installed, else None."""
    info = simulator_info()
    return info["path"] if info["available"] else None


def execute_simulation(
    design_id: str,
    schematic: SchematicDocument,
    analyses: list[SimulationType],
    vdd_v: float = 1.1,
    vcm_v: float = 0.55,
) -> SimulationRunResult:
    """Generate SPICE testbenches and execute ngspice if available and unblocked."""
    sim_bin = detect_simulator()
    testbenches = [
        build_testbench_deck(schematic, sim_type, vdd_v=vdd_v, vcm_v=vcm_v)
        for sim_type in analyses
    ]

    warnings: list[str] = []
    errors: list[str] = []

    if sim_bin is None:
        warnings.append(
            "ngspice executable not found in PATH; returning generated testbenches without simulated waveforms."
        )
        return SimulationRunResult(
            simulation_id=str(uuid.uuid4()),
            design_id=design_id,
            schematic_id=schematic.schematic_id,
            simulator_available=False,
            simulator_name="ngspice",
            status="simulator_unavailable",
            testbenches=testbenches,
            metrics=[],
            warnings=warnings,
            errors=errors,
            created_at=datetime.now(timezone.utc),
        )

    blocked = [tb for tb in testbenches if not tb.ready_to_run]
    if blocked:
        for tb in blocked:
            warnings.extend(tb.blocking_reasons)
        return SimulationRunResult(
            simulation_id=str(uuid.uuid4()),
            design_id=design_id,
            schematic_id=schematic.schematic_id,
            simulator_available=True,
            simulator_name="ngspice",
            status="blocked",
            testbenches=testbenches,
            metrics=[],
            warnings=list(dict.fromkeys(warnings)),
            errors=errors,
            created_at=datetime.now(timezone.utc),
        )

    metrics: list[SimulationMetric] = []
    for tb in testbenches:
        try:
            validate_legacy_deck(tb.spice_deck)
            with tempfile.TemporaryDirectory() as tmpdir:
                directory = Path(tmpdir)
                (directory / "circuit.cir").write_text(tb.spice_deck, encoding="utf8")
                raw = run_batch(
                    sim_bin, directory, settings.NGSPICE_TIMEOUT_SECONDS, lambda: None
                )
                expected = {
                    "dc": "DC transfer",
                    "ac": "AC Analysis",
                    "transient": "Transient",
                    "noise": "Noise Spectral Density",
                }[tb.sim_type]
                read_raw(raw, expected)
        except (OSError, ValueError, KeyError) as exc:
            errors.append(f"{tb.sim_type}: {exc}")

    return SimulationRunResult(
        simulation_id=str(uuid.uuid4()),
        design_id=design_id,
        schematic_id=schematic.schematic_id,
        simulator_available=True,
        simulator_name="ngspice",
        status="failed" if errors else "completed",
        testbenches=testbenches,
        metrics=metrics,
        warnings=warnings,
        errors=errors,
        created_at=datetime.now(timezone.utc),
    )


def validate_legacy_deck(deck):
    """The legacy schematic exporter supports simple elements and local subcircuits."""
    from app.services.revision_testbench import NUMBER

    word = r"[a-z0-9_]+"
    patterns = [
        rf"\.(?:subckt|ends) {word}(?: {word})*",
        r"\.(?:end|op)",
        rf"[rcl]{word} {word} {word} {NUMBER}",
        rf"[vi]{word} {word} {word} (?:dc )?{NUMBER}",
        rf"x{word}(?: {word})+",
        rf"\.dc {word} {NUMBER} {NUMBER} {NUMBER}",
        rf"\.ac dec \d+ {NUMBER} {NUMBER}",
        rf"\.tran {NUMBER} {NUMBER}",
        rf"\.noise v\({word},{word}\) {word} dec \d+ {NUMBER} {NUMBER}",
    ]
    for line in deck.splitlines():
        line = line.strip()
        if not line or line.startswith("*"):
            continue
        if line.lower().startswith("m"):
            raise ValueError(
                "Legacy schematic export has no executable MOS model declarations."
            )
        if not any(re.fullmatch(p, line, re.I) for p in patterns):
            raise ValueError(
                "Unsupported component or directive in legacy schematic deck."
            )


def simulator_info():
    from app.services.compatibility import paths

    exe = paths()[2]
    try:
        response = subprocess.run(
            [str(exe), "-v"],
            capture_output=True,
            text=True,
            timeout=5,
            errors="replace",
            check=True,
        )
        version = next(
            line.strip("* ")
            for line in response.stdout.splitlines()
            if "ngspice-" in line.lower()
        )
        return {"available": True, "path": str(exe), "version": version}
    except (OSError, subprocess.SubprocessError, StopIteration):
        return {"available": False, "version": None, "path": str(exe)}


def run_batch(exe, directory, timeout, check_active):
    import time

    raw = directory / "simulation.raw"
    with (
        (directory / "stdout.txt").open("wb") as stdout,
        (directory / "stderr.txt").open("wb") as stderr,
    ):
        with subprocess.Popen(
            [exe, "-n", "-b", "-o", "simulation.log", "-r", raw.name, "circuit.cir"],
            cwd=directory,
            stdout=stdout,
            stderr=stderr,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ) as process:
            deadline = time.monotonic() + timeout
            try:
                if sys.platform.startswith("linux"):
                    import resource

                    for limit, maximum in [
                        (resource.RLIMIT_FSIZE, 48000000),
                        (resource.RLIMIT_AS, 2**31),
                    ]:
                        _, hard = resource.prlimit(process.pid, limit)
                        resource.prlimit(
                            process.pid,
                            limit,
                            (maximum if hard < 0 else min(hard, maximum), hard),
                        )
                while process.poll() is None:
                    check_active()
                    if time.monotonic() >= deadline:
                        raise ValueError(
                            f"Ngspice exceeded the {timeout} second timeout."
                        )
                    if raw.exists() and raw.stat().st_size > 48000000:
                        raise ValueError("Raw output exceeded the run size limit.")
                    time.sleep(0.05)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
    log = (directory / "simulation.log").read_text(errors="replace")
    errors = [
        line
        for line in log.splitlines()
        if any(
            term in line.lower()
            for term in (
                "error:",
                "fatal",
                "simulation(s) aborted",
                "timestep too small",
                "analysis aborted",
            )
        )
    ]
    if process.returncode or errors or not raw.exists():
        raise ValueError(
            "\n".join(errors) or log[-2000:] or "Ngspice produced no raw data."
        )
    return raw
