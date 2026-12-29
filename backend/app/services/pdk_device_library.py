from typing import Any, Optional

from app.schemas.pdk import MosfetModelSpec, PassiveConstraint, PDKDeviceLibrary


def load_pdk_device_library(
    pdk_name: Optional[str],
    pdk_metadata: Optional[dict[str, Any]] = None,
) -> Optional[PDKDeviceLibrary]:
    """Load authoritative user-supplied PDK device metadata if provided.

    Never fabricates foundry model parameters (e.g., mu*Cox or Vth) for gpdk045
    or any other PDK when authoritative metadata is absent.
    """
    if not pdk_metadata:
        return None

    nmos = (
        MosfetModelSpec.model_validate(pdk_metadata["nmos"])
        if pdk_metadata.get("nmos")
        else None
    )
    pmos = (
        MosfetModelSpec.model_validate(pdk_metadata["pmos"])
        if pdk_metadata.get("pmos")
        else None
    )
    resistor = (
        PassiveConstraint.model_validate(pdk_metadata["resistor"])
        if pdk_metadata.get("resistor")
        else None
    )
    capacitor = (
        PassiveConstraint.model_validate(pdk_metadata["capacitor"])
        if pdk_metadata.get("capacitor")
        else None
    )

    return PDKDeviceLibrary(
        pdk_name=str(pdk_metadata.get("name", pdk_name or "custom")),
        process_node=str(pdk_metadata.get("process_node", "")),
        nominal_vdd_v=float(pdk_metadata["nominal_vdd_v"]),
        io_vdd_v=(
            float(pdk_metadata["io_vdd_v"])
            if pdk_metadata.get("io_vdd_v") is not None
            else None
        ),
        source=str(pdk_metadata.get("source", "user_supplied")),
        version=str(pdk_metadata.get("version", "1.0")),
        authoritative=True,
        nmos=nmos,
        pmos=pmos,
        resistor=resistor,
        capacitor=capacitor,
        corners=list(pdk_metadata.get("corners", ["tt"])),
        temp_range_c=tuple(pdk_metadata.get("temp_range_c", (-40.0, 125.0))),
    )
