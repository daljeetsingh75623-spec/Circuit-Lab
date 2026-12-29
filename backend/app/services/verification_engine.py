import uuid
from datetime import datetime, timezone
from typing import Optional

from app.schemas.schematic import SchematicDocument
from app.schemas.simulation import SimulationRunResult
from app.schemas.sizing import SizingResult
from app.schemas.verification import VerificationCheck, VerificationResult


def run_verification(
    design_id: str,
    schematic: SchematicDocument,
    sizing: Optional[SizingResult] = None,
    simulation: Optional[SimulationRunResult] = None,
    corners: Optional[list[str]] = None,
    check_drc_lvs: bool = True,
) -> VerificationResult:
    """Evaluate ERC, simulation, PVT corner, and physical design readiness."""
    checks: list[VerificationCheck] = []
    blocking: list[str] = []
    warnings: list[str] = []

    # 1. ERC check from schematic
    erc_ok = bool(schematic.validation and schematic.validation.valid)
    checks.append(
        VerificationCheck(
            id="chk_erc",
            category="erc",
            status="passed" if erc_ok else "failed",
            summary="Schematic ERC passed." if erc_ok else "Schematic ERC failed.",
        )
    )
    if not erc_ok:
        blocking.append("Schematic ERC must pass before signoff.")

    # 2. Simulation check
    if simulation is None or simulation.status != "completed":
        checks.append(
            VerificationCheck(
                id="chk_sim",
                category="simulation",
                status="not_executed",
                summary="SPICE simulation has not completed.",
            )
        )
        blocking.append("SPICE simulation has not completed.")
    else:
        checks.append(
            VerificationCheck(
                id="chk_sim",
                category="simulation",
                status="passed",
                summary="SPICE simulation completed.",
            )
        )

    # 3. PVT corners
    if sizing and sizing.pdk_authoritative:
        checks.append(
            VerificationCheck(
                id="chk_pvt",
                category="pvt_corners",
                status="not_executed",
                summary=f"Corner simulations ({', '.join(corners or ['tt', 'ss', 'ff'])}) not yet executed.",
            )
        )
    else:
        checks.append(
            VerificationCheck(
                id="chk_pvt",
                category="pvt_corners",
                status="not_verified",
                summary="Authoritative PDK corner models not available.",
            )
        )
        warnings.append("PVT corner signoff is not verified without authoritative PDK models.")

    # 4. Physical design (DRC / LVS)
    if check_drc_lvs:
        checks.append(
            VerificationCheck(
                id="chk_drc",
                category="drc",
                status="not_executed",
                summary="DRC not executed (no layout GDS/OASIS or foundry DRC deck).",
            )
        )
        checks.append(
            VerificationCheck(
                id="chk_lvs",
                category="lvs",
                status="not_executed",
                summary="LVS not executed (no layout netlist or foundry LVS deck).",
            )
        )

    signoff_ready = len(blocking) == 0 and all(c.status == "passed" for c in checks)
    status = "passed" if signoff_ready else "blocked" if blocking else "not_verified"

    return VerificationResult(
        verification_id=str(uuid.uuid4()),
        design_id=design_id,
        schematic_id=schematic.schematic_id,
        signoff_ready=signoff_ready,
        status=status,
        checks=checks,
        blocking_issues=blocking,
        warnings=warnings,
        created_at=datetime.now(timezone.utc),
    )
