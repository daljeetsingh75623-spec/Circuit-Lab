"""Incremental design briefs, normalized to SI, with per-field provenance."""

import re
from decimal import Decimal
from math import isfinite

from app.models.design import Design
from app.services.knowledge_base import _load_reference_kb

TYPES = {
    "Differential CTLE": r"ctle|continuous[ -]time linear equalizer",
    "Op-Amp": r"op[ -]?amp|operational amplifier|ota",
    "Differential Amplifier": r"diff(?:erential)?[ -](?:amp(?:lifier)?|pair)",
    "Ring Oscillator": r"ring[ -]oscillator",
    "RC Low-pass Filter": r"rc[ -](?:low[ -]?pass|filter)|low[ -]?pass rc",
    "Comparator": r"comparator",
    "Cascode Current Mirror": r"cascode current[ -]mirror",
    "Current Mirror": r"current[ -]mirror",
}
PREFIX = {
    "": 0,
    "f": -15,
    "p": -12,
    "n": -9,
    "u": -6,
    "µ": -6,
    "μ": -6,
    "m": -3,
    "k": 3,
    "M": 6,
    "g": 9,
    "meg": 6,
}
NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?"
VALUE = re.compile(
    rf"(?<![\w.])({NUMBER})(?:\s*[-–]\s*({NUMBER}))?\s*(meg|[fpnuµμmkG]?)\s*(ohms?|Ω|Hz|dB|°C|°|[VFAWm])(?=$|[^\w])",
    re.IGNORECASE,
)
WORDS = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
]


def classify(text):
    for name, pat in TYPES.items():
        if re.search(rf"\b(?:{pat})\b", text, re.IGNORECASE):
            return name


SECTION_RULES = [
    ("model definitions", r"^\.model\b"),
    ("verification", r"^(?:IC\d+-\d+|test case|check all|verification)"),
    ("initial conditions", r"\.ic\b|initial (?:node |conditions|voltages?)"),
    ("simulation", r"\.tran\b|simulation directives"),
    ("measurement", r"crossings?|measurement|interpolate|compute frequency"),
    ("output generation", r"^(?:generate|show|plot|return)\b"),
    (
        "electrical specifications",
        r"\b(?:supply|vdd|ground|temperature)\s*[=:]|electrical spec",
    ),
    ("device dimensions", r"\b(?:width|length|dimensions|[un?]m\s+[np]mos)"),
    ("connectivity", r"\b(?:connect|tie|bulks?|to ground|topology)\b"),
]


def sections(prompt):
    result = []
    for match in re.finditer(r"[^\n]+?(?:(?<=[.!?])(?=\s)|(?=\n|$))", prompt):
        statement = match[0].strip()
        if statement:
            section = next(
                (
                    name
                    for name, pattern in SECTION_RULES
                    if re.search(pattern, statement, re.I)
                ),
                "circuit description",
            )
            result.append((match.start(), match.end(), section))
    return result


