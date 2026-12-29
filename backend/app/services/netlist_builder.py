from app.schemas.schematic import SchematicComponent, SchematicDocument


def _format_component_line(comp: SchematicComponent) -> str:
    pin_map = {p.name: (p.net_id or "UNCONNECTED") for p in comp.pins}

    if comp.component_type in ("nmos", "pmos"):
        d = pin_map.get("D", "UNCONNECTED")
        g = pin_map.get("G", "UNCONNECTED")
        s = pin_map.get("S", "UNCONNECTED")
        b = pin_map.get("B", "UNCONNECTED")
        model = comp.model_name or f"{{MODEL_{comp.component_type.upper()}}}"
        w = comp.parameters.get("W", f"{{W_{comp.ref_des}}}")
        l = comp.parameters.get("L", f"{{L_{comp.ref_des}}}")
        return f"{comp.ref_des} {d} {g} {s} {b} {model} W={w} L={l}"

    if comp.component_type == "resistor":
        a = pin_map.get("A", "UNCONNECTED")
        b = pin_map.get("B", "UNCONNECTED")
        val = comp.parameters.get("R", f"{{R_{comp.ref_des}}}")
        return f"{comp.ref_des} {a} {b} {val}"

    if comp.component_type == "capacitor":
        a = pin_map.get("A", "UNCONNECTED")
        b = pin_map.get("B", "UNCONNECTED")
        val = comp.parameters.get("C", f"{{C_{comp.ref_des}}}")
        return f"{comp.ref_des} {a} {b} {val}"

    if comp.component_type == "inductor":
        a = pin_map.get("A", "UNCONNECTED")
        b = pin_map.get("B", "UNCONNECTED")
        val = comp.parameters.get("L", f"{{L_{comp.ref_des}}}")
        return f"{comp.ref_des} {a} {b} {val}"

    if comp.component_type == "subcell_instance":
        nets = " ".join(p.net_id or "UNCONNECTED" for p in comp.pins)
        cell = comp.model_name or "UNKNOWN_SUBCKT"
        return f"{comp.ref_des} {nets} {cell}"

    nets = " ".join(p.net_id or "UNCONNECTED" for p in comp.pins)
    return f"* {comp.ref_des} ({comp.component_type}) {nets}"


def build_spice_netlist(doc: SchematicDocument) -> tuple[str, bool, list[str]]:
    """Build a deterministic SPICE netlist from a persisted SchematicDocument."""
    warnings: list[str] = []
    lines: list[str] = [
        f"* Circuit Lab SPICE Netlist — {doc.architecture_reference}",
        f"* Schematic ID: {doc.schematic_id} | Revision: {doc.revision}",
    ]

    if doc.unresolved_parameters:
        lines.append("* WARNING: Unresolved parameters present; supply before simulation.")
        for u in doc.unresolved_parameters:
            msg = f"{u.ref_des}.{u.parameter_name}: {u.reason}"
            warnings.append(msg)
            lines.append(f"*   - {msg}")

    lines.append("")

    for cell in doc.cells:
        port_list = " ".join(p.name for p in cell.ports)
        lines.append(f".SUBCKT {cell.name} {port_list}")
        for comp in cell.components:
            lines.append(f"  {_format_component_line(comp)}")
        lines.append(f".ENDS {cell.name}")
        lines.append("")

    top_ports = " ".join(p.name for p in doc.ports)
    top_name = doc.architecture_reference.replace(" ", "_")
    lines.append(f".SUBCKT {top_name} {top_ports}")
    for comp in doc.components:
        lines.append(f"  {_format_component_line(comp)}")
    lines.append(f".ENDS {top_name}")

    exportable = bool(doc.validation and doc.validation.valid)
    return "\n".join(lines), exportable, warnings
