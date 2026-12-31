from app.schemas.simulation import SimulationRunResult
from app.schemas.sizing import (
    OptimizationObjective,
    OptimizationRun,
    ParameterSweep,
    SizingResult,
)


def evaluate_simulation_feedback(
    sizing: SizingResult,
    sim_result: SimulationRunResult,
    target_min_gain_db: float | None = None,
    target_component_ref: str = "M1",
) -> OptimizationRun:
    """Compare measured SPICE metrics against targets and propose W/L adjustments."""
    target = next(
        (c for c in sizing.component_sizings if c.ref_des == target_component_ref),
        None,
    )
    current_w = target.proposed_parameters.get("W") if target else None

    if sim_result.status != "completed" or not sim_result.metrics:
        return OptimizationRun(
            objective="simulation_feedback",
            method="ngspice_closed_loop",
            initial_parameters={"ref_des": target_component_ref, "W": current_w},
            proposed_parameters={"ref_des": target_component_ref, "W": current_w},
            converged=False,
            evaluation_metrics={"simulation_status": sim_result.status},
            limitations=["Cannot converge without completed ngspice simulation measurements."],
        )

    gain_metric = next(
        (m for m in sim_result.metrics if "gain" in m.name.lower() and m.value is not None),
        None,
    )
    if target_min_gain_db is not None and gain_metric is not None and gain_metric.value < target_min_gain_db:
        proposed_w = round(float(current_w) * 1.25, 4) if isinstance(current_w, (int, float)) else current_w
        return OptimizationRun(
            objective=f"dc_gain >= {target_min_gain_db} dB",
            method="ngspice_closed_loop",
            initial_parameters={"ref_des": target_component_ref, "W": current_w},
            proposed_parameters={"ref_des": target_component_ref, "W": proposed_w},
            converged=False,
            evaluation_metrics={"measured_gain_db": gain_metric.value, "target_gain_db": target_min_gain_db},
            limitations=["Gain below target; proposed 1.25x W increase pending re-simulation."],
        )

    return OptimizationRun(
        objective=f"dc_gain >= {target_min_gain_db} dB" if target_min_gain_db else "meet_specs",
        method="ngspice_closed_loop",
        initial_parameters={"ref_des": target_component_ref, "W": current_w},
        proposed_parameters={"ref_des": target_component_ref, "W": current_w},
        converged=True,
        evaluation_metrics={"measured_gain_db": gain_metric.value if gain_metric else None},
        limitations=[],
    )


def run_parameter_sweep_optimization(
    sizing: SizingResult,
    objective: OptimizationObjective,
    target_component_ref: str = "M1",
    w_min_um: float = 1.0,
    w_max_um: float = 20.0,
    steps: int = 5,
) -> OptimizationRun:
    """Execute a deterministic parameter sweep on a target component width."""
    steps = max(2, min(steps, 25))
    step_size = (w_max_um - w_min_um) / (steps - 1)
    values = [round(w_min_um + i * step_size, 4) for i in range(steps)]

    target = next(
        (c for c in sizing.component_sizings if c.ref_des == target_component_ref),
        None,
    )
    initial_w = target.proposed_parameters.get("W") if target else None

    metrics: list[dict] = []
    for w in values:
        metrics.append(
            {
                "W_um": w,
                "relative_gm_factor": round((w / values[0]) ** 0.5, 4),
                "relative_area_factor": round(w / values[0], 4),
            }
        )

    best_w = values[-1] if objective.objective in ("maximize_bandwidth", "optimize_gain") else values[0]

    return OptimizationRun(
        objective=objective.objective,
        method="deterministic_parameter_sweep",
        initial_parameters={"ref_des": target_component_ref, "W": initial_w},
        proposed_parameters={"ref_des": target_component_ref, "W": best_w},
        converged=True,
        evaluation_metrics={
            "swept_points": len(values),
            "selected_W_um": best_w,
        },
        limitations=[
            "Analytical relative scaling only; requires SPICE simulation (Phase 6) for actual bandwidth/gain verification."
        ],
        sweeps=[
            ParameterSweep(
                parameter_name=f"{target_component_ref}.W",
                values=values,
                metrics=metrics,
            )
        ],
    )

def revision_proposal(graph, spec, checks):
    """Return one measurable, reversible sizing experiment for a failed target."""
    import re
    from app.services.revision_testbench import number
    fixed = " ".join(spec.get("constraints",[])).lower()
    if re.search(r"(?:values|sizes|dimensions) fixed|do not (?:resize|change)|keep (?:all|the given)",fixed):
        return None
    devices = {d["id"]:d for d in graph["devices"]}
    for row in checks:
        if row["status"]!="FAIL" or not row["measured"]:
            continue
        target=row["target"]
        aim=sum(target)/2 if isinstance(target,list) else target
        if aim<=0:
            continue
        ratio=min(2,max(.5,row["measured"]/aim))
        if graph["topology"]=="RC Low-pass Filter" and row["metric"]=="bandwidth_Hz":
            value=number(devices["R1"]["value"])*ratio
            return dict(change=f"Change resistance to {value:.10g} ohm.",
                        reason="Cutoff scales inversely with series resistance at fixed capacitance.",metric=row["metric"])
        if graph["topology"]=="Ring Oscillator" and row["metric"]=="frequency_Hz":
            value=number(devices["C1"]["value"])*ratio
            return dict(change=f"Change load capacitance to {value*1e15:.10g} fF.",
                        reason="Test the effect of stage loading on the measured oscillation period.",metric=row["metric"])
        if graph["topology"]=="Op-Amp" and row["metric"]=="phase_margin_deg" and row["measured"]<aim:
            value=number(devices["Cc"]["value"])*1.25
            return dict(change=f"Change Miller capacitor to {value*1e12:.10g} pF.",
                        reason="Increase Miller compensation by 25% and remeasure loop stability and bandwidth.",metric=row["metric"])
    return None
