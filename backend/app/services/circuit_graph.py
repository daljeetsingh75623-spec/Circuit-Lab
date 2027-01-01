"""Only trusted template tokens and parsed numbers enter simulator input."""

import re

SKY = {"N": "sky130_fd_pr__nfet_01v8", "P": "sky130_fd_pr__pfet_01v8"}
RC = "RC Low-pass Filter"
SUPPORTED_TEMPLATES = {
    RC,
    "Ring Oscillator",
    "Differential Amplifier",
    "Current Mirror",
    "LDO",
}


def has_template(kind: str | None) -> bool:
    """Return True if the circuit type has a built-in connectivity template."""
    if not kind:
        return True
    k = kind.strip()
    return k in SUPPORTED_TEMPLATES or k.lower() in {"ldo", "low-dropout regulator"}


def build(s, matches):
    kind = s["circuit_type"]
    ref = next(
        (
            x["asset"]
            for x in matches
            if x["asset"]["design_id"] in {"IC01", "IC02", "IC03", "IC04", "IC05"}
        ),
        None,
    )
    v = s.get("supply_V")
    temp = s.get("temperature_C", 27)
    load = s.get("load_F")
    lines = []
    directives = []
    blocks = []
    if s.get("architecture") in ("folded cascode", "telescopic"):
        raise ValueError(
            "Requested architecture is unsupported. Choose a supported topology."
        )
    if kind in ("Differential CTLE", "Op-Amp") and s.get("input_pair", "").startswith(
        "p"
    ):
        raise ValueError(
            "This template only supports an NMOS input pair. Choose a compatible topology."
        )
    if kind == "Op-Amp" and s.get("stages", 2) != 2:
        raise ValueError(
            "This template supports two op-amp stages. Change the topology or stage count."
        )
    if kind == RC:
        lines = [
            "Vin in 0 AC 1",
            f"R1 in out {s['resistance_ohm']}",
            f"C1 out 0 {s['capacitance_F']}",
        ]
        blocks = ["Series resistor", "Shunt capacitor"]
        directives = [".ac dec 50 1m 1gig", ".print ac vdb(out)"]
    elif kind == "Ring Oscillator":
        n = s["stages"]
        lines = [f"Vdd vdd 0 {v}"]
        for i in range(1, n + 1):
            blocks.append(f"Inverter {i} · n{i - 1 or n} → n{i}")
            for j, (rail, model, w) in enumerate([("vdd", "P", 4), ("0", "N", 2)]):
                lines.append(
                    f"M{2 * i - 1 + j} n{i} n{i - 1 or n} {rail} {rail} {model} W={w}u L=0.5u"
                )
            lines.append(f"C{i} n{i} 0 {load or 1e-13}")
        directives = [
            ".ic v(n1)=0 v(n2)=" + str(v),
            ".tran 5p 10n uic",
            ".print tran v(n1) v(n2)",
        ]
    elif kind == "Differential Amplifier":
        p = s.get("input_pair", "n").startswith("p")
        a, b, x, y = ("P", "N", "vdd", "0") if p else ("N", "P", "0", "vdd")
        if (
            not s.get("active_load", b.lower()).startswith(b.lower())
            or not s.get("tail_source", a.lower()).startswith(a.lower())
            or s.get("output") == "differential output"
        ):
            raise ValueError(
                "This template requires a complementary mirror, matching tail polarity and single-ended output."
            )
        cm = s.get("common_mode_V", v / 2)
        lines = [
            f"Vdd vdd 0 {v}",
            f"Vp ip 0 DC {cm} AC 0.5",
            f"Vm im 0 DC {cm} AC 0.5 180",
            f"M1 a ip tail {x} {a} W=10u L=0.5u",
            f"M2 out im tail {x} {a} W=10u L=0.5u",
            f"M3 a a {y} {y} {b} W=20u L=0.5u",
            f"M4 out a {y} {y} {b} W=20u L=0.5u",
            f"M5 tail bias {x} {x} {a} W=10u L=0.5u",
            f"M6 bias bias {x} {x} {a} W=10u L=0.5u",
            "Iref "
            + ("bias 0 " if p else "vdd bias ")
            + str(s.get("tail_A", s.get("bias_A", 2e-5))),
            f"Cl out 0 {load or 2e-12}",
        ]
        blocks = ["Differential input pair", "Active mirror load", "Tail mirror"]
        directives = [".ac dec 40 1 1gig", ".print ac vdb(out)"]
    elif kind == "Current Mirror":
        ref = None
        lines = [
            f"Vdd vdd 0 {v}",
            "M1 b b 0 0 N W=10u L=0.5u",
            "M2 out b 0 0 N W=10u L=0.5u",
            f"Iref vdd b {s.get('bias_A', 5e-5)}",
            "Vtest out 0 0",
        ]
        blocks = ["Diode-connected reference", "Output device"]
        directives = [f".dc Vtest 0 {v} 0.01", ".print dc i(Vtest)"]
    elif kind.lower() in ("ldo", "low-dropout regulator"):
        vref = s.get("vref_V") or s.get("reference_V") or round(v * 0.5, 4)
        vout = s.get("output_V") or s.get("vout_V") or vref
        rfb2 = s.get("rfb2_ohm", 100e3)
        rfb1 = s.get(
            "rfb1_ohm",
            rfb2 * max((vout - vref) / vref, 0.1) if vout > vref else 100e3,
        )
        cout = s.get("load_F") or s.get("cout_F") or s.get("capacitance_F") or 1e-6
        bias = s.get("bias_A", 2e-5)
        lines = [
            f"Vdd vdd 0 {v}",
            f"Vref vref 0 {vref}",
            "M1 a vref tail 0 N W=10u L=0.5u",
            "M2 ea_out fb tail 0 N W=10u L=0.5u",
            "M3 a a vdd vdd P W=20u L=0.5u",
            "M4 ea_out a vdd vdd P W=20u L=0.5u",
            "M5 tail bias 0 0 N W=10u L=0.5u",
            "M6 bias bias 0 0 N W=10u L=0.5u",
            f"Iref vdd bias {bias}",
            "Mp out ea_out vdd vdd P W=20u L=0.5u",
            f"Rfb1 out fb {rfb1}",
            f"Rfb2 fb 0 {rfb2}",
            f"Cout out 0 {cout}",
        ]
        if s.get("load_ohm") or s.get("rload_ohm"):
            lines.append(f"Rload out 0 {s.get('load_ohm') or s.get('rload_ohm')}")
        elif s.get("load_A"):
            lines.append(f"Rload out 0 {vout / s['load_A']}")
        blocks = [
            "Error amplifier (unverified initial estimates)",
            "PMOS pass device (unverified initial estimates)",
            "Feedback divider",
            "Reference input (unverified estimate)",
            "Output capacitor",
        ]
        directives = [f".dc Vdd {v} {v} 0.1", ".op", ".print dc v(out) v(fb)"]
    elif ref:
        if s.get("reference") and s["reference"] != ref["design_id"]:
            raise ValueError(
                "Requested reference does not match this topology. Select a matching reference."
            )
        blocks = ref["reusable_blocks"]
        for line in ref["spice_netlist"]["raw_text"].splitlines()[1:]:
            if line.startswith((".temp", ".model", ".end")):
                continue
            if line.startswith("."):
                directives.append(line.replace(" 1.8 ", f" {v} "))
                continue
            if line.startswith("Vdd "):
                line = f"Vdd vdd 0 {v}"
            if line.startswith("Vclk "):
                line = line.replace(" 1.8 ", f" {v} ")
            if line.startswith("Iref ") and "bias_A" in s:
                line = "Iref vdd b " + str(s["bias_A"])
            if line.startswith(("Cl ", "Cp ", "Cn ")) and load:
                line = line.rsplit(" ", 1)[0] + " " + str(load)
            if line.startswith("Cc ") and "compensation_F" in s:
                line = "Cc x out " + str(s["compensation_F"])
            if line.startswith("Vin ") and "common_mode_V" in s:
                cm = s["common_mode_V"]
                line = f"Vin in 0 PULSE({cm} {cm + 0.02} 100n 2n 2n 500n 1u)"
            if kind == "Differential CTLE" and "common_mode_V" in s:
                line = line.replace("DC 1 AC", f"DC {s['common_mode_V']} AC")
            lines.append(line)
    else:
        raise ValueError(
            "No supported connectivity template. Choose a supported circuit or supply a matching reference."
        )
    devices = []
    for line in lines:
        fields = line.split()
        name = fields[0]
        if name.startswith("M"):
            model = fields[5]
            width = s.get(
                model.lower() + "_width_m",
                s.get("width_m", float(fields[6][2:-1]) * 1e-6),
            )
            width = s.get(name + "_width_m", width)
            length = s.get(
                name + "_length_m", s.get("length_m", float(fields[7][2:-1]) * 1e-6)
            )
            devices.append(
                {
                    "id": name,
                    "pins": dict(zip(["drain", "gate", "source", "bulk"], fields[1:5])),
                    "model": model,
                    "width_m": width,
                    "length_m": length,
                }
            )
        else:
            value = " ".join(fields[3:])
            if name.startswith(("R", "C")):
                key = name.lower() + ("_F" if name.startswith("C") else "_ohm")
                value = str(s.get(key, value))
            devices.append(
                {
                    "id": name,
                    "pins": dict(zip(["positive", "negative"], fields[1:3])),
                    "value": value,
                }
            )
    names = {d["id"].lower() for d in devices}
    for key in s:
        if (
            re.match(r"^(M\d+|[rc](\d+|s|p|n))_", key)
            and key.split("_")[0].lower() not in names
        ):
            raise ValueError(
                f"Requested component {key} is absent. Check component IDs."
            )
    count = sum("model" in d for d in devices)
    if s.get("transistors", count) != count:
        raise ValueError(
            f"Template has {count} transistors. Revise the count or choose a different topology."
        )
    nodes = sorted({node for d in devices for node in d["pins"].values()})
    if "initial_voltages" in s and kind == "Ring Oscillator":
        values = s["initial_voltages"]
        if len(values) != s["stages"]:
            raise ValueError("Provide one initial voltage per stage.")
        directives = [line for line in directives if not line.startswith(".ic")]
        directives.insert(
            0, ".ic " + " ".join(f"v(n{i})={v:g}" for i, v in enumerate(values, 1))
        )
    if s.get("initial_nodes"):
        directives = [line for line in directives if not line.startswith(".ic")]
        directives.insert(
            0,
            ".ic "
            + " ".join(
                f"v({node})={value:g}" for node, value in s["initial_nodes"].items()
            ),
        )
    if "timestep_s" in s:
        directives = [line for line in directives if not line.startswith(".tran")]
        directives.append(
            f".tran {s['timestep_s']:g} {s['duration_s']:g}"
            + (" uic" if "initial_voltages" in s or "initial_nodes" in s else "")
        )
    terminals = {
        "power": [n for n in nodes if n == "vdd"],
        "ground": ["0"],
        "inputs": [n for n in nodes if n in ("ip", "im", "in", "clk")],
        "outputs": [n for n in nodes if n in ("out", "op", "on", "q", "qb", "n1")],
        "bias": [n for n in nodes if n in ("bias", "tail", "b")],
    }
    return {
        "topology": kind,
        "reference": ref["design_id"] if ref else None,
        "blocks": blocks,
        "devices": devices,
        "nodes": nodes,
        "terminals": terminals,
        "temperature_C": temp,
        "models": s.get("models"),
        "plan": directives,
        "tests": (ref or {}).get("measurements_and_criteria", [])
        or ["Check DC operating point and transfer response"],
        "constraints": s.get("constraints", []),
    }


def render(graph, lib=None, corner="tt", probe=False):
    lines = ["Circuit Lab proposal", f".temp {graph['temperature_C']}"]
    if lib:
        lines.append(f'.lib "{lib}" {corner}')
    elif any("model" in d for d in graph["devices"]):
        lines.extend(
            graph.get("models")
            or [
                ".model N NMOS (level=1 vto=0.42 kp=200u lambda=0.04)",
                ".model P PMOS (level=1 vto=-0.42 kp=100u lambda=0.04)",
            ]
        )
    for d in graph["devices"]:
        pins = " ".join(d["pins"].values())
        if "model" not in d:
            lines.append(f"{d['id']} {pins} {d['value']}")
        else:
            model = SKY.get(d["model"], d["model"]) if lib else d["model"]
            scale = 1e6 if lib else 1
            lines.append(
                f"{'X' if lib else ''}{d['id']} {pins} {model} W={d['width_m'] * scale:.12g} L={d['length_m'] * scale:.12g}"
            )
    lines.extend([".op"] if probe else graph["plan"])
    return "\n".join([*lines, ".end"])
