from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.base import AgentInput
from app.agents.schematic import SchematicAgent
from app.core.database import get_db
from app.models.agent_run import AgentRun
from app.models.design import Design
from app.schemas.agent import AgentRunStatus, AgentType
from app.schemas.architecture import ArchitectureProposal
from app.schemas.requirements import RequirementsAnalysisResult
from app.schemas.schematic import (
    NetlistResponse,
    SchematicDocument,
    SchematicGenerateRequest,
    SchematicResponse,
    SchematicUpdateRequest,
)
from app.services.netlist_builder import build_spice_netlist
from app.services.schematic_validator import validate_schematic

router = APIRouter(tags=["schematic"])


def _get_design_or_404(design_id: str, db: Session) -> Design:
    design = db.get(Design, design_id)
    if design is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Design '{design_id}' not found.",
        )
    return design


@router.post(
    "/designs/{design_id}/schematic/generate",
    response_model=SchematicResponse,
)
def generate_design_schematic(
    design_id: str,
    payload: SchematicGenerateRequest,
    db: Session = Depends(get_db),
) -> SchematicResponse:
    """Generate a structured electrical schematic from an approved architecture."""
    design = _get_design_or_404(design_id, db)

    if not design.requirements_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Requirements have not been analyzed yet.",
        )
    reqs = RequirementsAnalysisResult.model_validate(design.requirements_json)
    if not reqs.approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Requirements must be approved before schematic generation.",
        )

    if not design.architecture_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Architecture has not been generated yet.",
        )
    arch = ArchitectureProposal.model_validate(design.architecture_json)
    if not arch.approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Architecture must be approved before schematic generation.",
        )

    run = AgentRun(
        project_id=design.project_id,
        design_id=design.id,
        agent_type=AgentType.SCHEMATIC.value,
        status=AgentRunStatus.RUNNING.value,
        input_json=payload.model_dump(mode="json"),
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    agent = SchematicAgent()
    try:
        output = agent.run(
            AgentInput(
                project_id=design.project_id,
                design_id=design.id,
                parameters={
                    "architecture": design.architecture_json,
                    "requirements": design.requirements_json,
                    "use_llm": payload.use_llm,
                },
            )
        )
        run.status = AgentRunStatus.COMPLETED.value
        run.output_json = output.data
        run.completed_at = datetime.now(timezone.utc)

        design.schematic_json = output.data
        design.status = "schematic_generated"

        db.commit()
        db.refresh(design)
        db.refresh(run)
    except Exception as exc:
        run.status = AgentRunStatus.FAILED.value
        run.error_message = str(exc)
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Schematic generation failed: {exc}",
        ) from exc

    return SchematicResponse(
        design_id=design.id,
        status=design.status,
        schematic=SchematicDocument.model_validate(design.schematic_json),
        latest_run_id=run.id,
    )


@router.get(
    "/designs/{design_id}/schematic",
    response_model=SchematicResponse,
)
def get_design_schematic(
    design_id: str, db: Session = Depends(get_db)
) -> SchematicResponse:
    """Retrieve persisted schematic for a design."""
    design = _get_design_or_404(design_id, db)
    doc = (
        SchematicDocument.model_validate(design.schematic_json)
        if design.schematic_json
        else None
    )
    return SchematicResponse(
        design_id=design.id,
        status=design.status,
        schematic=doc,
    )


@router.put(
    "/designs/{design_id}/schematic",
    response_model=SchematicResponse,
)
def update_design_schematic(
    design_id: str,
    payload: SchematicUpdateRequest,
    db: Session = Depends(get_db),
) -> SchematicResponse:
    """Edit schematic components, nets, or ports and revalidate."""
    design = _get_design_or_404(design_id, db)
    if not design.schematic_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No schematic exists to edit. Generate a schematic first.",
        )

    doc = SchematicDocument.model_validate(
        {**design.schematic_json, **payload.model_dump(exclude_unset=True)}
    )

    validation = validate_schematic(doc)
    doc.validation = validation
    doc.unresolved_parameters = validation.unresolved_parameters
    doc.status = "edited"
    doc.approved = False
    doc.approved_at = None
    doc.revision += 1

    design.schematic_json = doc.model_dump(mode="json")
    design.status = "schematic_edited"
    db.commit()
    db.refresh(design)

    return SchematicResponse(
        design_id=design.id,
        status=design.status,
        schematic=doc,
    )


@router.post(
    "/designs/{design_id}/schematic/validate",
    response_model=SchematicResponse,
)
def validate_design_schematic(
    design_id: str, db: Session = Depends(get_db)
) -> SchematicResponse:
    """Run deterministic electrical rule checks (ERC) on the persisted schematic."""
    design = _get_design_or_404(design_id, db)
    if not design.schematic_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No schematic exists to validate.",
        )

    doc = SchematicDocument.model_validate(design.schematic_json)
    validation = validate_schematic(doc)
    doc.validation = validation
    doc.unresolved_parameters = validation.unresolved_parameters
    if validation.valid and doc.status != "approved":
        doc.status = "validated"

    design.schematic_json = doc.model_dump(mode="json")
    db.commit()
    db.refresh(design)

    return SchematicResponse(
        design_id=design.id,
        status=design.status,
        schematic=doc,
    )


@router.post(
    "/designs/{design_id}/schematic/approve",
    response_model=SchematicResponse,
)
def approve_design_schematic(
    design_id: str, db: Session = Depends(get_db)
) -> SchematicResponse:
    """Approve the schematic if no critical electrical errors remain."""
    design = _get_design_or_404(design_id, db)
    if not design.schematic_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot approve schematic before it has been generated.",
        )

    doc = SchematicDocument.model_validate(design.schematic_json)
    validation = validate_schematic(doc)
    doc.validation = validation
    doc.unresolved_parameters = validation.unresolved_parameters

    if not validation.valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Cannot approve schematic with electrical errors: {'; '.join(validation.errors)}",
        )

    doc.status = "approved"
    doc.approved = True
    doc.approved_at = datetime.now(timezone.utc)

    design.schematic_json = doc.model_dump(mode="json")
    design.status = "schematic_approved"
    db.commit()
    db.refresh(design)

    return SchematicResponse(
        design_id=design.id,
        status=design.status,
        schematic=doc,
    )


@router.get(
    "/designs/{design_id}/schematic/netlist",
    response_model=NetlistResponse,
)
def export_design_netlist(
    design_id: str, db: Session = Depends(get_db)
) -> NetlistResponse:
    """Export deterministic SPICE netlist from the persisted schematic."""
    design = _get_design_or_404(design_id, db)
    if not design.schematic_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No schematic exists to export.",
        )

    doc = SchematicDocument.model_validate(design.schematic_json)
    netlist, exportable, warnings = build_spice_netlist(doc)
    return NetlistResponse(
        design_id=design.id,
        schematic_id=doc.schematic_id,
        status=doc.status,
        exportable=exportable,
        warnings=warnings,
        netlist=netlist,
    )
