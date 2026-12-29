import math
from typing import Optional

from app.schemas.pdk import PassiveConstraint
from app.schemas.schematic import SchematicComponent
from app.schemas.sizing import ComponentSizing, UnresolvedSizingParameter


def size_capacitor(
    comp: SchematicComponent,
    resistance_ohm: Optional[float],
    target_freq_hz: Optional[float],
    pdk_constraint: Optional[PassiveConstraint] = None,
) -> tuple[ComponentSizing, list[UnresolvedSizingParameter]]:
    """Deterministically size a capacitor from RC time constant, or mark unresolved."""
    if resistance_ohm is None or resistance_ohm <= 0 or target_freq_hz is None or target_freq_hz <= 0:
        unresolved = [
            UnresolvedSizingParameter(
                component_id=comp.id,
                ref_des=comp.ref_des,
                parameter_name="C",
                reason="Target pole/zero frequency or paired resistance not specified.",
                required_inputs=["resistance_ohm", "target_freq_hz"],
            )
        ]
        return (
            ComponentSizing(
                component_id=comp.id,
                ref_des=comp.ref_des,
                component_type=comp.component_type,
                original_parameters=dict(comp.parameters),
                proposed_parameters=dict(comp.parameters),
                units={"C": "fF"},
                calculation_method="rc_time_constant_C=1/(2*pi*R*f)",
                input_source="missing_inputs",
                pdk_validation_status="unresolved",
                explanation="C = 1 / (2 * pi * R * f); cannot compute without R and target frequency.",
                unresolved_constraints=["Missing resistance_ohm or target_freq_hz"],
            ),
            unresolved,
        )

    c_farad = 1.0 / (2.0 * math.pi * resistance_ohm * target_freq_hz)
    c_ff = round(c_farad * 1e15, 3)
    status = "calculated"
    violations: list[str] = []
    if pdk_constraint is not None:
        if c_ff < pdk_constraint.min_value or c_ff > pdk_constraint.max_value:
            status = "constraint_violation"
            violations.append(
                f"C={c_ff} fF outside PDK range [{pdk_constraint.min_value}, {pdk_constraint.max_value}] {pdk_constraint.unit}."
            )
        else:
            status = "pdk_validated"

    return (
        ComponentSizing(
            component_id=comp.id,
            ref_des=comp.ref_des,
            component_type=comp.component_type,
            original_parameters=dict(comp.parameters),
            proposed_parameters={"C": c_ff},
            units={"C": "fF"},
            calculation_method="rc_time_constant_C=1/(2*pi*R*f)",
            input_source="user_or_design_specs",
            pdk_validation_status=status,
            explanation=f"Calculated C = 1 / (2*pi*{resistance_ohm}*{target_freq_hz}) = {c_ff} fF.",
            unresolved_constraints=violations,
        ),
        [],
    )
