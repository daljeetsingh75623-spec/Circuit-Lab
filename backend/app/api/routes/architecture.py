from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.architecture import ArchitectureAgent
from app.agents.base import AgentInput
from app.core.database import get_db
from app.models.agent_run import AgentRun
from app.models.design import Design
from app.schemas.agent import AgentRunStatus, AgentType
from app.schemas.architecture import (
    ArchitectureGenerateRequest,
    ArchitectureProposal,
    ArchitectureResponse,
    ArchitectureUpdateRequest,
)
from app.schemas.requirements import RequirementsAnalysisResult

router = APIRouter(tags=["architecture"])


def _get_design_or_404(design_id: str, db: Session) -> Design:
    design = db.get(Design, design_id)
    if design is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Design '{design_id}' not found.",
        )
    return design


@router.post(
    "/designs/{design_id}/architecture/generate",
    response_model=ArchitectureResponse,
)
def generate_design_architecture(
    design_id: str,
    payload: ArchitectureGenerateRequest,
    db: Session = Depends(get_db),
) -> ArchitectureResponse:
    """Generate a structured circuit architecture from approved Phase 2 requirements."""
    design = _get_design_or_404(design_id, db)

    if not design.requirements_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Requirements have not been analyzed yet. Run requirements analysis first.",
        )

    reqs = RequirementsAnalysisResult.model_validate(design.requirements_json)
    if not reqs.approved:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Requirements must be approved before generating an architecture.",
        )

    run = AgentRun(
        project_id=design.project_id,
        design_id=design.id,
        agent_type=AgentType.ARCHITECTURE.value,
        status=AgentRunStatus.RUNNING.value,
        input_json=payload.model_dump(mode="json"),
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    agent = ArchitectureAgent()
    try:
        output = agent.run(
            AgentInput(
                project_id=design.project_id,
                design_id=design.id,
                parameters={
                    "requirements": design.requirements_json,
                    "use_llm": payload.use_llm,
                    "notes": payload.notes,
                },
            )
        )
        run.status = AgentRunStatus.COMPLETED.value
        run.output_json = output.data
        run.completed_at = datetime.now(timezone.utc)

        design.architecture_json = output.data
        design.status = "architecture_generated"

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
            detail=f"Architecture generation failed: {exc}",
        ) from exc

    return ArchitectureResponse(
        design_id=design.id,
        status=design.status,
        architecture=ArchitectureProposal.model_validate(design.architecture_json),
        latest_run_id=run.id,
    )


@router.get(
    "/designs/{design_id}/architecture",
    response_model=ArchitectureResponse,
)
def get_design_architecture(
    design_id: str, db: Session = Depends(get_db)
) -> ArchitectureResponse:
    """Retrieve persisted circuit architecture for a design."""
    design = _get_design_or_404(design_id, db)
    arch = (
        ArchitectureProposal.model_validate(design.architecture_json)
        if design.architecture_json
        else None
    )
    return ArchitectureResponse(
        design_id=design.id,
        status=design.status,
        architecture=arch,
    )


@router.put(
    "/designs/{design_id}/architecture",
    response_model=ArchitectureResponse,
)
def update_design_architecture(
    design_id: str,
    payload: ArchitectureUpdateRequest,
    db: Session = Depends(get_db),
) -> ArchitectureResponse:
    """Edit a generated circuit architecture."""
    design = _get_design_or_404(design_id, db)
    if not design.architecture_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No architecture exists to edit. Generate an architecture first.",
        )

    current = ArchitectureProposal.model_validate(design.architecture_json)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(current, field, value)

    current.status = "edited"
    current.approved = False
    current.approved_at = None

    design.architecture_json = current.model_dump(mode="json")
    design.status = "architecture_edited"
    db.commit()
    db.refresh(design)

    return ArchitectureResponse(
        design_id=design.id,
        status=design.status,
        architecture=current,
    )


@router.post(
    "/designs/{design_id}/architecture/approve",
    response_model=ArchitectureResponse,
)
def approve_design_architecture(
    design_id: str, db: Session = Depends(get_db)
) -> ArchitectureResponse:
    """Approve the final circuit architecture for schematic generation."""
    design = _get_design_or_404(design_id, db)
    if not design.architecture_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot approve architecture before it has been generated.",
        )

    current = ArchitectureProposal.model_validate(design.architecture_json)
    if not current.recommended_topology or not current.blocks:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Architecture must have a recommended topology and at least one block before approval.",
        )

    current.status = "approved"
    current.approved = True
    current.approved_at = datetime.now(timezone.utc)

    design.architecture_json = current.model_dump(mode="json")
    design.status = "architecture_approved"
    db.commit()
    db.refresh(design)

    return ArchitectureResponse(
        design_id=design.id,
        status=design.status,
        architecture=current,
    )