def extract(prompt, previous=None):
    text = (
        re.sub(r"\s+", " ", re.sub(r"[*#\x60_•]", "", prompt))
        .replace("‑", "-")
        .replace("−", "-")
        .strip()
    )
    low = text.lower()
    kb = {r["design_id"]: r for r in _load_reference_kb()}
    ref = re.search(r"\bic\d+\b", text, re.IGNORECASE)
    ref = ref[0].upper() if ref else None
    kind = classify(text)
    old = (previous or {}).get("circuit_type")
    if old and kind == "Current Mirror" and re.search(r"mirror (?:active )?load", low):
        kind = None
    if not kind and ref in kb:
        kind = classify(kb[ref]["design_name"])
    reset = bool(
        re.search(r"\b(?:start over|new design|start fresh)\b", low)
        or (kind and old and kind != old)
    )
    spec = {} if reset else dict(previous or {})
    source = dict(spec.get("parameters", {}))

    def put(key, value, raw, origin="user"):
        if origin != "user" and key in spec:
            return
        spec[key] = value
        position = prompt.lower().find(raw.lower()) if origin == "user" else -1
        source[key] = dict(
            parameter=key,
            value=value,
            normalized_value=value,
            original=raw,
            original_value=value,
            source=origin,
            unit=None,
            section="circuit description",
            method=origin,
            confidence=1.0 if origin == "user" else None,
            position=position if position >= 0 else None,
        )

    analyses=[]
    for clause in re.split(r"[.;\n]",prompt.lower()):
        if re.search(r"\b(?:run|perform|include|simulate|plot|measure|use)\b",clause) and not re.search(r"\b(?:not|skip|avoid|omit|without)\b",clause):
            for name,pattern in [("tran",r"\btransient\b|step response"),("ac",r"\bac analysis\b|frequency response"),
                                 ("op",r"operating point"),("noise",r"\bnoise analysis\b"),("dc",r"\bdc sweep\b")]:
                if re.search(pattern,clause):
                    analyses.append(name)
    if analyses:
        put("requested_analyses",list(dict.fromkeys(analyses)),", ".join(analyses))
    if kind:
        put("circuit_type", kind, kind, "user" if classify(text) else "knowledge base")
    if ref:
        put("reference", ref, ref)
    pdk = re.search(
        r"\b(sky[ -]?130\w*|skywater[ -]?130(?:\s*nm|a)?|gpdk\d+|gf180\w*|tsmc\w+)\b|\b(?:target )?pdk\s*(?:is |to |[:=] *)?([a-z][\w-]*(?:\s*\d+\w*)?)",
        low,
    )
    if pdk:
        from app.services.compatibility import resolve_pdk

        name = pdk[1] or pdk[2]
        resolved = resolve_pdk(name)
        if resolved is not None:
            pdk_id, is_generic = resolved
            put("pdk", pdk_id, pdk[0])
            put("generic", is_generic, pdk[0])
        else:
            spec["unknown_pdk"] = name
    if re.search(r"\bgeneric (?:simulation|models?|mosfet|level)", low):
        put(
            "generic",
            not bool(
                re.search(
                    r"\b(no|not|without|avoid|never|don't|disable)\b[^.,]*generic", low
                )
            ),
            text,
        )
    for match in re.finditer(
        r"\b(\d+|"
        + "|".join(WORDS)
        + r")[ -]+(?:cmos )?(stages?|mosfets?|transistors?)\b",
        low,
    ):
        put(
            "stages" if match[2].startswith("stage") else "transistors",
            int(match[1]) if match[1].isdigit() else WORDS.index(match[1]),
            match[0],
        )
    end = 0
    seen = {}
    conflicts = dict(spec.get("conflicts", {}))
    labels = {
        "supply_V": r"(?:power supply|supply(?: voltage)?|input(?: voltage)?(?!\s*(?:common|bias|cap))|vin|vdd)",
        "ground_V": r"(?:ground|vss|gnd)",
        "common_mode_V": r"(?:common[ -]mode(?:\s+voltage)?|vcm)",
        "input_V": r"(?:input(?: voltage)?|vin)",
        "output_V": r"(?:output(?: voltage)?|vout)",
        "load_A": r"(?:maximum\s+)?load\s+current",
        "reference_V": r"(?:reference voltage|vref)",
        "bias_V": r"(?:bias voltage|vbias)",
        "threshold_V": r"(?:mosfet threshold voltage)",
        "crossing_V": r"crossing threshold",
    }

    spans = sections(prompt)

    def record(key, value, match, section, number=None, unit=None):
        raw = match[0]
        section = next(
            (
                label
                for start, end, label in spans
                if start <= match.start() < end and label != "circuit description"
            ),
            section,
        )
        correction = re.search(
            r"\b(?:actually|instead|correction|correct(?:ed)? to|change|update)\s*[:,]?\s*$",
            prompt[: match.start()],
            re.I,
        )
        if correction:
            seen.pop(key, None)
        if key in seen and seen[key][0] != value:
            conflicts[key] = (
                f"Conflicting {key} assignments: {seen[key][1]!r} and {raw!r}."
            )
        elif key not in seen:
            conflicts.pop(key, None)
        seen[key] = value, raw
        put(key, value, raw)
        source[key].update(
            parameter=key,
            original_value=number,
            unit=unit,
            normalized_value=value,
            section=section,
            method="explicit",
            confidence=1.0,
            position=match.start(),
        )

    volts = rf"(?P<num>{NUMBER})[ \t]*(?P<unit>mV|V)?(?!\w|\.\d)"
    # Mask directives and acceptance cases without changing source offsets.
    rail_context = re.sub(
        r"(?im)^[ \t]*(?:\.(?:model|ic|tran|meas\w*)\b|(?:IC\d+-\d+|test case \d+)\b)[^\n]*",
        lambda match: " " * len(match[0]),
        prompt,
    )
    for start, end, section in spans:
        if section in {"verification", "model definitions", "output generation"}:
            rail_context = (
                rail_context[:start] + " " * (end - start) + rail_context[end:]
            )
    for key, label in labels.items():
        patterns = [rf"\b{label}\b[ \t]*(?:(?:is|to|of|=|:)[ \t]*)?{volts}"]
        if key == "supply_V":
            patterns.append(rf"(?P<num>{NUMBER})\s*(?P<unit>mV|V)\s+supply\b")
        if key == "crossing_V":
            patterns.append(rf"(?P<num>{NUMBER})\s*(?P<unit>mV|V)\s+crossings?\b")
        matches = sorted(
            (m for pat in patterns for m in re.finditer(pat, rail_context, re.I)),
            key=lambda m: m.start(),
        )
        if key == "supply_V" and kind:
            shorthand = re.search(
                rf"^\s*(?:{re.escape(kind)}|{TYPES[kind]})\s+{volts}", prompt, re.I
            )
            if not shorthand and kind == "Ring Oscillator":
                shorthand = re.search(
                    rf"^\s*\w+[ -]stage ring oscillator\s+{volts}", prompt, re.I
                )
            if shorthand and shorthand["unit"]:
                matches.insert(0, shorthand)
        for m in matches:
            unit = m["unit"] or ""
            value = float(Decimal(m["num"]).scaleb(-3 if unit.lower() == "mv" else 0))
            record(
                key,
                value,
                m,
                "measurement" if key == "crossing_V" else "electrical specifications",
                m["num"],
                unit,
            )
    models = list(
        re.finditer(
            r"(?im)^\s*(\.model[ \t]+\w+[ \t]+[np]mos[ \t]*\([^()\n]*\))", prompt
        )
    )
    if models and all(re.search(r"\blevel\s*=\s*1\b", m[1], re.I) for m in models):
        put("models", [m[1] for m in models], models[0][1])
        put("generic", True, models[0][1])
    timing = rf"({NUMBER})\s*(meg|[fpnumk]?)(?:s)?\b"
    tran = re.search(rf"\.tran\s+{timing}\s+{timing}", prompt, re.I)
    if tran:
        for key, i in [("timestep_s", 1), ("duration_s", 3)]:
            record(
                key,
                float(Decimal(tran[i]).scaleb(PREFIX[tran[i + 1].lower()])),
                tran,
                "simulation",
                tran[i],
                tran[i + 1],
            )
    start = re.search(rf"\bafter\s+{timing}", prompt, re.I)
    if start:
        record(
            "measurement_start_s",
            float(Decimal(start[1]).scaleb(PREFIX[start[2].lower()])),
            start,
            "measurement",
            start[1],
            start[2],
        )
    initial = re.search(
        rf"initial voltages[^.\n]*?\bto\s+((?:{NUMBER}(?:,\s*| and |\s+))+{NUMBER})\s*V",
        prompt,
        re.I,
    )
    if initial:
        record(
            "initial_voltages",
            [float(v) for v in re.findall(NUMBER, initial[1])],
            initial,
            "initial conditions",
        )
    for directive in re.finditer(r"(?im)^\s*\.ic\s+([^\n]+)", prompt):
        nodes = re.findall(rf"v\((\w+)\)\s*=\s*({NUMBER})", directive[1], re.I)
        if nodes:
            record(
                "initial_nodes",
                {node: float(value) for node, value in nodes},
                directive,
                "initial conditions",
            )
    for case in re.finditer(r"(?im)^(IC\d+-\d+)[^\n]*", prompt):
        limit = re.search(rf"([<>]=?)\s*({NUMBER})\s*(m?V)\b", case[0], re.I)
        if limit:
            record(
                case[1].lower() + "_limit",
                {
                    "operator": limit[1],
                    "volts": float(
                        Decimal(limit[2]).scaleb(-3 if limit[3].lower() == "mv" else 0)
                    ),
                },
                case,
                "verification",
                limit[2],
                limit[3],
            )
    for m in re.finditer(rf"temperature\s*[:=]?\s*({NUMBER})\s*C\b", prompt, re.I):
        record("temperature_C", float(m[1]), m, "electrical specifications", m[1], "C")
    # Keep newlines and offsets for quantities and their local context.
    quantity_text = re.sub(r"(?im)^\s*\.model[^\n]*", lambda m: " " * len(m[0]), prompt)
    for m in VALUE.finditer(quantity_text):
        before = quantity_text[end : m.start()].lower().strip()
        after = quantity_text[m.end() :].lower().strip()
        end = m.end()
        unit = m[4].lower()
        prefix = m[3]
        exp = PREFIX.get(prefix, PREFIX.get(prefix.lower()))
        if exp is None:
            continue
        try:
            num = float(Decimal(m[1]).scaleb(exp))
        except ArithmeticError:
            continue
        if not isfinite(num):
            continue
        key = {
            "f": "load_F",
            "a": "tail_A" if "tail" in before else "bias_A",
            "w": "power_W",
            "°c": "temperature_C",
            "°": "phase_margin_deg",
            "db": "gain_dB",
            "hz": "bandwidth_Hz"
            if re.search("bandwidth|gbw|bw|cutoff", before)
            else "frequency_Hz",
        }.get(unit, "resistance_ohm")
        if unit == "v":
            continue
        if unit == "m":
            key = (
                "length_m"
                if re.search(r"\bl(?:ength)?\b", before)
                else "p_width_m"
                if re.match(r"pmos\b", after)
                or "pmos" in before
                and not re.match(r"nmos\b", after)
                else "n_width_m"
                if re.match(r"nmos\b", after) or "nmos" in before
                else "width_m"
                if re.search(r"\bw(?:idth)?\b", before)
                else "node_m"
            )
        if unit == "hz" and re.match("unity.gain bandwidth|bandwidth|gbw", after):
            key = "bandwidth_Hz"
        if unit == "f" and spec.get("circuit_type") == "RC Low-pass Filter":
            key = "capacitance_F"
        elif unit == "f" and re.search(r"\bcc\b|miller capacitor", before):
            key = "compensation_F"
        instance = re.search(
            r"\bm(\d+)\b(?:\s*\([np]mos\))?\s*(?:w|l|width|length)?\s*[:=]?\s*$", before
        )
        if instance and unit == "m":
            key = "M" + instance[1] + ("_length_m" if key == "length_m" else "_width_m")
        component = re.search(r"\b([rc](?:\d+|s|p|n))\s*[:=]\s*$", before)
        if component and spec.get("circuit_type") != "RC Low-pass Filter":
            key = component[1].lower() + ("_F" if unit == "f" else "_ohm")
        record(
            key,
            num,
            m,
            "device dimensions" if unit == "m" else "electrical specifications",
            m[1],
            m[3] + m[4],
        )
        if key in {"gain_dB","phase_margin_deg","power_W","frequency_Hz","bandwidth_Hz"}:
            tolerance=re.match(r"\s*(?:±|\+/-)\s*(\d+(?:\.\d+)?)\s*%",after)
            if tolerance:
                source[key]["tolerance_percent"]=float(tolerance[1])
            qualifier = re.split(r"[.;\n,]",before)[-1]
            for pattern,op in [(r"at least|minimum|>=|≥",">="),(r"at most|maximum|<=|≤","<="),
                               (r"greater than|above|>",">"),(r"less than|below|<","<")]:
                if re.search(pattern,qualifier):
                    source[key]["operator"] = op
                    break
            if key=="bandwidth_Hz" and re.search(r"unity.gain|gbw",qualifier+" "+after[:22]):
                source[key]["metric"]="unity_gain_bandwidth_Hz"
        if not m[2]:
            spec.pop(key + "_max", None)
            source.pop(key + "_max", None)
        if m[2]:
            upper = float(Decimal(m[2]).scaleb(exp))
            if isfinite(upper):
                put(key + "_max", upper, m[0])
    if conflicts:
        spec["conflicts"] = conflicts
    else:
        spec.pop("conflicts", None)
    for key, pat in {
        "input_pair": r"(?:n|p)mos input pair",
        "active_load": r"(?:n|p)mos current[ -]mirror (?:active )?load",
        "tail_source": r"[np]mos tail current source",
        "output": r"single[ -]ended output|differential output",
        "architecture": r"miller[ -]compensated|folded cascode|telescopic|strongarm|cascode current mirror",
        "name": r"(?:named|called|circuit name[:=])\s+[\w-]+",
    }.items():
        match = re.search(pat, low)
        if match:
            put(key, match[0], match[0])
    for key, pat in {
        "corners": r"\b(?:tt|ss|ff|sf|fs)\b",
        "analyses": r"\b(?:transient|ac|dc sweep|noise|monte carlo|pvt)\b",
        "tests": r"\bic\d+-\d+\b",
    }.items():
        found = re.findall(
            pat, VALUE.sub(chr(32), text).lower() if key == "corners" else low
        )
        if found:
            put(key, found, ", ".join(found))
    if re.search(r"\b(fix(?:ed)?|must|preserve|do not|keep|locked)\b", low):
        put(
            "constraints",
            list(dict.fromkeys([*spec.get("constraints", []), text])),
            text,
        )
    if spec.get("reference") in kb:
        row = kb[spec["reference"]]
        if classify(row["design_name"]) == spec.get("circuit_type"):
            put(
                "supply_V",
                row["simulation_conditions"]["supply_v"],
                row["supply_voltage"],
                "knowledge base",
            )
            if spec["reference"] == "IC04":
                put("stages", 5, row["design_name"], "knowledge base")
    if (
        spec.get("circuit_type") == "Ring Oscillator"
        and spec.get("stages")
        and source.get("transistors", {}).get("source") != "user"
    ):
        spec.pop("transistors", None)
        put("transistors", 2 * spec["stages"], "2 per inverter", "calculated")
    if spec.get("circuit_type") == "Ring Oscillator":
        for field, val, raw in [
            ("p_width_m", 4e-6, "4 µm"),
            ("n_width_m", 2e-6, "2 µm"),
            ("length_m", 5e-7, "0.5 µm"),
            ("load_F", 1e-13, "100 fF"),
        ]:
            if field.endswith("width_m") and "width_m" in spec:
                if source.get(field, {}).get("source") in ("default", "knowledge base"):
                    spec.pop(field, None)
                    source.pop(field, None)
                continue
            put(
                field,
                val,
                raw,
                "knowledge base" if spec.get("reference") == "IC04" else "default",
            )
    if spec.get("circuit_type"):
        put("temperature_C", 27, "27 °C", "default")
    spec["parameters"] = source
    return spec


