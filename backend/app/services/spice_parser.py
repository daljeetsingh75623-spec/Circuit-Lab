import re

from app.schemas.simulation import SimulationMetric


def parse_ngspice_output(stdout: str, stderr: str = "") -> tuple[list[SimulationMetric], list[str]]:
    """Parse real ngspice batch stdout/stderr for measurements and convergence errors."""
    metrics: list[SimulationMetric] = []
    errors: list[str] = []

    combined = f"{stdout}\n{stderr}"
    for line in combined.splitlines():
        low = line.lower()
        if "timestep too small" in low or "singular matrix" in low or line.strip().startswith("Error:"):
            errors.append(line.strip())

        # Parse ngspice .meas output lines like: "dc_gain = 1.250000e+01"
        m = re.match(r"^\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*$", line)
        if m:
            name = m.group(1)
            val = float(m.group(2))
            unit = "dB" if "gain" in name.lower() else "Hz" if "bw" in name.lower() or "freq" in name.lower() else ""
            metrics.append(SimulationMetric(name=name, value=val, unit=unit, source="ngspice"))

    return metrics, errors
