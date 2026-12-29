from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.base import AgentInput
from app.agents.simulation import SimulationAgent
from app.core.database import get_db
from app.models.agent_run import AgentRun
from app.models.design import Design
from app.schemas.agent import AgentRunStatus, AgentType
from app.schemas.schematic import SchematicDocument
from app.schemas.simulation import (
    SimulationResponse,
    SimulationRunRequest,
    SimulationRunResult,
)

router = APIRouter(tags=["simulation"])


def _get_design_or_404(design_id: str, db: Session) -> Design:
    design = db.get(Design, design_id)
    if design is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Design '{design_id}' not found.",
        )
    return design


@router.post(
    "/designs/{design_id}/simulation/run",
    response_model=SimulationResponse,
)
def run_design_simulation(
    design_id: str,
    payload: SimulationRunRequest,
    db: Session = Depends(get_db),
) -> SimulationResponse:
    """Generate SPICE testbenches and execute simulation if ngspice is available."""
    design = _get_design_or_404(design_id, db)

    if not design.schematic_json:
        raise HTTPException(status_code=400, detail="Schematic has not been generated.")
    if not SchematicDocument.model_validate(design.schematic_json).approved:
        raise HTTPException(status_code=400, detail="Schematic must be approved before simulation.")

    run = AgentRun(
        project_id=design.project_id,
        design_id=design.id,
        agent_type=AgentType.SIMULATION.value,
        status=AgentRunStatus.RUNNING.value,
        input_json=payload.model_dump(mode="json"),
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    agent = SimulationAgent()
    try:
        output = agent.run(
            AgentInput(
                project_id=design.project_id,
                design_id=design.id,
                parameters={
                    "schematic": design.schematic_json,
                    **payload.model_dump(mode="json"),
                },
            )
        )
        run.status = AgentRunStatus.COMPLETED.value
        run.output_json = output.data
        run.completed_at = datetime.now(timezone.utc)

        design.simulation_json = output.data
        design.status = f"simulation_{output.data['status']}"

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
            detail=f"Simulation failed: {exc}",
        ) from exc

    return SimulationResponse(
        design_id=design.id,
        status=design.status,
        simulation=SimulationRunResult.model_validate(design.simulation_json),
        latest_run_id=run.id,
    )


@router.get(
    "/designs/{design_id}/simulation",
    response_model=SimulationResponse,
)
def get_design_simulation(
    design_id: str, db: Session = Depends(get_db)
) -> SimulationResponse:
    """Retrieve persisted simulation results and testbenches."""
    design = _get_design_or_404(design_id, db)
    sim = (
        SimulationRunResult.model_validate(design.simulation_json)
        if design.simulation_json
        else None
    )
    return SimulationResponse(
        design_id=design.id,
        status=design.status,
        simulation=sim,
    )
