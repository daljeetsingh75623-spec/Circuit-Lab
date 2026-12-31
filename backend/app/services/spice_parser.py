import re

from app.schemas.simulation import SimulationMetric


def parse_ngspice_output(
    stdout: str, stderr: str = ""
) -> tuple[list[SimulationMetric], list[str]]:
    """Parse real ngspice batch stdout/stderr for measurements and convergence errors."""
    metrics: list[SimulationMetric] = []
    errors: list[str] = []

    combined = f"{stdout}\n{stderr}"
    for line in combined.splitlines():
        low = line.lower()
        if (
            "timestep too small" in low
            or "singular matrix" in low
            or line.strip().startswith("Error:")
        ):
            errors.append(line.strip())

        # Parse ngspice .meas output lines like: "dc_gain = 1.250000e+01"
        m = re.match(
            r"^\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*=\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*$",
            line,
        )
        if m:
            name = m.group(1)
            val = float(m.group(2))
            unit = (
                "dB"
                if "gain" in name.lower()
                else "Hz"
                if "bw" in name.lower() or "freq" in name.lower()
                else ""
            )
            metrics.append(
                SimulationMetric(name=name, value=val, unit=unit, source="ngspice")
            )

    return metrics, errors


def read_raw(path, expected):
    """Decode one ngspice batch plot from binary or indexed ASCII raw output."""
    import math
    import struct

    with path.open("rb") as stream:
        header = {}
        for _ in range(20):
            line = stream.readline(4096).decode("ascii").strip()
            key, _, value = line.partition(":")
            if key == "Variables":
                break
            header[key] = value.strip()
        else:
            raise ValueError("Missing raw variable definitions.")
        if expected.lower() not in header["Plotname"].lower():
            raise ValueError(f"Expected {expected}, received {header['Plotname']}.")
        columns = int(header["No. Variables"])
        rows = int(header["No. Points"])
        if not 0 < columns <= 512 or not 0 < rows or columns * rows > 3000000:
            raise ValueError(
                "Empty or oversized raw plot. Reduce the simulation window."
            )
        names = [
            stream.readline(4096).decode().split()[1].lower() for _ in range(columns)
        ]
        complex_plot = "complex" in header["Flags"]
        encoding = stream.readline().strip()
        if encoding == b"Values:":
            data = {name: [] for name in names}
            for row in range(rows):
                for col, name in enumerate(names):
                    fields = stream.readline(1024).split()
                    if col == 0:
                        if len(fields) != 2 or fields[0] != str(row).encode():
                            raise ValueError(f"Missing raw sample index {row}.")
                        fields = fields[1:]
                    if len(fields) != 1:
                        raise ValueError(f"Invalid raw sample for {name}.")
                    parts = fields[0].split(b",")
                    if len(parts) != (2 if complex_plot else 1):
                        raise ValueError(f"Invalid raw vector format for {name}.")
                    values = [float(v) for v in parts]
                    if not all(map(math.isfinite, values)):
                        raise ValueError(f"Invalid raw sample in {name}.")
                    data[name].append(complex(*values) if complex_plot else values[0])
            if "Noise" not in expected and stream.read(1024).strip():
                raise ValueError("Unexpected additional plot in raw file.")
            return data
        if encoding != b"Binary:":
            raise ValueError("Unrecognized ngspice raw plot encoding.")
        record = struct.Struct("=" + "d" * columns * (2 if complex_plot else 1))
        payload = stream.read(rows * record.size)
        if "Noise" not in expected and stream.read(1):
            raise ValueError("Unexpected additional plot in raw file.")
        if len(payload) != rows * record.size:
            raise ValueError("Incomplete or unexpected numerical output.")
    data = {name: [] for name in names}
    for values in record.iter_unpack(payload):
        for i, name in enumerate(names):
            value = complex(*values[2 * i : 2 * i + 2]) if complex_plot else values[i]
            if not math.isfinite(value.real) or not math.isfinite(value.imag):
                raise ValueError(f"Invalid raw sample in {name}.")
            data[name].append(value)
    return data


def read_wrdata(path):
    """Read ngspice wrdata tables written with wr_vecnames and wr_singlescale.

    Consecutive repeated vector names identify real/imaginary column pairs.
    """
    import math

    with path.open(encoding="ascii") as stream:
        names = stream.readline().lower().split()
        if len(names) < 2 or len(names) > 512:
            raise ValueError("Missing wrdata column names.")
        columns = []
        index = 0
        while index < len(names):
            complex_column = index + 1 < len(names) and names[index] == names[index + 1]
            columns.append((names[index], index, complex_column))
            index += 2 if complex_column else 1
        data = {name: [] for name, _, _ in columns}
        if len(data) != len(columns):
            raise ValueError("Ambiguous wrdata vector names.")
        for i, line in enumerate(stream):
            if (i + 1) * len(names) > 3000000:
                raise ValueError("Oversized wrdata table.")
            values = [float(s) for s in line.split()]
            if len(values) != len(names) or not all(map(math.isfinite, values)):
                raise ValueError(f"Invalid wrdata row {i + 1}.")
            for name, j, is_complex in columns:
                data[name].append(
                    complex(values[j], values[j + 1]) if is_complex else values[j]
                )
        if not data[names[0]]:
            raise ValueError("Empty wrdata table.")
        return data
