from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents import agent_registry
from app.core.database import get_db
from app.models.agent_run import AgentRun
from app.models.project import Project
from app.schemas.agent import AgentDescriptor, AgentRunResponse

router = APIRouter(tags=["agents"])


@router.get("/agents", response_model=list[AgentDescriptor])
def list_registered_agents() -> list[AgentDescriptor]:
    """List all registered specialist agent interfaces."""
    return agent_registry.list_agents()


@router.get("/projects/{project_id}/agent-runs", response_model=list[AgentRunResponse])
def list_project_agent_runs(
    project_id: str, db: Session = Depends(get_db)
) -> list[AgentRun]:
    """List all agent runs associated with a project."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project '{project_id}' not found.",
        )
    return db.query(AgentRun).filter(AgentRun.project_id == project_id).all()


@router.get("/agent-runs/{run_id}", response_model=AgentRunResponse)
def get_agent_run(run_id: str, db: Session = Depends(get_db)) -> AgentRun:
    """Retrieve a single agent run by ID."""
    agent_run = db.get(AgentRun, run_id)
    if agent_run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"AgentRun '{run_id}' not found.",
        )
    return agent_run
