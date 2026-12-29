from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.base import AgentInput
from app.agents.sizing import DeviceSizingAgent
from app.core.database import get_db
from app.models.agent_run import AgentRun
from app.models.design import Design
from app.schemas.agent import AgentRunStatus, AgentType
from app.schemas.architecture import ArchitectureProposal
from app.schemas.requirements import RequirementsAnalysisResult
from app.schemas.schematic import SchematicDocument
from app.schemas.sizing import (
    SizingGenerateRequest,
    SizingHistoryResponse,
    SizingOptimizeRequest,
    SizingResponse,
    SizingResult,
    SizingUpdateRequest,
)
from app.services.optimization_engine import run_parameter_sweep_optimization
from app.services.schematic_validator import validate_schematic

router = APIRouter(tags=["sizing"])


def _get_design_or_404(design_id: str, db: Session) -> Design:
    design = db.get(Design, design_id)
    if design is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Design '{design_id}' not found.",
        )
    return design


def _append_history(design: Design, sizing_dict: dict) -> None:
    history = list(design.sizing_history_json or [])
    history.append(sizing_dict)
    design.sizing_history_json = history


@router.post(
    "/designs/{design_id}/sizing/generate",
    response_model=SizingResponse,
)
def generate_design_sizing(
    design_id: str,
    payload: SizingGenerateRequest,
    db: Session = Depends(get_db),
) -> SizingResponse:
    """Generate deterministic device sizing proposals from an approved schematic."""
    design = _get_design_or_404(design_id, db)

    if not design.requirements_json:
        raise HTTPException(status_code=400, detail="Requirements have not been analyzed.")
    if not RequirementsAnalysisResult.model_validate(design.requirements_json).approved:
        raise HTTPException(status_code=400, detail="Requirements must be approved.")

    if not design.architecture_json:
        raise HTTPException(status_code=400, detail="Architecture has not been generated.")
    if not ArchitectureProposal.model_validate(design.architecture_json).approved:
        raise HTTPException(status_code=400, detail="Architecture must be approved.")

    if not design.schematic_json:
        raise HTTPException(status_code=400, detail="Schematic has not been generated.")
    if not SchematicDocument.model_validate(design.schematic_json).approved:
        raise HTTPException(status_code=400, detail="Schematic must be approved before sizing.")

    run = AgentRun(
        project_id=design.project_id,
        design_id=design.id,
        agent_type=AgentType.SIZING.value,
        status=AgentRunStatus.RUNNING.value,
        input_json=payload.model_dump(mode="json"),
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    agent = DeviceSizingAgent()
    try:
        output = agent.run(
            AgentInput(
                project_id=design.project_id,
                design_id=design.id,
                parameters={
                    "schematic": design.schematic_json,
                    "requirements": design.requirements_json,
                    "pdk_metadata": payload.pdk_metadata,
                    "target_tail_current_ua": payload.target_tail_current_ua,
                    "target_vov_v": payload.target_vov_v,
                },
            )
        )
        run.status = AgentRunStatus.COMPLETED.value
        run.output_json = output.data
        run.completed_at = datetime.now(timezone.utc)

        prev_rev = (
            SizingResult.model_validate(design.sizing_json).revision
            if design.sizing_json
            else 0
        )
        output.data["revision"] = prev_rev + 1
        design.sizing_json = output.data
        _append_history(design, output.data)
        design.status = "sizing_generated"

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
            detail=f"Device sizing failed: {exc}",
        ) from exc

    return SizingResponse(
        design_id=design.id,
        status=design.status,
        sizing=SizingResult.model_validate(design.sizing_json),
        latest_run_id=run.id,
    )


@router.get("/designs/{design_id}/sizing", response_model=SizingResponse)
def get_design_sizing(design_id: str, db: Session = Depends(get_db)) -> SizingResponse:
    """Retrieve the current sizing proposal for a design."""
    design = _get_design_or_404(design_id, db)
    sizing = SizingResult.model_validate(design.sizing_json) if design.sizing_json else None
    return SizingResponse(design_id=design.id, status=design.status, sizing=sizing)