def validate(spec):
    kind = spec.get("circuit_type")
    required = (
        ["circuit_type"]
        if not kind
        else ["resistance_ohm", "capacitance_F"]
        if kind == "RC Low-pass Filter"
        else ["supply_V"]
    )
    if kind == "Ring Oscillator":
        required.append("stages")
    missing = [k for k in required if k not in spec]
    errors = list(spec.get("conflicts", {}).values())
    if spec.get("temperature_C", 27) <= -273.15:
        errors.append("Temperature must exceed absolute zero.")
    if spec.get("frequency_Hz_max", float("inf")) < spec.get("frequency_Hz", 0):
        errors.append("Specify an ascending frequency range.")
    for k, v in spec.items():
        if (
            k.endswith(("_m", "_F", "_ohm", "_Hz", "_W", "_A")) or k == "supply_V"
        ) and v <= 0:
            errors.append(f"{k} must be positive.")
    if kind == "Ring Oscillator" and "stages" in spec:
        n = spec["stages"]
        if n < 3 or n % 2 == 0 or n > 101:
            errors.append("Use an odd inverter count from 3 to 101 for this generator.")
        if spec["transistors"] != 2 * n:
            errors.append("Specify two MOSFETs per inverter.")
    if spec.get("common_mode_V", 0) > spec.get("supply_V", float("inf")):
        errors.append("Common mode exceeds supply.")
    if spec.get("ground_V", 0) != 0:
        errors.append("Only a zero-volt ground is supported.")
    return missing, errors


