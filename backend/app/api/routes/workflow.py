from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.design import Design
from app.schemas.workflow import (
    EngineeringReport,
    WorkflowActionRequest,
    WorkflowStartRequest,
    WorkflowState,
)
from app.services.design_orchestrator import (
    advance_workflow,
    approve_stage,
    build_engineering_report,
    get_or_init_workflow,
    reject_stage,
    start_workflow,
)

router = APIRouter(tags=["workflow"])


def _get_design_or_404(design_id: str, db: Session) -> Design:
    design = db.get(Design, design_id)
    if design is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Design '{design_id}' not found.",
        )
    return design


@router.post("/designs/{design_id}/workflow/start", response_model=WorkflowState)
def start_design_workflow(
    design_id: str,
    payload: WorkflowStartRequest,
    db: Session = Depends(get_db),
) -> WorkflowState:
    """Start the 6-stage orchestrated design workflow."""
    design = _get_design_or_404(design_id, db)
    return start_workflow(
        design=design,
        prompt=payload.prompt,
        db=db,
        pdk_name=payload.pdk_name,
        process_node=payload.process_node,
        use_llm=payload.use_llm,
    )


@router.get("/designs/{design_id}/workflow", response_model=WorkflowState)
def get_design_workflow(
    design_id: str, db: Session = Depends(get_db)
) -> WorkflowState:
    """Retrieve the current 6-stage workflow state."""
    design = _get_design_or_404(design_id, db)
    return get_or_init_workflow(design)


@router.get("/designs/{design_id}/workflow/history")
def get_design_workflow_history(
    design_id: str, db: Session = Depends(get_db)
) -> dict:
    """Retrieve workflow audit history."""
    design = _get_design_or_404(design_id, db)
    wf = get_or_init_workflow(design)
    return {"design_id": design.id, "history": wf.history}


@router.post("/designs/{design_id}/workflow/resume", response_model=WorkflowState)
def resume_design_workflow(
    design_id: str, db: Session = Depends(get_db)
) -> WorkflowState:
    """Advance the workflow to the next eligible stage."""
    design = _get_design_or_404(design_id, db)
    try:
        return advance_workflow(design, db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/designs/{design_id}/workflow/retry", response_model=WorkflowState)
def retry_design_workflow(
    design_id: str,
    payload: WorkflowActionRequest,
    db: Session = Depends(get_db),
) -> WorkflowState:
    """Retry the current or specified stage."""
    design = _get_design_or_404(design_id, db)
    wf = get_or_init_workflow(design)
    if payload.stage:
        wf.current_stage = payload.stage
        design.workflow_json = wf.model_dump(mode="json")
        db.commit()
    try:
        return advance_workflow(design, db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/designs/{design_id}/workflow/approve", response_model=WorkflowState)
def approve_design_workflow_stage(
    design_id: str,
    payload: WorkflowActionRequest,
    db: Session = Depends(get_db),
) -> WorkflowState:
    """Approve the current or specified workflow stage."""
    design = _get_design_or_404(design_id, db)
    try:
        return approve_stage(design, payload.stage, db)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/designs/{design_id}/workflow/reject", response_model=WorkflowState)
def reject_design_workflow_stage(
    design_id: str,
    payload: WorkflowActionRequest,
    db: Session = Depends(get_db),
) -> WorkflowState:
    """Reject the current or specified workflow stage."""
    design = _get_design_or_404(design_id, db)
    return reject_stage(design, payload.stage, payload.notes, db)


@router.get("/designs/{design_id}/artifacts")
def get_design_artifacts(design_id: str, db: Session = Depends(get_db)) -> dict:
    """Return references and presence status for all 6 stage artifacts."""
    design = _get_design_or_404(design_id, db)
    return {
        "design_id": design.id,
        "artifacts": {
            "requirements": design.requirements_json is not None,
            "architecture": design.architecture_json is not None,
            "schematic": design.schematic_json is not None,
            "sizing": design.sizing_json is not None,
            "simulation": design.simulation_json is not None,
            "verification": design.verification_json is not None,
        },
    }


@router.get("/designs/{design_id}/report", response_model=EngineeringReport)
def get_design_engineering_report(
    design_id: str, db: Session = Depends(get_db)
) -> EngineeringReport:
    """Return the consolidated 6-stage engineering report."""
    design = _get_design_or_404(design_id, db)
    return build_engineering_report(design)
