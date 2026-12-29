from typing import Optional

from app.schemas.pdk import PassiveConstraint
from app.schemas.schematic import SchematicComponent
from app.schemas.sizing import ComponentSizing, UnresolvedSizingParameter


def size_resistor(
    comp: SchematicComponent,
    target_current_ua: Optional[float],
    voltage_drop_v: Optional[float],
    pdk_constraint: Optional[PassiveConstraint] = None,
) -> tuple[ComponentSizing, list[UnresolvedSizingParameter]]:
    """Deterministically size a resistor from current and voltage drop, or mark unresolved."""
    if target_current_ua is None or target_current_ua <= 0 or voltage_drop_v is None:
        unresolved = [
            UnresolvedSizingParameter(
                component_id=comp.id,
                ref_des=comp.ref_des,
                parameter_name="R",
                reason="Target branch current and/or voltage drop not specified.",
                required_inputs=["target_current_ua", "voltage_drop_v"],
            )
        ]
        return (
            ComponentSizing(
                component_id=comp.id,
                ref_des=comp.ref_des,
                component_type=comp.component_type,
                original_parameters=dict(comp.parameters),
                proposed_parameters=dict(comp.parameters),
                units={"R": "ohm"},
                calculation_method="ohms_law_R=V/I",
                input_source="missing_inputs",
                pdk_validation_status="unresolved",
                explanation="R = V_drop / I_branch; cannot compute without branch current and voltage drop.",
                unresolved_constraints=["Missing target_current_ua or voltage_drop_v"],
            ),
            unresolved,
        )

    r_ohm = round(voltage_drop_v / (target_current_ua * 1e-6), 2)
    status = "calculated"
    violations: list[str] = []
    if pdk_constraint is not None:
        if r_ohm < pdk_constraint.min_value or r_ohm > pdk_constraint.max_value:
            status = "constraint_violation"
            violations.append(
                f"R={r_ohm} ohm outside PDK range [{pdk_constraint.min_value}, {pdk_constraint.max_value}] {pdk_constraint.unit}."
            )
        else:
            status = "pdk_validated"

    return (
        ComponentSizing(
            component_id=comp.id,
            ref_des=comp.ref_des,
            component_type=comp.component_type,
            original_parameters=dict(comp.parameters),
            proposed_parameters={"R": r_ohm},
            units={"R": "ohm"},
            calculation_method="ohms_law_R=V/I",
            input_source="user_or_design_specs",
            pdk_validation_status=status,
            explanation=f"Calculated R = {voltage_drop_v} V / {target_current_ua} uA = {r_ohm} ohm.",
            unresolved_constraints=violations,
        ),
        [],
    )
