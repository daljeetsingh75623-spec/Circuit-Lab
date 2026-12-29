from app.schemas.sizing import (
    OptimizationObjective,
    OptimizationRun,
    ParameterSweep,
    SizingResult,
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
