"""Compile a bounded analysis deck from the immutable Studio graph."""

import math
import re
from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.core.config import settings
from app.services.circuit_graph import RC, SKY, render
from app.services.compatibility import paths

NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?(?:meg|gig|[tgkmunpf])?"
IDENT = r"[a-zA-Z][a-zA-Z0-9_]*"
STRATEGIES = {
    RC: ["ac"],
    "Ring Oscillator": ["tran"],
    "Op-Amp": ["op", "ac", "tran", "dc"],
    "Differential CTLE": ["op", "ac"],
    "Differential Amplifier": ["op", "ac"],
    "Current Mirror": ["op", "dc"],
    "Comparator": ["tran"],
}
PLOTS = {
    "op": "Operating Point",
    "tran": "Transient",
    "ac": "AC Analysis",
    "dc": "DC transfer",
    "noise": "Noise Spectral Density",
}


class Conditions(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    analyses: list[Literal["op", "ac", "tran", "dc", "noise"]] = Field(
        default_factory=list, max_length=5
    )
    temperature_C: float | None = Field(None, ge=-100, le=200)
    corner: str | None = Field(None, pattern=r"^[a-zA-Z0-9_]{1,32}$")
    step_s: float | None = Field(None, gt=0)
    stop_s: float | None = Field(None, gt=0)
    max_step_s: float | None = Field(None, gt=0)
    start_s: float = Field(0, ge=0)
    sweep: Literal["dec", "oct", "lin"] | None = None
    start_Hz: float | None = Field(None, gt=0)
    stop_Hz: float | None = Field(None, gt=0)
    points_per_decade: int | None = Field(None, ge=2, le=500)
    startup_s: float | None = Field(None, ge=0)


def number(value):
    match = re.fullmatch(f"({NUMBER})", str(value), re.I)
    if not match:
        raise ValueError(f"Invalid component value {value!r}.")
    token = match[1].lower()
    for suffix, scale in (
        ("gig", 1e9),
        ("meg", 1e6),
        ("t", 1e12),
        ("g", 1e9),
        ("k", 1e3),
        ("m", 0.001),
        ("u", 1e-6),
        ("n", 1e-9),
        ("p", 1e-12),
        ("f", 1e-15),
    ):
        if token.endswith(suffix):
            return float(token[: -len(suffix)]) * scale
    return float(token)


def validate_graph(g, spec):
    directives = {
        ".ac": rf"\.ac +(dec|lin|oct) +\d+ +{NUMBER} +{NUMBER}",
        ".tran": rf"\.tran +{NUMBER} +{NUMBER}(?: +uic)?",
        ".ic": rf"\.ic(?: +v\([a-z0-9_]+\)={NUMBER})+",
        ".print": r"\.print +(ac|tran|dc)(?: +(v|vdb|i)\([a-z0-9_,]+\))+",
        ".dc": rf"\.dc +{IDENT} +{NUMBER} +{NUMBER} +{NUMBER}",
        ".op": r"\.op",
    }
    for line in g["plan"]:
        command = line.partition(" ")[0].lower()
        if command not in directives or not re.fullmatch(
            directives[command], line, re.I
        ):
            raise ValueError(
                "Unsafe or unsupported simulation directive in approved revision."
            )
    dc_paths = []
    counts = Counter()
    names = set()
    models = set()
    for line in g.get("models") or []:
        if not re.fullmatch(
            rf"\.model +({IDENT}) +[np]mos +\( *(?:[a-z]\w* *= *{NUMBER}[ ,]*)+\)",
            line,
            re.I,
        ):
            raise ValueError("Invalid MOS model declaration.")
        models.add(line.split()[1])
    for d in g["devices"]:
        name = d["id"]
        if not re.fullmatch(IDENT, name) or name.lower() in names:
            raise ValueError(f"Invalid or duplicate device identifier {name!r}.")
        names.add(name.lower())
        mos = name.startswith("M")
        keys = ["drain", "gate", "source", "bulk"] if mos else ["positive", "negative"]
        if list(d["pins"]) != keys:
            raise ValueError(f"Invalid terminal order on {name}.")
        for node in d["pins"].values():
            if not re.fullmatch(IDENT + "|0", node):
                raise ValueError(f"Invalid node on {name}.")
            counts[node] += 1
        pins = d["pins"]
        if mos:
            dc_paths.append((pins["drain"], pins["source"]))
        elif name.startswith(("V", "R")):
            dc_paths.append((pins["positive"], pins["negative"]))
        if mos:
            polarity = {**{v: k for k, v in SKY.items()}, "N": "N", "P": "P"}.get(
                d["model"]
            )
            if polarity and d["pins"]["bulk"] != ("0" if polarity == "N" else "vdd"):
                raise ValueError(f"Incompatible bulk connection at {name}.")
            if (
                d["model"] not in (models or {"P", "N"})
                and d["model"] not in SKY.values()
            ):
                raise ValueError(f"Undefined model for {name}.")
            if not all(
                math.isfinite(d[k]) and d[k] > 0 for k in ("width_m", "length_m")
            ):
                raise ValueError(f"Invalid MOS dimensions on {name}.")
        elif name.startswith(("R", "C")):
            if not 0 < number(d["value"]) < math.inf:
                raise ValueError(f"{name} must have a positive finite value.")
        elif name.startswith(("V", "I")):
            source = rf"(?:DC +)?{NUMBER}(?: +AC +{NUMBER}(?: +{NUMBER})?)?|AC +{NUMBER}|PULSE\({NUMBER}(?: +{NUMBER}){{6}}\)"
            if not re.fullmatch(source, d["value"], re.I):
                raise ValueError(f"Unsupported source expression on {name}.")
        else:
            raise ValueError(f"Unsupported component {name}.")
    if "0" not in counts or any(n < 2 for n in counts.values()):
        raise ValueError("Missing ground or floating single-terminal node.")
    connected = {"0"}
    for _ in range(len(counts)):
        before = len(connected)
        for a, b in dc_paths:
            if a in connected or b in connected:
                connected.update((a, b))
        if len(connected) == before:
            break
    if set(counts) - connected:
        raise ValueError(
            "Nodes without a DC path to ground: "
            + ", ".join(sorted(set(counts) - connected))
        )
    if any(d.get("model") for d in g["devices"]) and "vdd" not in names:
        raise ValueError("Missing Vdd source.")
    if g["topology"] == "Ring Oscillator":
        by_id = {d["id"]: d for d in g["devices"]}
        for i in range(1, spec["stages"] + 1):
            for index, rail in [(2 * i - 1, "vdd"), (2 * i, "0")]:
                if list(by_id[f"M{index}"]["pins"].values()) != [
                    f"n{i}",
                    f"n{i - 1 or spec['stages']}",
                    rail,
                    rail,
                ]:
                    raise ValueError(
                        f"Incorrect feedback or bulk connection at M{index}."
                    )
    if not math.isfinite(g["temperature_C"]):
        raise ValueError("Invalid revision temperature.")
    sky = g["technology"] == "SKY130A"
    if (
        render(g, g.get("model_library", "sky130.lib.spice") if sky else None, spec.get("corners", ["tt"])[0])
        != g["netlist"]
    ):
        raise ValueError("Approved netlist and displayed device graph differ.")


def model_config(g, spec, cfg):
    if g["technology"] not in {"SKY130A", "Generic / ideal"}:
        raise ValueError(f"No simulation adapter for {g['technology']}.")
    sky = g["technology"] == "SKY130A"
    lib = None
    corner = cfg.corner or spec.get("corners", ["tt"])[0]
    if sky:
        if settings.PDK_NAME.strip().casefold() != "sky130a":
            raise ValueError("The revision requires SKY130A. Check PDK_NAME.")
        if spec.get("pdk", "SKY130A").casefold() != "sky130a" or spec.get("generic"):
            raise ValueError("Approved technology differs from the finalized design specification.")
        root, lib, _ = paths()
        if not lib.resolve().is_relative_to(root) or not lib.is_file():
            raise ValueError(
                "SKY130A model library missing. Configure PDK_ROOT or SKY130A_PATH."
            )
        if not 0 < (spec.get("supply_V") or 0) <= 1.95:
            raise ValueError("Supply must be specified within the supported SKY130A 01v8 range.")
        if not re.fullmatch(r"\w+", corner) or not re.search(
            rf"^\s*\.lib\s+{re.escape(corner)}\s*$",
            lib.read_text(errors="replace"),
            re.I | re.M,
        ):
            raise ValueError("Corner unavailable in configured SKY130A library.")
    elif cfg.corner:
        raise ValueError("Process corners require a PDK-based revision.")
    return {
        "mode": g["technology"],
        "library": lib.as_posix() if lib else None,
        "corner": corner if sky else None,
        "temperature_C": cfg.temperature_C
        if cfg.temperature_C is not None
        else g["temperature_C"],
    }


def deck(g, spec, cfg, model, analysis, duration_factor=1):
    kind = g["topology"]
    original = {line.split()[0].lower(): line for line in g["plan"]}
    # Render only validated device/model records. Original simulator commands never execute.
    base = render(
        dict(g, plan=[], temperature_C=model["temperature_C"]),
        model["library"],
        model["corner"],
    )
    lines = base.splitlines()[:-1]
    if analysis == "ac" and kind not in (
        RC,
        "Differential CTLE",
        "Differential Amplifier",
        "Op-Amp",
    ):
        raise ValueError("This revision has no suitable AC excitation.")
    if analysis == "tran":
        fallback = ".tran 5p 10n"
        if kind == RC:
            tau = math.prod(
                number(d["value"]) for d in g["devices"] if d["id"] in ("R1", "C1")
            )
            fallback = f".tran {tau / 100:g} {10 * tau:g}"
        args = original.get(".tran", fallback).split()
        step = cfg.step_s or number(args[1])
        stop = (cfg.stop_s or number(args[2])) * duration_factor
        if not 1 < stop / step <= 200000:
            raise ValueError("Transient window must contain 2 to 200000 time steps.")
        if kind == RC:
            lines = [
                ("Vin in 0 PULSE(0 1 0 1p 1p 1 2)" if l.startswith("Vin ") else l)
                for l in lines
            ]
        if kind == "Differential CTLE":
            for index, line in enumerate(lines):
                args = line.split()
                if args[0] in ("Vp", "Vm"):
                    bias = number(args[4])
                    excursion = 0.005 if args[0] == "Vp" else -0.005
                    lines[index] += (
                        f" PULSE({bias:g} {bias + excursion:g} {stop / 10:g} {step:g} {step:g} {stop / 2:g} {stop:g})"
                    )
        if kind == "Ring Oscillator":
            vals = spec.get("initial_voltages") or [
                spec["supply_V"] if i % 2 else 0 for i in range(spec["stages"])
            ]
            vals = spec.get("initial_nodes") or {f"n{i}": v for i, v in enumerate(vals, 1)}
            if any(
                n not in g["nodes"] or not math.isfinite(v) for n, v in vals.items()
            ):
                raise ValueError("Invalid initial conditions.")
            lines.append(".ic " + " ".join(f"v({n})={v:g}" for n, v in vals.items()))
        if cfg.start_s >= stop or stop / min(step, cfg.max_step_s or step) > 200000:
            raise ValueError("Invalid transient start time or maximum step.")
        window = (
            f" {cfg.start_s:g} {cfg.max_step_s or step:g}"
            if cfg.start_s or cfg.max_step_s
            else ""
        )
        lines.append(
            f".tran {step:g} {stop:g}{window}"
            + (" uic" if kind == "Ring Oscillator" else "")
        )
    elif analysis in {"ac", "noise"}:
        _, sweep, count, start, stop = original.get(".ac", ".ac dec 80 1 10gig").split()
        f1, f2 = cfg.start_Hz or number(start), cfg.stop_Hz or number(stop)
        points = cfg.points_per_decade or int(count)
        sweep = cfg.sweep or sweep
        if f2 <= f1:
            raise ValueError("AC stop frequency must exceed start frequency.")
        if analysis == "noise":
            if kind == RC:
                source, signal = "Vin", "out"
            elif kind == "Differential CTLE":
                source, signal = "Vp", "op,on"
            else:
                raise ValueError(
                    "No supported input-referred noise testbench for this revision."
                )
            lines.append(
                f".noise v({signal}) {source} {sweep} {points} {f1:g} {f2:g} 1"
            )
            return "\n".join(lines + [".end", ""])
        if kind == "Op-Amp":
            # Series injection at the high-impedance feedback gate preserves DC bias.
            gate = next(d for d in g["devices"] if d["id"] == "M1")
            if gate["pins"]["gate"] != "out":
                raise ValueError("No supported op-amp loop injection point.")
            lines = [re.sub(r"^((?:X)?M1 \w+) out ", r"\1 fb_probe ", l) for l in lines]
            lines.append("Vloop fb_probe out DC 0 AC 1")
        lines.append(f".ac {sweep} {points} {f1:g} {f2:g}")
    elif analysis == "dc" and kind == "Op-Amp":
        rail = spec["supply_V"]
        lines.append(f".dc Vin 0 {rail:g} {rail / 200:g}")
    elif analysis == "dc" and ".dc" in original:
        sweep = original[".dc"]
        if not re.fullmatch(rf"\.dc Vtest {NUMBER} {NUMBER} {NUMBER}", sweep, re.I):
            raise ValueError("Unsupported DC sweep.")
        lines.append(sweep)
    elif analysis == "op":
        if not model["library"]:
            mos = [d["id"].lower() for d in g["devices"] if d.get("model")]
            lines.append(
                ".save all "
                + " ".join(
                    f"@{name}[{k}]"
                    for name in mos
                    for k in ("id", "gm", "vgs", "vds", "vdsat")
                )
            )
        lines.append(".op")
    else:
        raise ValueError(f"Unsupported {analysis} testbench for {kind}.")
    return "\n".join(lines + [".end", ""])
