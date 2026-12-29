from app.schemas.schematic import (
    SchematicDocument,
    SchematicValidationResult,
    UnresolvedParameter,
)


def validate_schematic(doc: SchematicDocument) -> SchematicValidationResult:
    """Run deterministic electrical rule checks (ERC) on a schematic document."""
    errors: list[str] = []
    warnings: list[str] = []
    unresolved: list[UnresolvedParameter] = []

    comp_ids: set[str] = set()
    ref_des_set: set[str] = set()
    net_ids: set[str] = {n.id for n in doc.nets}

    if len(net_ids) != len(doc.nets):
        errors.append("Duplicate net IDs detected in schematic.")

    has_supply = any(n.is_supply or n.name.upper() == "VDD" for n in doc.nets)
    has_ground = any(n.is_ground or n.name.upper() in ("VSS", "GND") for n in doc.nets)
    if not has_supply:
        errors.append("Missing supply net (VDD) in schematic.")
    if not has_ground:
        errors.append("Missing ground net (VSS/GND) in schematic.")

    verified_connections = 0

    for comp in doc.components:
        if comp.id in comp_ids:
            errors.append(f"Duplicate component ID '{comp.id}'.")
        comp_ids.add(comp.id)

        if comp.ref_des in ref_des_set:
            errors.append(f"Duplicate reference designator '{comp.ref_des}'.")
        ref_des_set.add(comp.ref_des)

        pin_names = {p.name for p in comp.pins}
        if comp.component_type in ("nmos", "pmos"):
            missing_terms = {"D", "G", "S", "B"} - pin_names
            if missing_terms:
                errors.append(
                    f"MOSFET '{comp.ref_des}' is missing required terminals: {', '.join(sorted(missing_terms))}."
                )
            if not comp.model_name:
                unresolved.append(
                    UnresolvedParameter(
                        component_id=comp.id,
                        ref_des=comp.ref_des,
                        parameter_name="model_name",
                        reason="Unresolved PDK device model.",
                    )
                )
                warnings.append(f"MOSFET '{comp.ref_des}' has unresolved PDK model.")

        for pin in comp.pins:
            if not pin.net_id:
                errors.append(f"Floating pin '{comp.ref_des}.{pin.name}' is not connected to any net.")
            elif pin.net_id not in net_ids:
                errors.append(
                    f"Pin '{comp.ref_des}.{pin.name}' references undefined net '{pin.net_id}'."
                )
            else:
                verified_connections += 1

        for k, v in comp.parameters.items():
            if isinstance(v, str) and v.startswith("{") and v.endswith("}"):
                unresolved.append(
                    UnresolvedParameter(
                        component_id=comp.id,
                        ref_des=comp.ref_des,
                        parameter_name=k,
                        reason=f"Parameter '{k}' is unsized.",
                    )
                )

    return SchematicValidationResult(
        valid=len(errors) == 0,
        erc_executed=True,
        errors=errors,
        warnings=warnings,
        unresolved_parameters=unresolved,
        verified_connections=verified_connections,
    )
