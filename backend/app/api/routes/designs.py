from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.design import Design
from app.models.project import Project
from app.schemas.design import DesignCreate, DesignResponse, DesignUpdate

router = APIRouter(tags=["designs"])


@router.post(
    "/projects/{project_id}/designs",
    response_model=DesignResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_design(
    project_id: str, payload: DesignCreate, db: Session = Depends(get_db)
) -> Design:
    """Create a new circuit design under an existing project."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project '{project_id}' not found.",
        )
    design = Design(project_id=project_id, **payload.model_dump())
    db.add(design)
    db.commit()
    db.refresh(design)
    return design


@router.get("/projects/{project_id}/designs", response_model=list[DesignResponse])
def list_project_designs(
    project_id: str, db: Session = Depends(get_db)
) -> list[Design]:
    """List all circuit designs belonging to a project."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Project '{project_id}' not found.",
        )
    return (
        db.query(Design)
        .filter(Design.project_id == project_id)
        .order_by(Design.created_at.desc())
        .all()
    )


@router.get("/designs/{design_id}", response_model=DesignResponse)
def get_design(design_id: str, db: Session = Depends(get_db)) -> Design:
    """Retrieve a single circuit design by ID."""
    design = db.get(Design, design_id)
    if design is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Design '{design_id}' not found.",
        )
    return design


@router.put("/designs/{design_id}", response_model=DesignResponse)
def update_design(
    design_id: str, payload: DesignUpdate, db: Session = Depends(get_db)
) -> Design:
    """Update an existing circuit design."""
    design = db.get(Design, design_id)
    if design is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Design '{design_id}' not found.",
        )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(design, field, value)
    db.commit()
    db.refresh(design)
    return design


@router.delete("/designs/{design_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_design(design_id: str, db: Session = Depends(get_db)) -> None:
    """Delete a circuit design."""
    design = db.get(Design, design_id)
    if design is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Design '{design_id}' not found.",
        )
    db.delete(design)
    db.commit()
