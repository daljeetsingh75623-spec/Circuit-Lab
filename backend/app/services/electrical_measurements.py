from bisect import bisect_left, bisect_right
import cmath
import math
import operator
import re
from statistics import mean

from app.services.circuit_graph import RC
from app.services.revision_testbench import number


def crossings(x, y, level, rising=True):
    sign = 1 if rising else -1
    return [
        a + (b - a) * (level - u) / (v - u)
        for a, b, u, v in zip(x, x[1:], y, y[1:])
        if sign * u < sign * level <= sign * v
    ]


def interp(x, y, at):

    i = bisect_left(x, at)
    if i == 0:
        return y[0]
    return y[i - 1] + (y[i] - y[i - 1]) * (at - x[i - 1]) / (x[i] - x[i - 1])


def ring_metrics(data, spec, start):
    x = data["time"]
    i = next((i for i, t in enumerate(x) if t >= start), len(x))
    x, y = x[i:], data["v(n1)"][i:]
    if len(x) < 2:
        raise ValueError("Measurement interval starts after the transient window.")
    rail = spec["supply_V"]
    level = spec.get("crossing_V", rail / 2)
    ups = crossings(x, y, level)
    periods = [b - a for a, b in zip(ups, ups[1:])]
    m = {
        "minimum_V": min(y),
        "maximum_V": max(y),
        "swing_V": max(y) - min(y),
        "full_periods": len(periods),
    }
    warnings = []
    if (
        len(periods) >= 2
        and max(periods) / min(periods) <= 1.1
        and x[-1] - ups[-1] <= 1.2 * mean(periods)
        and all(
            min(y[a:b]) < rail * 0.2 and max(y[a:b]) > rail * 0.8
            for a, b in zip(
                [bisect_left(x, t) for t in ups[:-1]],
                [bisect_left(x, t) for t in ups[1:]],
            )
            if b > a
        )
    ):
        period = mean(periods)
        m.update(
            period_s=period,
            frequency_Hz=1 / period,
            stage_delay_s=period / (2 * spec["stages"]),
        )
        downs = crossings(x, y, level, False)
        high = [
            downs[j] - u
            for u, v in zip(ups, ups[1:])
            if (j := bisect_right(downs, u)) < len(downs) and downs[j] < v
        ]
        if len(high) == len(periods):
            m["duty_cycle_percent"] = 100 * mean(high) / period
        for rising, key in [(True, "rise_s"), (False, "fall_s")]:
            low, high = (0.1, 0.9) if rising else (0.9, 0.1)
            ends = crossings(x, y, high * rail, rising)
            intervals = [
                ends[j] - t
                if (j := bisect_right(ends, t)) < len(ends) and ends[j] < t + period / 2
                else None
                for t in crossings(x, y, low * rail, rising)
            ]
            valid = [v for v in intervals if v is not None]
            if valid:
                m[key] = mean(valid)
    else:
        warnings.append(
            "Insufficient stable oscillation after startup. Increase the transient stop time."
        )
    if "i(vdd)" in data:
        current = data["i(vdd)"][i:]
        m["supply_current_A"] = -sum(
            (b - a) * (u + v) / 2 for a, b, u, v in zip(x, x[1:], current, current[1:])
        ) / (x[-1] - x[0])
        m["power_W"] = rail * m["supply_current_A"]
    return m, warnings