@router.put("/designs/{design_id}/sizing", response_model=SizingResponse)
def update_design_sizing(
    design_id: str, payload: SizingUpdateRequest, db: Session = Depends(get_db)
) -> SizingResponse:
    """Edit proposed component sizing values."""
    design = _get_design_or_404(design_id, db)
    if not design.sizing_json:
        raise HTTPException(status_code=400, detail="No sizing exists to edit.")

    current = SizingResult.model_validate(design.sizing_json)
    current.component_sizings = payload.component_sizings
    current.status = "edited"
    current.revision += 1

    data = current.model_dump(mode="json")
    design.sizing_json = data
    _append_history(design, data)
    design.status = "sizing_edited"
    db.commit()
    db.refresh(design)

    return SizingResponse(design_id=design.id, status=design.status, sizing=current)


@router.post("/designs/{design_id}/sizing/optimize", response_model=SizingResponse)
def optimize_design_sizing(
    design_id: str, payload: SizingOptimizeRequest, db: Session = Depends(get_db)
) -> SizingResponse:
    """Run deterministic parameter-sweep optimization on the current sizing."""
    design = _get_design_or_404(design_id, db)
    if not design.sizing_json:
        raise HTTPException(status_code=400, detail="Generate sizing before optimizing.")

    current = SizingResult.model_validate(design.sizing_json)
    opt_run = run_parameter_sweep_optimization(
        sizing=current,
        objective=payload.objective,
        target_component_ref=payload.target_component_ref,
        w_min_um=payload.w_min_um,
        w_max_um=payload.w_max_um,
        steps=payload.steps,
    )
    current.optimization_runs.append(opt_run)
    current.status = "optimized"
    current.revision += 1

    data = current.model_dump(mode="json")
    design.sizing_json = data
    _append_history(design, data)
    design.status = "sizing_optimized"
    db.commit()
    db.refresh(design)

    return SizingResponse(design_id=design.id, status=design.status, sizing=current)


@router.post("/designs/{design_id}/sizing/apply", response_model=SizingResponse)
def apply_design_sizing(design_id: str, db: Session = Depends(get_db)) -> SizingResponse:
    """Apply proposed sizing parameters to the schematic without altering connectivity."""
    design = _get_design_or_404(design_id, db)
    if not design.sizing_json or not design.schematic_json:
        raise HTTPException(status_code=400, detail="Both schematic and sizing must exist.")

    sizing = SizingResult.model_validate(design.sizing_json)
    if not sizing.validation.valid:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot apply sizing with constraint violations: {'; '.join(sizing.validation.errors)}",
        )

    schematic = SchematicDocument.model_validate(design.schematic_json)
    sizing_map = {cs.component_id: cs for cs in sizing.component_sizings}

    for comp in schematic.components:
        cs = sizing_map.get(comp.id)
        if cs and cs.proposed_parameters:
            comp.parameters = dict(cs.proposed_parameters)

    validation = validate_schematic(schematic)
    schematic.validation = validation
    schematic.unresolved_parameters = validation.unresolved_parameters
    schematic.revision += 1

    sizing.status = "applied"
    sizing_data = sizing.model_dump(mode="json")
    design.schematic_json = schematic.model_dump(mode="json")
    design.sizing_json = sizing_data
    _append_history(design, sizing_data)
    design.status = "sizing_applied"
    db.commit()
    db.refresh(design)

    return SizingResponse(design_id=design.id, status=design.status, sizing=sizing)


@router.post("/designs/{design_id}/sizing/reject", response_model=SizingResponse)
def reject_design_sizing(design_id: str, db: Session = Depends(get_db)) -> SizingResponse:
    """Reject the current sizing proposal without modifying the schematic."""
    design = _get_design_or_404(design_id, db)
    if not design.sizing_json:
        raise HTTPException(status_code=400, detail="No sizing exists to reject.")

    sizing = SizingResult.model_validate(design.sizing_json)
    sizing.status = "rejected"
    sizing_data = sizing.model_dump(mode="json")
    design.sizing_json = sizing_data
    _append_history(design, sizing_data)
    design.status = "sizing_rejected"
    db.commit()
    db.refresh(design)

    return SizingResponse(design_id=design.id, status=design.status, sizing=sizing)


@router.get("/designs/{design_id}/sizing/history", response_model=SizingHistoryResponse)
def get_design_sizing_history(
    design_id: str, db: Session = Depends(get_db)
) -> SizingHistoryResponse:
    """Retrieve sizing revision history for a design."""
    design = _get_design_or_404(design_id, db)
    revisions = [
        SizingResult.model_validate(item)
        for item in (design.sizing_history_json or [])
    ]
    return SizingHistoryResponse(design_id=design.id, revisions=revisions)