def rank(spec, db, design_id):
    rows = _load_reference_kb()
    for d in db.query(Design).filter(Design.id != design_id):
        if (d.verification_json or {}).get("signoff_ready") and (
            d.architecture_json or {}
        ).get("approved"):
            req = d.requirements_json or {}
            rows.append(
                {
                    "design_id": d.id,
                    "design_name": d.design_name,
                    "circuit_type": d.circuit_type,
                    "pdk_name": req.get("pdk_name"),
                    "architecture": d.architecture_json,
                    "schematic": d.schematic_json,
                    "verification": d.verification_json,
                    "simulation": d.simulation_json,
                }
            )
    matches = []
    for r in rows:
        kind = classify(r["design_name"]) or classify(r["circuit_type"])
        if kind != spec["circuit_type"] and {kind, spec["circuit_type"]} != {
            "Current Mirror",
            "Cascode Current Mirror",
        }:
            continue
        exact = r["design_id"] == spec.get("reference")
        good = ["Main circuit" if kind == spec["circuit_type"] else "Mirror family"]
        bad = []
        raw = r.get("spice_netlist", {}).get("raw_text", "")
        cond = r.get("simulation_conditions", {})
        comparison = {
            "supply_V": cond.get("supply_v"),
            "temperature_C": cond.get("temp_c"),
            "pdk": r.get("pdk_name"),
            "transistors": len(re.findall(r"^M\d+", raw, re.MULTILINE)) or None,
            "stages": {"IC04": 5, "IC01": 2}.get(r["design_id"]),
        }
        if r["design_id"] == "IC04":
            comparison.update(
                load_F=1e-13, p_width_m=4e-6, n_width_m=2e-6, length_m=5e-7
            )
        if spec.get("architecture"):
            (good if spec["architecture"] in r["design_name"].lower() else bad).append(
                spec["architecture"]
            )
        for key, value in comparison.items():
            if key in spec and value is not None:
                (good if spec[key] == value else bad).append(f"{key} = {value}")
        score = (
            (60 if kind == spec["circuit_type"] else 35) + 5 * len(good) - 5 * len(bad)
        )
        matches.append(
            {
                "asset": r,
                "score": 100 if exact else min(score, 95),
                "matching": good,
                "mismatching": bad,
                "reason": "Requested ID and circuit family" if exact else good[0],
                "source": f"Reference PDF pp. {r['pages']}"
                if "pages" in r
                else "Verified project",
            }
        )
    return sorted(matches, key=lambda x: (-x["score"], x["asset"]["design_id"]))[:5]
