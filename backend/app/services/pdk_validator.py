import re
from dataclasses import dataclass
from typing import Any, Optional

from app.schemas.requirements import PDKValidationResult


@dataclass(frozen=True)
class PDKMetadata:
    """Reference metadata for process design kits."""

    name: str
    process_node: str
    nominal_vdd_v: float
    io_vdd_v: Optional[float]
    supported_devices: tuple[str, ...]
    source: str = "example_catalog"
    version: str = "example-0.1"
    authoritative: bool = False


# Non-authoritative example catalog for reference only.
EXAMPLE_PDK_CATALOG: dict[str, PDKMetadata] = {
    "gpdk045": PDKMetadata(
        name="gpdk045",
        process_node="45nm",
        nominal_vdd_v=1.1,
        io_vdd_v=1.8,
        supported_devices=("nmos1v", "pmos1v", "nmos2v", "pmos2v"),
    ),
    "sky130": PDKMetadata(
        name="sky130",
        process_node="130nm",
        nominal_vdd_v=1.8,
        io_vdd_v=3.3,
        supported_devices=("sky130_fd_pr__nfet_01v8", "sky130_fd_pr__pfet_01v8"),
    ),
    "gf180mcu": PDKMetadata(
        name="gf180mcu",
        process_node="180nm",
        nominal_vdd_v=3.3,
        io_vdd_v=5.0,
        supported_devices=("nfet_03v3", "pfet_03v3", "nfet_05v0", "pfet_05v0"),
    ),
    "tsmc65": PDKMetadata(
        name="tsmc65",
        process_node="65nm",
        nominal_vdd_v=1.2,
        io_vdd_v=2.5,
        supported_devices=("nch", "pch", "nch_25", "pch_25"),
    ),
}


def _extract_voltages(text: str) -> list[float]:
    matches = re.findall(r"(\d+(?:\.\d+)?)\s*v\b", text.lower())
    return sorted({float(m) for m in matches})


def validate_pdk_compatibility(
    pdk_name: Optional[str],
    process_node: Optional[str],
    supply_voltage: Optional[str],
    raw_prompt: str,
    pdk_metadata: Optional[dict[str, Any]] = None,
) -> PDKValidationResult:
    """Validate PDK metadata and voltage/I-O compatibility without assuming unverified limits."""
    warnings: list[str] = []
    confirmed_incompatibilities: list[str] = []
    questions: list[str] = []
    normalized_pdk = pdk_name.lower().strip() if pdk_name else None

    meta: Optional[PDKMetadata] = None
    if pdk_metadata:
        meta = PDKMetadata(
            name=str(pdk_metadata.get("name", pdk_name or "custom")),
            process_node=str(pdk_metadata.get("process_node", process_node or "")),
            nominal_vdd_v=float(pdk_metadata["nominal_vdd_v"]),
            io_vdd_v=(
                float(pdk_metadata["io_vdd_v"])
                if pdk_metadata.get("io_vdd_v") is not None
                else None
            ),
            supported_devices=tuple(pdk_metadata.get("supported_devices", ())),
            source=str(pdk_metadata.get("source", "user_supplied")),
            version=str(pdk_metadata.get("version", "1.0")),
            authoritative=True,
        )
    elif normalized_pdk:
        meta = EXAMPLE_PDK_CATALOG.get(normalized_pdk)

    if not normalized_pdk and meta is None:
        questions.append(
            "Target PDK is not specified. Which PDK should be used for device models and DRC/LVS?"
        )
        return PDKValidationResult(
            pdk_name=pdk_name,
            process_node=process_node,
            is_known_pdk=False,
            validation_status="not_verified",
            metadata_source="none",
            compatible=None,
            warnings=warnings,
            confirmed_incompatibilities=confirmed_incompatibilities,
            questions=questions,
        )

    if meta is None:
        warnings.append(
            f"PDK '{pdk_name}' has no loaded metadata; compatibility is not verified."
        )
        questions.append(
            f"Confirm available transistor models, nominal VDD, and I/O voltage limits for '{pdk_name}'."
        )
        return PDKValidationResult(
            pdk_name=pdk_name,
            process_node=process_node,
            is_known_pdk=False,
            validation_status="not_verified",
            metadata_source="none",
            compatible=None,
            warnings=warnings,
            confirmed_incompatibilities=confirmed_incompatibilities,
            questions=questions,
        )

    resolved_node = process_node or meta.process_node or None
    if process_node and meta.process_node and process_node.lower() != meta.process_node.lower():
        warnings.append(
            f"Specified process node '{process_node}' differs from '{meta.name}' ({meta.process_node})."
        )

    voltages = _extract_voltages(f"{supply_voltage or ''} {raw_prompt}")
    has_io_mention = bool(re.search(r"\bi/?o\b", raw_prompt, re.IGNORECASE))

    for v in voltages:
        if meta.io_vdd_v is not None and v > meta.io_vdd_v:
            if meta.authoritative:
                confirmed_incompatibilities.append(
                    f"Requested voltage {v:g} V exceeds {meta.name} verified I/O limit ({meta.io_vdd_v} V)."
                )
            else:
                warnings.append(
                    f"Requested voltage {v:g} V exceeds {meta.name} example catalog I/O reference ({meta.io_vdd_v} V); not verified against authoritative PDK."
                )
                questions.append(
                    f"{v:g}V I/O compatibility with {meta.name} requires PDK validation."
                )
        elif (
            v > meta.nominal_vdd_v
            and (has_io_mention or abs(v - 2.0) < 0.05)
            and not (meta.authoritative and meta.io_vdd_v is not None)
        ):
            questions.append(
                f"{v:g}V I/O compatibility with {meta.name} requires PDK validation."
            )

    if meta.authoritative:
        validation_status = "incompatible" if confirmed_incompatibilities else "verified"
        compatible: Optional[bool] = not bool(confirmed_incompatibilities)
    else:
        validation_status = "not_verified"
        compatible = None

    return PDKValidationResult(
        pdk_name=meta.name,
        process_node=resolved_node,
        is_known_pdk=True,
        validation_status=validation_status,
        metadata_source=meta.source,
        metadata_version=meta.version,
        compatible=compatible,
        warnings=warnings,
        confirmed_incompatibilities=confirmed_incompatibilities,
        questions=questions,
    )
