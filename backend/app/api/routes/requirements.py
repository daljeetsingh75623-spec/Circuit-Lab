from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.base import AgentInput
from app.agents.requirements import RequirementsAnalysisAgent
from app.core.database import get_db
from app.models.agent_run import AgentRun
from app.models.design import Design
from app.schemas.agent import AgentRunStatus, AgentType
from app.schemas.requirements import (
    RequirementsAnalysisResult,
    RequirementsAnalyzeRequest,
    RequirementsResponse,
    RequirementsUpdateRequest,
)

router = APIRouter(tags=["requirements"])


def _get_design_or_404(design_id: str, db: Session) -> Design:
    design = db.get(Design, design_id)
    if design is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Design '{design_id}' not found.",
        )
    return design


@router.post(
    "/designs/{design_id}/requirements/analyze",
    response_model=RequirementsResponse,
)
def analyze_design_requirements(
    design_id: str,
    payload: RequirementsAnalyzeRequest,
    db: Session = Depends(get_db),
) -> RequirementsResponse:
    """Run the Requirements Analysis Agent on a natural-language design request."""
    design = _get_design_or_404(design_id, db)

    run = AgentRun(
        project_id=design.project_id,
        design_id=design.id,
        agent_type=AgentType.REQUIREMENTS.value,
        status=AgentRunStatus.RUNNING.value,
        input_json=payload.model_dump(mode="json"),
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    agent = RequirementsAnalysisAgent()
    try:
        output = agent.run(
            AgentInput(
                project_id=design.project_id,
                design_id=design.id,
                parameters=payload.model_dump(mode="json"),
            )
        )
        run.status = AgentRunStatus.COMPLETED.value
        run.output_json = output.data
        run.completed_at = datetime.now(timezone.utc)

        design.architecture_json = None
        design.requirements_json = output.data
        design.status = "requirements_analyzed"
        if output.data.get("circuit_type"):
            design.circuit_type = output.data["circuit_type"]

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
            detail=f"Requirements analysis failed: {exc}",
        ) from exc

    return RequirementsResponse(
        design_id=design.id,
        status=design.status,
        requirements=RequirementsAnalysisResult.model_validate(design.requirements_json),
        latest_run_id=run.id,
    )


@router.get(
    "/designs/{design_id}/requirements",
    response_model=RequirementsResponse,
)
def get_design_requirements(
    design_id: str, db: Session = Depends(get_db)
) -> RequirementsResponse:
    """Retrieve persisted requirements analysis for a design."""
    design = _get_design_or_404(design_id, db)
    reqs = (
        RequirementsAnalysisResult.model_validate(design.requirements_json)
        if design.requirements_json
        else None
    )
    return RequirementsResponse(
        design_id=design.id,
        status=design.status,
        requirements=reqs,
    )


@router.put(
    "/designs/{design_id}/requirements",
    response_model=RequirementsResponse,
)
def update_design_requirements(
    design_id: str,
    payload: RequirementsUpdateRequest,
    db: Session = Depends(get_db),
) -> RequirementsResponse:
    """Edit extracted requirements or save clarification question answers."""
    design = _get_design_or_404(design_id, db)
    current = (
        RequirementsAnalysisResult.model_validate(design.requirements_json)
        if design.requirements_json
        else RequirementsAnalysisResult()
    )

    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(current, field, value)

    design.architecture_json = None
    if {"supply_voltage", "pdk_name", "process_node"} & updates.keys():
        current.pdk_validation = None
    current.approved = False
    current.approved_at = None

    design.requirements_json = current.model_dump(mode="json")
    design.status = "requirements_edited"
    db.commit()
    db.refresh(design)

    return RequirementsResponse(
        design_id=design.id,
        status=design.status,
        requirements=current,
    )


@router.post(
    "/designs/{design_id}/requirements/approve",
    response_model=RequirementsResponse,
)
def approve_design_requirements(
    design_id: str, db: Session = Depends(get_db)
) -> RequirementsResponse:
    """Approve the final requirements specification for a design."""
    design = _get_design_or_404(design_id, db)
    if not design.requirements_json:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot approve requirements before analysis has been run.",
        )

    current = RequirementsAnalysisResult.model_validate(design.requirements_json)
    current.approved = True
    current.approved_at = datetime.now(timezone.utc)

    design.requirements_json = current.model_dump(mode="json")
    design.status = "requirements_approved"
    db.commit()
    db.refresh(design)

    return RequirementsResponse(
        design_id=design.id,
        status=design.status,
        requirements=current,
    )
