from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.base import AgentInput
from app.agents.verification import VerificationAgent
from app.core.database import get_db
from app.models.agent_run import AgentRun
from app.models.design import Design
from app.schemas.agent import AgentRunStatus, AgentType
from app.schemas.schematic import SchematicDocument
from app.schemas.verification import (
    VerificationResponse,
    VerificationResult,
    VerificationRunRequest,
)

router = APIRouter(tags=["verification"])


def _get_design_or_404(design_id: str, db: Session) -> Design:
    design = db.get(Design, design_id)
    if design is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Design '{design_id}' not found.",
        )
    return design


@router.post(
    "/designs/{design_id}/verification/run",
    response_model=VerificationResponse,
)
def run_design_verification(
    design_id: str,
    payload: VerificationRunRequest,
    db: Session = Depends(get_db),
) -> VerificationResponse:
    """Run verification and physical design readiness checks."""
    design = _get_design_or_404(design_id, db)

    if not design.schematic_json:
        raise HTTPException(status_code=400, detail="Schematic has not been generated.")
    if not SchematicDocument.model_validate(design.schematic_json).approved:
        raise HTTPException(status_code=400, detail="Schematic must be approved before verification.")

    run = AgentRun(
        project_id=design.project_id,
        design_id=design.id,
        agent_type=AgentType.VERIFICATION.value,
        status=AgentRunStatus.RUNNING.value,
        input_json=payload.model_dump(mode="json"),
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    agent = VerificationAgent()
    try:
        output = agent.run(
            AgentInput(
                project_id=design.project_id,
                design_id=design.id,
                parameters={
                    "schematic": design.schematic_json,
                    "sizing": design.sizing_json,
                    "simulation": design.simulation_json,
                    **payload.model_dump(mode="json"),
                },
            )
        )
        run.status = AgentRunStatus.COMPLETED.value
        run.output_json = output.data
        run.completed_at = datetime.now(timezone.utc)

        design.verification_json = output.data
        design.status = f"verification_{output.data['status']}"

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
            detail=f"Verification failed: {exc}",
        ) from exc

    return VerificationResponse(
        design_id=design.id,
        status=design.status,
        verification=VerificationResult.model_validate(design.verification_json),
        latest_run_id=run.id,
    )


@router.get(
    "/designs/{design_id}/verification",
    response_model=VerificationResponse,
)
def get_design_verification(
    design_id: str, db: Session = Depends(get_db)
) -> VerificationResponse:
    """Retrieve persisted verification results."""
    design = _get_design_or_404(design_id, db)
    verif = (
        VerificationResult.model_validate(design.verification_json)
        if design.verification_json
        else None
    )
    return VerificationResponse(
        design_id=design.id,
        status=design.status,
        verification=verif,
    )
