import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.schemas.pdk import MosfetModelSpec, PDKDeviceLibrary
from app.schemas.requirements import RequirementsAnalysisResult
from app.schemas.schematic import SchematicComponent, SchematicDocument
from app.schemas.sizing import (
    ComponentSizing,
    DeviceOperatingPoint,
    SizingAssumption,
    SizingResult,
    SizingValidationResult,
    UnresolvedSizingParameter,
)
from app.services.capacitor_sizing import size_capacitor
from app.services.pdk_device_library import load_pdk_device_library
from app.services.resistor_sizing import size_resistor


def _size_mosfet(
    comp: SchematicComponent,
    pdk_lib: Optional[PDKDeviceLibrary],
    target_id_ua: Optional[float],
    target_vov_v: Optional[float],
) -> tuple[ComponentSizing, list[UnresolvedSizingParameter]]:
    model_spec: Optional[MosfetModelSpec] = None
    if pdk_lib is not None:
        model_spec = pdk_lib.pmos if comp.component_type == "pmos" else pdk_lib.nmos

    if (
        model_spec is None
        or model_spec.mu_cox_ua_v2 is None
        or target_id_ua is None
        or target_id_ua <= 0
        or target_vov_v is None
        or target_vov_v <= 0
    ):
        missing_inputs: list[str] = []
        if model_spec is None or model_spec.mu_cox_ua_v2 is None:
            missing_inputs.append("authoritative_pdk_mu_cox")
        if target_id_ua is None or target_id_ua <= 0:
            missing_inputs.append("target_id_ua")
        if target_vov_v is None or target_vov_v <= 0:
            missing_inputs.append("target_vov_v")

        unresolved = [
            UnresolvedSizingParameter(
                component_id=comp.id,
                ref_des=comp.ref_des,
                parameter_name="W/L",
                reason="Insufficient PDK process parameters or operating-point targets.",
                required_inputs=missing_inputs,
            )
        ]
        return (
            ComponentSizing(
                component_id=comp.id,
                ref_des=comp.ref_des,
                component_type=comp.component_type,
                original_parameters=dict(comp.parameters),
                proposed_parameters=dict(comp.parameters),
                units={"W": "um", "L": "um"},
                calculation_method="square_law_Id=0.5*mu*Cox*(W/L)*Vov^2",
                input_source="missing_inputs",
                pdk_validation_status="unresolved",
                explanation="Requires authoritative PDK mu*Cox, target Id, and Vov to compute W/L.",
                unresolved_constraints=missing_inputs,
            ),
            unresolved,
        )

    # First-order long-channel saturation approximation: Id = 0.5 * muCox * (W/L) * Vov^2
    w_over_l = (2.0 * target_id_ua) / (model_spec.mu_cox_ua_v2 * (target_vov_v ** 2))
    l_um = round(model_spec.min_l_um, 4)
    w_um = round(w_over_l * l_um, 4)

    status = "pdk_validated"
    violations: list[str] = []
    if w_um < model_spec.min_w_um or w_um > model_spec.max_w_um:
        status = "constraint_violation"
        violations.append(
            f"W={w_um} um outside PDK range [{model_spec.min_w_um}, {model_spec.max_w_um}] um."
        )

    op = DeviceOperatingPoint(
        vgs_v=(
            round(abs(model_spec.vth_v) + target_vov_v, 4)
            if model_spec.vth_v is not None
            else None
        ),
        vov_v=target_vov_v,
        id_ua=target_id_ua,
        region="saturation",
    )

    return (
        ComponentSizing(
            component_id=comp.id,
            ref_des=comp.ref_des,
            component_type=comp.component_type,
            original_parameters=dict(comp.parameters),
            proposed_parameters={"W": w_um, "L": l_um},
            units={"W": "um", "L": "um"},
            calculation_method="square_law_Id=0.5*mu*Cox*(W/L)*Vov^2",
            input_source=f"{pdk_lib.source}:{pdk_lib.version}",
            pdk_validation_status=status,
            explanation=f"Computed W/L={w_over_l:.2f} using square-law saturation model (L={l_um} um, W={w_um} um).",
            unresolved_constraints=violations,
            operating_point=op,
        ),
        [],
    )


def generate_sizing(
    design_id: str,
    schematic: SchematicDocument,
    reqs: RequirementsAnalysisResult,
    pdk_metadata: Optional[dict[str, Any]] = None,
    target_tail_current_ua: Optional[float] = None,
    target_vov_v: Optional[float] = None,
) -> SizingResult:
    """Generate deterministic component sizing proposals for an approved schematic."""
    pdk_lib = load_pdk_device_library(reqs.pdk_name, pdk_metadata)
    component_sizings: list[ComponentSizing] = []
    unresolved_all: list[UnresolvedSizingParameter] = []
    errors: list[str] = []
    warnings: list[str] = []

    if pdk_lib is None:
        warnings.append(
            f"No authoritative PDK device library loaded for '{reqs.pdk_name or 'unspecified'}'; sizing remains unverified/unresolved."
        )

    branch_current_ua = (
        target_tail_current_ua / 2.0 if target_tail_current_ua else None
    )

    for comp in schematic.components:
        if comp.component_type in ("nmos", "pmos"):
            id_ua = (
                target_tail_current_ua
                if "TAIL" in comp.ref_des.upper()
                else branch_current_ua
            )
            cs, unres = _size_mosfet(comp, pdk_lib, id_ua, target_vov_v)
            component_sizings.append(cs)
            unresolved_all.extend(unres)
            if cs.pdk_validation_status == "constraint_violation":
                errors.extend(cs.unresolved_constraints)

        elif comp.component_type == "resistor":
            cs, unres = size_resistor(
                comp,
                target_current_ua=branch_current_ua,
                voltage_drop_v=None,
                pdk_constraint=pdk_lib.resistor if pdk_lib else None,
            )
            component_sizings.append(cs)
            unresolved_all.extend(unres)

        elif comp.component_type == "capacitor":
            cs, unres = size_capacitor(
                comp,
                resistance_ohm=None,
                target_freq_hz=None,
                pdk_constraint=pdk_lib.capacitor if pdk_lib else None,
            )
            component_sizings.append(cs)
            unresolved_all.extend(unres)

    assumptions = [
        SizingAssumption(
            id="asm_square_law",
            description="MOSFET sizing uses first-order long-channel square-law saturation model: Id = 0.5 * mu * Cox * (W/L) * Vov^2.",
            limitation="Inaccurate for short-channel technologies (e.g. 45nm) due to velocity saturation and DIBL; must be verified with SPICE simulation.",
        )
    ]

    bias_currents = {
        "tail_current_ua": target_tail_current_ua,
        "branch_current_ua": branch_current_ua,
        "status": "calculated" if target_tail_current_ua else "unresolved",
    }

    return SizingResult(
        sizing_id=str(uuid.uuid4()),
        design_id=design_id,
        schematic_id=schematic.schematic_id,
        revision=1,
        status="generated",
        component_sizings=component_sizings,
        bias_currents=bias_currents,
        assumptions=assumptions,
        unresolved_parameters=unresolved_all,
        optimization_runs=[],
        validation=SizingValidationResult(
            valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
        ),
        pdk_source=pdk_lib.source if pdk_lib else "none",
        pdk_authoritative=bool(pdk_lib and pdk_lib.authoritative),
        created_at=datetime.now(timezone.utc),
    )
