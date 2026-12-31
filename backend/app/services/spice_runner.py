import os
import shutil
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.schemas.schematic import SchematicDocument
from app.schemas.simulation import SimulationMetric, SimulationRunResult, SimulationType
from app.services.spice_parser import parse_ngspice_output
from app.services.testbench_builder import build_testbench_deck

_DEFAULT_NGSPICE_PATHS = (
    r"C:\Users\Daljeet Singh\Documents\projects\ngspice-47_64\Spice64\bin\ngspice_con.exe",
    r"C:\Users\Daljeet Singh\Documents\projects\ngspice-47_64\Spice64\bin\ngspice.exe",
)


def detect_simulator() -> str | None:
    """Return path to ngspice executable if installed, else None."""
    env_path = os.environ.get("NGSPICE_PATH")
    if env_path and Path(env_path).is_file():
        return env_path
    found = shutil.which("ngspice_con") or shutil.which("ngspice")
    if found:
        return found
    for candidate in _DEFAULT_NGSPICE_PATHS:
        if Path(candidate).is_file():
            return candidate
    return None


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
    with tempfile.TemporaryDirectory() as tmpdir:
        for tb in testbenches:
            deck_path = Path(tmpdir) / f"{tb.sim_type}.cir"
            deck_path.write_text(tb.spice_deck, encoding="utf-8")
            proc = subprocess.run(
                [sim_bin, "-b", str(deck_path)],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            parsed_metrics, parsed_errors = parse_ngspice_output(proc.stdout, proc.stderr)
            metrics.extend(parsed_metrics)
            errors.extend(parsed_errors)
            if proc.returncode != 0 and not parsed_errors:
                errors.append(f"{tb.sim_type.upper()} simulation failed: {proc.stderr.strip()}")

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