def analyze(kind, analysis, data, graph, spec, cfg):
    metrics, warnings, groups = {}, [], []

    def group(title, x, series, axis, unit):
        stride = max(1, math.ceil(len(x) / 1500))
        indices = sorted(set(range(0, len(x), stride)) | {len(x) - 1})
        groups.append(
            dict(
                title=title,
                xLabel=axis,
                yLabel=unit,
                waveforms=[
                    dict(name=k, points=[dict(x=x[i], y=v[i]) for i in indices])
                    for k, v in series.items()
                ],
            )
        )

    if analysis == "op":
        values = {k: v[0] for k, v in data.items()}
        if "i(vdd)" in values:
            metrics["quiescent_power_W"] = -spec["supply_V"] * values["i(vdd)"]
        if "v(op)" in values and "v(on)" in values:
            metrics["output_common_mode_V"] = (values["v(op)"] + values["v(on)"]) / 2
        return metrics, warnings, groups, values
    x = [v.real for v in next(iter(data.values()))]
    if len(x) < 2 or any(b <= a for a, b in zip(x, x[1:])):
        raise ValueError("Missing or unordered waveform samples.")
    if analysis == "ac":
        if kind == "Differential CTLE":
            resp = [
                (p - n) / (ip - im)
                for p, n, ip, im in zip(
                    *(data[f"v({n})"] for n in ["op", "on", "ip", "im"])
                )
            ]
        elif kind == "Op-Amp":
            resp = [-v / g for v, g in zip(data["v(out)"], data["v(fb_probe)"])]
        else:
            resp = data["v(out)"]
        gain = [20 * math.log10(abs(v)) for v in resp]
        phase = []
        for v in resp:
            angle = math.degrees(cmath.phase(v))
            if phase:
                angle += 360 * round((phase[-1] - angle) / 360)
            phase.append(angle)
        group(
            "AC magnitude",
            x,
            {"Transfer magnitude": gain},
            "Frequency (Hz)",
            "Gain (dB)",
        )
        group(
            "AC phase",
            x,
            {"Transfer phase": phase},
            "Frequency (Hz)",
            "Phase (degrees)",
        )
        metrics["low_frequency_gain_dB"] = gain[0]
        logx = list(map(math.log, x))
        peak = gain.index(max(gain))
        cut = crossings(
            logx[peak:], gain[peak:], gain[peak] - 10 * math.log10(2), False
        )
        if cut:
            metrics["bandwidth_Hz"] = math.exp(cut[0])
        if kind == RC:
            dev = {d["id"]: d for d in graph["devices"]}
            tau = number(dev["R1"]["value"]) * number(dev["C1"]["value"])
            metrics.update(
                theoretical_time_constant_s=tau,
                theoretical_cutoff_Hz=1 / (2 * math.pi * tau),
                attenuation_at_stop_dB=gain[0] - gain[-1],
            )
            if cut:
                metrics.update(
                    cutoff_Hz=metrics["bandwidth_Hz"],
                    gain_at_cutoff_dB=interp(logx, gain, cut[0]),
                )
                metrics["cutoff_error_percent"] = 100 * (
                    metrics["cutoff_Hz"] / metrics["theoretical_cutoff_Hz"] - 1
                )
        elif kind == "Op-Amp":
            unity = crossings(logx, gain, 0, False)
            if unity:
                metrics.update(
                    unity_gain_bandwidth_Hz=math.exp(unity[0]),
                    phase_margin_deg=180 + interp(logx, phase, unity[0]),
                )
            cross = crossings(logx, phase, -180, False)
            if cross:
                metrics["gain_margin_dB"] = -interp(logx, gain, cross[0])
        elif kind == "Differential CTLE":
            metrics.update(
                peaking_gain_dB=gain[peak] - gain[0],
                peaking_frequency_Hz=x[peak],
                high_frequency_gain_dB=gain[-1],
            )
    elif analysis == "dc" and kind == "Op-Amp":
        output = data["v(out)"]
        metrics.update(
            dc_sweep_min_V=min(output),
            dc_sweep_max_V=max(output),
            dc_sweep_output_swing_V=max(output) - min(output),
        )
        group(
            "DC transfer",
            x,
            {"v(out)": output},
            "Input voltage (V)",
            "Output voltage (V)",
        )
    elif analysis == "tran":
        signals = {
            k: v for k, v in data.items() if k.startswith("v(") and k != "v(vdd)"
        }
        if kind == "Ring Oscillator":
            metrics, warnings = ring_metrics(
                data,
                spec,
                cfg.startup_s
                if cfg.startup_s is not None
                else spec.get("measurement_start_s", 2e-9),
            )
        elif kind == "Differential CTLE":
            signals["v(op,on)"] = [p - n for p, n in zip(data["v(op)"], data["v(on)"])]
        elif "v(out)" in data:
            y = data["v(out)"]
            metrics.update(
                response_swing_V=max(y) - min(y),
                peak_slew_V_per_s=max(
                    abs((v - u) / (b - a)) for a, b, u, v in zip(x, x[1:], y, y[1:])
                ),
            )
            if kind == RC:
                crossing = crossings(x, y, 1 - math.exp(-1))
                if crossing:
                    metrics["step_time_constant_s"] = crossing[0]
            if kind == "Op-Amp" and "v(in)" in data:
                inp = data["v(in)"]
                edge = next((i for i, v in enumerate(inp) if v != inp[0]), None)
                if edge and max(inp) > min(inp):
                    stop = next(
                        (i for i in range(edge + 1, len(x)) if inp[i] < inp[i - 1]),
                        len(x),
                    )
                    target = max(inp[:stop])
                    outside = [
                        i
                        for i in range(edge, stop)
                        if abs(y[i] - target) > 0.02 * abs(target - inp[0])
                    ]
                    if outside and outside[-1] + 1 < stop:
                        metrics["settling_2_percent_s"] = (
                            x[outside[-1] + 1] - x[edge - 1]
                        )
        group("Transient voltages", x, signals, "Time (s)", "Voltage (V)")
    else:
        group(
            analysis.upper(),
            x,
            {
                k: v
                for k, v in list(data.items())[1:]
                if k.startswith("i(") or analysis == "noise"
            },
            "Frequency (Hz)" if analysis == "noise" else "Sweep voltage (V)",
            "Noise density" if analysis == "noise" else "Current (A)",
        )
    return metrics, warnings, groups, {}


def verify(spec, metrics, run_id):
    rows = []

    def check(name, key, op, target, unit, tolerance=None):
        value = metrics.get(key)
        operators = {
            "<": operator.lt,
            ">": operator.gt,
            ">=": operator.ge,
            "<=": operator.le,
            "=": lambda a, b: (
                abs(a - b) <= (abs(b) * tolerance / 100 if tolerance is not None else 0)
            ),
            "between": lambda a, b: b[0] <= a <= b[1],
        }
        status = (
            "NOT_MEASURED"
            if value is None
            else "PASS"
            if operators[op](value, target)
            else "FAIL"
        )
        rows.append(
            dict(
                parameter=name,
                metric=key,
                operator=op,
                tolerance_percent=tolerance,
                target=target,
                unit=unit,
                measured=value,
                status=status,
                simulation_id=run_id,
                explanation="Measurement unavailable for this run."
                if value is None
                else f"{value:g} {unit} compared with {target} ({op}).",
            )
        )

    if "frequency_Hz_max" in spec and "frequency_Hz" in spec:
        check(
            "Oscillation frequency",
            "frequency_Hz",
            "between",
            [spec["frequency_Hz"], spec["frequency_Hz_max"]],
            "Hz",
        )
    for test, key in [("ic04-02", "minimum_V"), ("ic04-03", "maximum_V")]:
        lim = spec.get(test + "_limit")
        if lim:
            check(test.upper(), key, lim["operator"], lim["volts"], "V")
    match = re.search(
        r"at least (\d+) full periods", " ".join(spec.get("constraints", [])), re.I
    )
    if match:
        check("Complete periods", "full_periods", ">=", int(match[1]), "cycles")
    targets = {
        "gain_dB": ("low_frequency_gain_dB", "dB"),
        "phase_margin_deg": ("phase_margin_deg", "deg"),
        "power_W": ("power_W" if "power_W" in metrics else "quiescent_power_W", "W"),
        "bandwidth_Hz": ("bandwidth_Hz", "Hz"),
        "frequency_Hz": ("frequency_Hz", "Hz"),
    }
    for key, (metric, unit) in targets.items():
        if key not in spec or (key == "frequency_Hz" and key + "_max" in spec):
            continue
        entry = spec.get("parameters", {}).get(key, {})
        if entry.get("source", "user") != "user":
            continue
        metric = entry.get("metric", metric)
        snippet = str(entry.get("original", ""))
        context = " ".join(spec.get("constraints", []))
        pos = context.lower().find(snippet.lower()) if snippet else -1
        prefix = context[max(0, pos - 65) : pos].lower() if pos >= 0 else ""
        prefix = re.split(r"[.;\n]", prefix)[-1]
        if key == "bandwidth_Hz" and re.search(r"unity.gain|gbw", prefix):
            metric = "unity_gain_bandwidth_Hz"
        if key + "_max" in spec:
            check(key, metric, "between", [spec[key], spec[key + "_max"]], unit)
        else:
            comparison = next(
                (
                    op
                    for pattern, op in [
                        (r"at least|minimum|>=|≥", ">="),
                        (r"at most|maximum|<=|≤", "<="),
                        (r"greater than|above|>", ">"),
                        (r"less than|below|<", "<"),
                    ]
                    if re.search(pattern, prefix)
                ),
                "=",
            )
            check(
                key,
                metric,
                entry.get("operator", comparison),
                spec[key],
                unit,
                entry.get("tolerance_percent"),
            )
    # Reference test IDs alone do not establish numeric acceptance limits.
    test_metrics = {
        "ic04-01": "full_periods",
        "ic04-02": "minimum_V",
        "ic04-03": "maximum_V",
        "ic04-04": "frequency_Hz",
    }
    for test in dict.fromkeys(spec.get("tests", [])):
        match = next(
            (
                r
                for r in rows
                if spec.get("circuit_type") == "Ring Oscillator"
                and r["metric"] == test_metrics.get(test)
            ),
            None,
        )
        if match:
            match["test_id"] = test.upper()
        else:
            mismatch = bool(
                spec.get("reference")
                and test.split("-")[0].lower() != spec["reference"].lower()
            )
            rows.append(
                dict(
                    parameter=test.upper(),
                    metric=None,
                    operator=None,
                    target=None,
                    unit=None,
                    measured=None,
                    tolerance_percent=None,
                    status="NOT_APPLICABLE" if mismatch else "NOT_MEASURED",
                    simulation_id=run_id,
                    explanation="Check refers to a different circuit reference."
                    if mismatch
                    else "No supported acceptance measurement is defined for this requested check.",
                )
            )
    return rows
